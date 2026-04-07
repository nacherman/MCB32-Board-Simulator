"""
@file      adc.py
@project   MCB32 Simulator
@author    Nils Achermann
@date      2026-04-05
@license   Apache License 2.0

@brief     ADC1 Peripheral Model for STM32F107VC.

Models ADC channel 14 (PC4) which is wired to the potentiometer on the MCB32
board. set_pot_value() accepts an 8-bit UI slider value and scales it to 12-bit
ADC range. EOC is always set so firmware polling never blocks.

@dependencies
- None
"""


# =============================================================================
# ADC Peripheral Model
# =============================================================================
class ADCPeripheral:
    """ADC1 model - returns potentiometer value on channel 14 (PC4)."""

    def __init__(self, logger=None):
        self.logger = logger
        self.SR = 0x00000000
        self.CR1 = 0
        self.CR2 = 0
        self.SQR1 = 0
        self.SQR3 = 0
        self.DR = 0
        self._pot_value = 0  # 0-4095 (12-bit)
        self._regs = {}

    def set_pot_value(self, value_8bit):
        """Set potentiometer value (0-255 -> 0-4095 12-bit)."""
        self._pot_value = (value_8bit * 4095) // 255

    def read(self, offset, size=4):
        if offset == 0x00:  # SR
            return self.SR | 0x02  # EOC always set
        elif offset == 0x04:
            return self.CR1
        elif offset == 0x08:
            return self.CR2
        elif offset == 0x4C:  # DR
            self.SR &= ~0x02  # Clear EOC on read
            return self._pot_value & 0xFFF
        return self._regs.get(offset, 0)

    def write(self, offset, value, size=4):
        if offset == 0x04:
            self.CR1 = value
        elif offset == 0x08:
            self.CR2 = value
            if value & 0x01:  # ADON
                self.SR |= 0x02  # Set EOC
        elif offset == 0x2C:
            self.SQR1 = value
        elif offset == 0x34:
            self.SQR3 = value
        else:
            self._regs[offset] = value
