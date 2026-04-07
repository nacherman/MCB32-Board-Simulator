"""
@file      rcc.py
@project   MCB32 Simulator
@author    Nils Achermann
@date      2026-04-05
@license   Apache License 2.0

@brief     RCC (Reset and Clock Control) Peripheral Model.

Tracks APB1ENR/APB2ENR clock-gating enable registers. Firmware writes these
before accessing any peripheral; the model records the state for debugging.
HSI is always marked ready so clock-init sequences complete immediately.

@dependencies
- None
"""


# =============================================================================
# RCC (Reset and Clock Control) Model
# =============================================================================
class RCCPeripheral:
    """Minimal RCC model - tracks clock enable registers."""

    def __init__(self, logger=None):
        self.logger = logger
        self.CR = 0x00000083       # HSI on and ready
        self.CFGR = 0x00000000
        self.CIR = 0x00000000
        self.APB2RSTR = 0
        self.APB1RSTR = 0
        self.AHBENR = 0x00000014
        self.APB2ENR = 0x00000000
        self.APB1ENR = 0x00000000
        self.BDCR = 0
        self.CSR = 0x0C000000      # Reset flags
        self._regs = {}

    def read(self, offset, size=4):
        reg_map = {
            0x00: self.CR, 0x04: self.CFGR, 0x08: self.CIR,
            0x0C: self.APB2RSTR, 0x10: self.APB1RSTR,
            0x14: self.AHBENR, 0x18: self.APB2ENR, 0x1C: self.APB1ENR,
            0x20: self.BDCR, 0x24: self.CSR,
        }
        val = reg_map.get(offset, self._regs.get(offset, 0))
        return val & 0xFFFFFFFF

    def write(self, offset, value, size=4):
        value = value & 0xFFFFFFFF
        if offset == 0x00:
            self.CR = value | 0x00000002  # HSI always ready
        elif offset == 0x04:
            self.CFGR = value
        elif offset == 0x18:
            self.APB2ENR = value
            if self.logger:
                self.logger(f"RCC APB2ENR = {value:#010x}", "debug", "System")
        elif offset == 0x1C:
            self.APB1ENR = value
            if self.logger:
                self.logger(f"RCC APB1ENR = {value:#010x}", "debug", "System")
        else:
            self._regs[offset] = value
