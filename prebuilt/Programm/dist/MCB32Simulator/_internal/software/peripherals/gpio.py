"""
@file      gpio.py
@project   MCB32 Simulator
@author    Nils Achermann
@date      2026-04-05
@license   Apache License 2.0

@brief     GPIO Port Model for STM32F107VC.

Models GPIO ports A-E. IDR reflects ODR for output-mode pins (matching real
STM32 hardware). BSRR/BRR provide atomic set/reset. ODR changes trigger the
on_odr_write callback so the UI and peripheral intercept logic can react.

@dependencies
- .memory_map
"""

from .memory_map import GPIO_CRL, GPIO_CRH, GPIO_IDR, GPIO_ODR, GPIO_BSRR, GPIO_BRR, GPIO_LCKR


# =============================================================================
# GPIO Port Model
# =============================================================================
class GPIOPort:
    """Model of a single GPIO port (A-E)."""

    def __init__(self, name, base_addr, logger=None):
        self.name = name
        self.base_addr = base_addr
        self.logger = logger
        # Registers
        self.CRL = 0x44444444   # Default: input floating
        self.CRH = 0x44444444
        self.IDR = 0x00000000   # Input data register
        self.ODR = 0x00000000   # Output data register
        self.LCKR = 0x00000000
        # Callbacks
        self.on_odr_write = None   # Called when ODR changes
        self.on_idr_change = None  # Called when IDR changes (write-through to Unicorn)
        self.uc_sync = None        # Called to sync register to Unicorn (only for perf-critical hot paths)

    def _get_output_mask(self):
        """Return 16-bit mask: 1 = pin is in output/AF mode (MODE != 00)."""
        mask = 0
        for pin in range(8):
            if (self.CRL >> (pin * 4)) & 0x3:
                mask |= (1 << pin)
        for pin in range(8):
            if (self.CRH >> (pin * 4)) & 0x3:
                mask |= (1 << (pin + 8))
        return mask

    def read(self, offset, size=4):
        if offset == GPIO_CRL:
            val = self.CRL
        elif offset == GPIO_CRH:
            val = self.CRH
        elif offset == GPIO_IDR:
            # Real STM32: output-mode pins reflect ODR in IDR
            output_mask = self._get_output_mask()
            val = (self.IDR & ~output_mask) | (self.ODR & output_mask)
        elif offset == GPIO_ODR:
            val = self.ODR
        elif offset == GPIO_BSRR:
            val = 0
        elif offset == GPIO_BRR:
            val = 0
        elif offset == GPIO_LCKR:
            val = self.LCKR
        else:
            val = 0

        if self.logger:
            self.logger(f"GPIO{self.name} read [{offset:#04x}] = {val:#010x}", "debug", "GPIO")
        return val & 0xFFFFFFFF

    def write(self, offset, value, size=4):
        value = value & 0xFFFFFFFF
        if self.logger:
            self.logger(f"GPIO{self.name} write [{offset:#04x}] = {value:#010x}", "debug", "GPIO")

        if offset == GPIO_CRL:
            self.CRL = value
            if self.uc_sync:
                self.uc_sync(GPIO_CRL, self.CRL)
        elif offset == GPIO_CRH:
            self.CRH = value
            if self.uc_sync:
                self.uc_sync(GPIO_CRH, self.CRH)
        elif offset == GPIO_ODR:
            old = self.ODR
            self.ODR = value & 0xFFFF
            # ODR sync to Unicorn is done via read hooks (not write-time) for performance
            if old != self.ODR and self.on_odr_write:
                self.on_odr_write(self.ODR)
        elif offset == GPIO_BSRR:
            set_bits = value & 0xFFFF
            reset_bits = (value >> 16) & 0xFFFF
            self.ODR = (self.ODR | set_bits) & ~reset_bits
            if self.on_odr_write:
                self.on_odr_write(self.ODR)
        elif offset == GPIO_BRR:
            self.ODR = self.ODR & ~(value & 0xFFFF)
            if self.on_odr_write:
                self.on_odr_write(self.ODR)
        elif offset == GPIO_LCKR:
            self.LCKR = value

    def set_input_bit(self, bit, value):
        """Set a single input bit (for external input simulation)."""
        old = self.IDR
        if value:
            self.IDR |= (1 << bit)
        else:
            self.IDR &= ~(1 << bit)
        if self.IDR != old and self.on_idr_change:
            self.on_idr_change(self.IDR)

    def get_output_bit(self, bit):
        """Read a single output bit."""
        return (self.ODR >> bit) & 1
