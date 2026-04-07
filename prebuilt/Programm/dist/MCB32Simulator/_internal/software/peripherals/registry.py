"""
@file      registry.py
@project   MCB32 Simulator
@author    Nils Achermann
@date      2026-04-05
@license   Apache License 2.0

@brief     Peripheral Registry - central MMIO dispatcher.

PeripheralRegistry owns all peripheral model instances and routes every
memory-mapped read/write to the correct model. O(1) dispatch via a dict
keyed on 0x400-aligned base addresses. Also handles bit-band aliasing,
SysTick/NVIC/SCB (fixed system addresses), the ADS7846 touch SPI bit-bang
on GPIOE, and the ILI9341 LCD bit-bang protocol on GPIOC.

@dependencies
- .memory_map
- .gpio, .rcc, .spi_lcd, .adc, .interrupt_ctrl, .system_ctrl
"""

from .memory_map import (
    GPIOA_BASE, GPIOB_BASE, GPIOC_BASE, GPIOD_BASE, GPIOE_BASE,
    RCC_BASE, SPI3_BASE, ADC1_BASE, TIM2_BASE, TIM3_BASE, TIM4_BASE,
    USART1_BASE, USART2_BASE, AFIO_BASE, EXTI_BASE,
    SYSTICK_BASE, NVIC_BASE, SCB_BASE,
    PERIPH_BB_BASE, PERIPH_BB_END,
)
from .gpio import GPIOPort
from .rcc import RCCPeripheral
from .spi_lcd import SPIPeripheral, ILI9341Model
from .adc import ADCPeripheral
from .interrupt_ctrl import SysTickModel, NVICModel, BitBandResolver
from .system_ctrl import SCBModel, AFIOModel, EXTIModel, USARTPeripheral, TimerPeripheral


# =============================================================================
# Peripheral Registry - combines all peripherals
# =============================================================================
class PeripheralRegistry:
    """Central registry mapping addresses to peripheral models."""

    def __init__(self, logger=None):
        self.logger = logger

        # Create all peripherals
        self.gpioa = GPIOPort('A', GPIOA_BASE, logger)
        self.gpiob = GPIOPort('B', GPIOB_BASE, logger)
        self.gpioc = GPIOPort('C', GPIOC_BASE, logger)
        self.gpiod = GPIOPort('D', GPIOD_BASE, logger)
        self.gpioe = GPIOPort('E', GPIOE_BASE, logger)
        self.rcc = RCCPeripheral(logger)
        self.spi3 = SPIPeripheral(logger)
        self.adc1 = ADCPeripheral(logger)
        self.systick = SysTickModel(logger)
        self.nvic = NVICModel(logger)
        self.scb = SCBModel(logger)
        self.afio = AFIOModel(logger)
        self.exti = EXTIModel(logger)
        self.tim2 = TimerPeripheral('TIM2', logger)
        self.tim3 = TimerPeripheral('TIM3', logger)
        self.tim4 = TimerPeripheral('TIM4', logger)
        self.ili9341 = ILI9341Model(logger)

        # LCD wiring: sim_engine._hw intercepts SPI3_DR writes directly
        # and routes them to ILI9341 (Python) or C accel based on DC pin.
        # No callback needed here anymore.

        # Touch controller state (ADS7846 on PE3-PE7)
        # PE3 = PEN# (input, low=touched), PE4 = MISO (data out to CPU)
        # PE5 = MOSI (cmd from CPU), PE6 = CS#, PE7 = SCK
        self._touch_raw_x = 0
        self._touch_raw_y = 0
        self._touch_spi_bit_count = 0
        self._touch_spi_cmd = 0
        self._touch_spi_response = 0
        self._touch_spi_response_bits = 0
        self._touch_last_sck = 0
        self._touch_last_cs = 1
        self._touch_awaiting_start = 1  # Wait for start bit (MOSI=1 after CS falls)

        # Touch debug state
        self._touch_debug_last_cmd = 0
        self._touch_debug_count = 0

        # Hook GPIOE writes to detect touch SPI clock edges
        # ADS7846 protocol (matches gpio.c exactly):
        #   CS falling  -> reset state machine, awaiting_start=1
        #   CS rising   -> full reset
        #   SCK FALLING -> shift out MISO (DOUT on falling DCLK per ADS7846 datasheet)
        #   SCK RISING  -> latch MOSI; if awaiting_start and MOSI=1, start command;
        #                  after 8 bits, decode channel, set response (13 bits), reset bit_count
        original_gpioe_write = self.gpioe.write
        def _gpioe_touch_hook(offset, value, size=4):
            # Save ODR BEFORE the write so MOSI is sampled from odr_before
            # (matches gpio.c: odr_before = g->ODR; then BSRR applied)
            odr_before = self.gpioe.ODR
            original_gpioe_write(offset, value, size)
            odr_after = self.gpioe.ODR

            new_sck = (odr_after >> 7) & 1
            new_cs  = (odr_after >> 6) & 1

            # CS edge detection
            if new_cs == 0 and self._touch_last_cs == 1:
                # CS falling: begin new transaction, reset state machine
                self._touch_spi_bit_count = 0
                self._touch_spi_cmd = 0
                self._touch_spi_response = 0
                self._touch_spi_response_bits = 0
                self._touch_awaiting_start = 1
                self._touch_last_sck = 0
            elif new_cs == 1 and self._touch_last_cs == 0:
                # CS rising: full reset
                self._touch_spi_bit_count = 0
                self._touch_spi_cmd = 0
                self._touch_spi_response = 0
                self._touch_spi_response_bits = 0
                self._touch_awaiting_start = 1
                self._touch_debug_count = 0
                self.gpioe.set_input_bit(4, 0)  # MISO low on deselect

            # Only process clocks when CS is asserted (low)
            if new_cs == 0:
                if new_sck == 0 and self._touch_last_sck == 1:
                    # SCK FALLING edge: shift out next MISO bit
                    if self._touch_spi_response_bits > 0:
                        bit = (self._touch_spi_response >> (self._touch_spi_response_bits - 1)) & 1
                        self.gpioe.set_input_bit(4, bit)
                        self._touch_spi_response_bits -= 1
                    else:
                        self.gpioe.set_input_bit(4, 0)

                elif new_sck == 1 and self._touch_last_sck == 0:
                    # SCK RISING edge: latch MOSI from odr_before
                    mosi = (odr_before >> 5) & 1

                    if self._touch_awaiting_start:
                        if mosi == 1:
                            # Start bit detected - begin command byte
                            self._touch_awaiting_start = 0
                            self._touch_spi_cmd = 1  # Start bit is MSB
                            self._touch_spi_bit_count = 1
                    else:
                        self._touch_spi_cmd = (self._touch_spi_cmd << 1) | mosi
                        self._touch_spi_bit_count += 1

                        if self._touch_spi_bit_count == 8:
                            # Full 8-bit command received, decode channel
                            cmd = self._touch_spi_cmd & 0xFF
                            ch = (cmd >> 4) & 0x07
                            if ch == 1:    # 0x90 -> Y axis (raw_y)
                                self._touch_spi_response = self._touch_raw_y
                            elif ch == 5:  # 0xD0 -> X axis (raw_x)
                                self._touch_spi_response = self._touch_raw_x
                            else:
                                self._touch_spi_response = 0
                            self._touch_spi_response_bits = 13  # 1 null + 12 data bits
                            # Reset for next command while CS stays low
                            self._touch_spi_bit_count = 0
                            self._touch_spi_cmd = 0
                            self._touch_awaiting_start = 1
                            if self.logger and (cmd != self._touch_debug_last_cmd or self._touch_debug_count < 3):
                                self.logger(f"ADS7846 cmd=0x{cmd:02x} ch={ch} -> resp=0x{self._touch_spi_response:04x} (raw_x=0x{self._touch_raw_x:04x} raw_y=0x{self._touch_raw_y:04x})", "debug", "Touch")
                                self._touch_debug_last_cmd = cmd
                                self._touch_debug_count += 1

            self._touch_last_sck = new_sck
            self._touch_last_cs  = new_cs
        self.gpioe.write = _gpioe_touch_hook

        # USART peripherals (keep TXE=1 so firmware never blocks on UART writes)
        self.usart1 = USARTPeripheral(logger)
        self.usart2 = USARTPeripheral(logger)

        # Address map for MMIO dispatch - ALL keys must be 0x400-aligned bases
        # O(1) lookup: find_peripheral uses addr & 0xFFFFFC00 as key
        self._periph_map = {
            GPIOA_BASE: self.gpioa,
            GPIOB_BASE: self.gpiob,
            GPIOC_BASE: self.gpioc,
            GPIOD_BASE: self.gpiod,
            GPIOE_BASE: self.gpioe,
            RCC_BASE: self.rcc,
            SPI3_BASE: self.spi3,
            ADC1_BASE: self.adc1,
            AFIO_BASE: self.afio,
            EXTI_BASE: self.exti,
            TIM2_BASE: self.tim2,
            TIM3_BASE: self.tim3,
            TIM4_BASE: self.tim4,
            USART1_BASE: self.usart1,
            USART2_BASE: self.usart2,
        }

        # Bit-band resolver
        self.bitband = BitBandResolver(self._periph_map, logger)

        # LCD bit-bang SPI interceptor on GPIOC:
        # The ARMCC proprietary library bit-bangs LCD commands through GPIOC
        # instead of using the SPI3 hardware peripheral.
        # PC8 = CS# (active low), PC9 = DC (0=command, 1=data)
        # PC10 = SCK, PC12 = MOSI
        self._lcd_bb_last_sck = 0
        self._lcd_bb_bit_count = 0
        self._lcd_bb_byte = 0
        self._lcd_bb_last_cs = 1
        self._lcd_bb_pending_dc = 1  # Default: data mode
        # Callback for completed bytes: (byte, is_data) -> called by sim_engine
        self.on_lcd_bitbang_byte = None
        self._lcd_bb_odr_change_count = 0  # Debug counter
        self._lcd_bb_rising_edges = 0

        # Wire GPIOC ODR changes for bit-bang SPI interception
        self.gpioc.on_odr_write = self._on_gpioc_odr_change

    def _on_gpioc_odr_change(self, odr_value):
        """Intercept GPIOC ODR changes for 3-wire 9-bit SPI LCD protocol.

        The ARMCC proprietary library uses 3-wire SPI mode:
        1. Sets MOSI (PC12) to DC value (0=command, 1=data)
        2. Manually clocks ONE SCK (PC10) pulse for the 9th bit (DC)
        3. Reconnects SPI3 hardware
        4. Sends 8-bit data via SPI3_DR

        We capture the MOSI value during the manual SCK rising edge and store
        it as the DC indicator for the NEXT SPI3_DR write.
        """
        self._lcd_bb_odr_change_count += 1
        sck = (odr_value >> 10) & 1  # PC10 = SCK
        cs = (odr_value >> 8) & 1    # PC8 = CS#

        # SCK rising edge while CS is low: capture MOSI as DC bit
        if sck == 1 and self._lcd_bb_last_sck == 0 and cs == 0:
            mosi = (odr_value >> 12) & 1  # PC12 = MOSI = DC indicator
            self._lcd_bb_pending_dc = mosi  # Store for next SPI3_DR write
            self._lcd_bb_rising_edges += 1

        self._lcd_bb_last_sck = sck
        self._lcd_bb_last_cs = cs

    def _on_spi3_write(self, data):
        """Handle SPI3 data write -> route to ILI9341.
        Optimized: when in pixel write mode, write directly to framebuffer
        without going through the state machine for each byte."""
        byte = data & 0xFF
        ili = self.ili9341

        if ili._writing_pixels:
            # Fast path: direct pixel write without state machine overhead
            if ili._pixel_byte_count & 1:
                # Odd byte: complete pixel
                rgb565 = (ili._pixel_high_byte << 8) | byte
                r = ((rgb565 >> 11) & 0x1F) * 255 // 31
                g = ((rgb565 >> 5) & 0x3F) * 255 // 63
                b = (rgb565 & 0x1F) * 255 // 31
                wx = ili._write_x
                wy = ili._write_y
                if 0 <= wx < ili.width and 0 <= wy < ili.height:
                    idx = (wy * ili.width + wx) * 3
                    ili.framebuffer[idx] = r
                    ili.framebuffer[idx + 1] = g
                    ili.framebuffer[idx + 2] = b
                wx += 1
                if wx > ili._col_end:
                    wx = ili._col_start
                    wy += 1
                    if wy > ili._row_end:
                        wy = ili._row_start
                ili._write_x = wx
                ili._write_y = wy
            else:
                ili._pixel_high_byte = byte
            ili._pixel_byte_count += 1

            # Check if window is full
            w = ili._col_end - ili._col_start + 1
            h = ili._row_end - ili._row_start + 1
            if ili._pixel_byte_count >= w * h * 2:
                ili._writing_pixels = False
        else:
            ili.receive_stream_byte(byte)

    def find_peripheral(self, addr):
        """Find peripheral and offset for a given address. O(1) lookup."""
        base = addr & 0xFFFFFC00  # strip low 10 bits (each peripheral fits in 0x400)
        periph = self._periph_map.get(base)
        if periph:
            return periph, addr - base
        return None, 0

    def read_mmio(self, addr, size=4):
        """Read from a memory-mapped peripheral register."""
        # Check system peripherals
        if SYSTICK_BASE <= addr < SYSTICK_BASE + 0x20:
            return self.systick.read(addr - SYSTICK_BASE, size)
        if NVIC_BASE <= addr < NVIC_BASE + 0x400:
            return self.nvic.read(addr - NVIC_BASE, size)
        if SCB_BASE <= addr < SCB_BASE + 0x40:
            return self.scb.read(addr - SCB_BASE, size)

        # Check bit-band alias
        if PERIPH_BB_BASE <= addr <= PERIPH_BB_END:
            return self.bitband.read(addr, size)

        # Check peripheral map
        periph, offset = self.find_peripheral(addr)
        if periph:
            return periph.read(offset, size)

        # Unmapped - return 0
        if self.logger:
            self.logger(f"MMIO read unmapped: {addr:#010x}", "warn", "Memory")
        return 0

    def write_mmio(self, addr, value, size=4):
        """Write to a memory-mapped peripheral register."""
        if SYSTICK_BASE <= addr < SYSTICK_BASE + 0x20:
            self.systick.write(addr - SYSTICK_BASE, value, size)
            return
        if NVIC_BASE <= addr < NVIC_BASE + 0x400:
            self.nvic.write(addr - NVIC_BASE, value, size)
            return
        if SCB_BASE <= addr < SCB_BASE + 0x40:
            self.scb.write(addr - SCB_BASE, value, size)
            return

        if PERIPH_BB_BASE <= addr <= PERIPH_BB_END:
            self.bitband.write(addr, value, size)
            return

        periph, offset = self.find_peripheral(addr)
        if periph:
            periph.write(offset, value, size)
            return

        if self.logger:
            self.logger(f"MMIO write unmapped: {addr:#010x} = {value:#010x}", "warn", "Memory")
