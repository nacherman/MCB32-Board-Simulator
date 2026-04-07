"""
@file      interrupt_ctrl.py
@project   MCB32 Simulator
@author    Nils Achermann
@date      2026-04-05
@license   Apache License 2.0

@brief     Interrupt Controller Models: SysTick, NVIC, BitBandResolver.

SysTickModel: Cortex-M3 24-bit countdown timer, fires IRQ on underflow.
NVICModel: tracks interrupt enable/pending registers (ISER/ISPR/IPR arrays).
BitBandResolver: translates 0x42000000-0x43FFFFFF alias word accesses into
single-bit read/modify/write operations on peripheral registers at 0x40000000.

@dependencies
- .memory_map
"""

from .memory_map import PERIPH_BB_BASE, PERIPH_BASE


# =============================================================================
# SysTick Timer Model
# =============================================================================
class SysTickModel:
    """Cortex-M3 SysTick timer model."""

    def __init__(self, logger=None):
        self.logger = logger
        self.CTRL = 0
        self.LOAD = 0
        self.VAL = 0
        self.CALIB = 0x00009C40  # 10ms calibration at 72MHz / 8
        self._countflag = False
        self._enabled = False
        self._tickint = False
        self._pending_interrupt = False

    def read(self, offset, size=4):
        if offset == 0x00:  # CTRL
            val = self.CTRL
            if self._countflag:
                val |= (1 << 16)
                self._countflag = False  # Clear on read
            return val
        elif offset == 0x04:  # LOAD
            return self.LOAD
        elif offset == 0x08:  # VAL
            return self.VAL
        elif offset == 0x0C:  # CALIB
            return self.CALIB
        return 0

    def write(self, offset, value, size=4):
        if offset == 0x00:  # CTRL
            self.CTRL = value & 0x00010007
            self._enabled = bool(value & 1)
            self._tickint = bool(value & 2)
        elif offset == 0x04:  # LOAD
            self.LOAD = value & 0x00FFFFFF
        elif offset == 0x08:  # VAL
            self.VAL = 0  # Writing any value clears VAL and COUNTFLAG
            self._countflag = False

    def tick(self, cycles):
        """Advance SysTick by given number of CPU cycles.
        Returns True if interrupt should fire."""
        if not self._enabled or self.LOAD == 0:
            return False

        if self.VAL <= cycles:
            self._countflag = True
            self.VAL = self.LOAD - (cycles - self.VAL) % (self.LOAD + 1)
            if self._tickint:
                return True
        else:
            self.VAL -= cycles
        return False


# =============================================================================
# NVIC Model (simplified)
# =============================================================================
class NVICModel:
    """Simplified NVIC - tracks interrupt enable/pending state."""

    def __init__(self, logger=None):
        self.logger = logger
        self.ISER = [0] * 8   # Interrupt Set Enable
        self.ICER = [0] * 8   # Interrupt Clear Enable
        self.ISPR = [0] * 8   # Interrupt Set Pending
        self.ICPR = [0] * 8   # Interrupt Clear Pending
        self.IPR = [0] * 60   # Interrupt Priority (byte-accessible)
        self._regs = {}

    def read(self, offset, size=4):
        if 0x000 <= offset < 0x020:
            return self.ISER[(offset - 0x000) // 4]
        elif 0x080 <= offset < 0x0A0:
            return self.ICER[(offset - 0x080) // 4]
        elif 0x100 <= offset < 0x120:
            return self.ISPR[(offset - 0x100) // 4]
        elif 0x180 <= offset < 0x1A0:
            return self.ICPR[(offset - 0x180) // 4]
        elif 0x300 <= offset < 0x3F0:
            idx = (offset - 0x300)
            if idx < len(self.IPR):
                return self.IPR[idx]
        return self._regs.get(offset, 0)

    def write(self, offset, value, size=4):
        if 0x000 <= offset < 0x020:
            idx = (offset - 0x000) // 4
            self.ISER[idx] |= value  # Write-1-to-set
        elif 0x080 <= offset < 0x0A0:
            idx = (offset - 0x080) // 4
            self.ISER[idx] &= ~value  # Write-1-to-clear
            self.ICER[idx] = value
        elif 0x100 <= offset < 0x120:
            idx = (offset - 0x100) // 4
            self.ISPR[idx] |= value
        elif 0x180 <= offset < 0x1A0:
            idx = (offset - 0x180) // 4
            self.ISPR[idx] &= ~value
        elif 0x300 <= offset < 0x3F0:
            idx = (offset - 0x300)
            if idx < len(self.IPR):
                self.IPR[idx] = value & 0xFF
        else:
            self._regs[offset] = value


# =============================================================================
# Bit-Band Resolver
# =============================================================================
class BitBandResolver:
    """Resolves bit-band alias accesses to actual peripheral register bit operations.

    ARM Cortex-M3 bit-banding maps each bit in the 0x40000000-0x400FFFFF region
    to a word in the 0x42000000-0x43FFFFFF alias region:

    alias_addr = 0x42000000 + (byte_offset * 32) + (bit_number * 4)
    where byte_offset = target_register - 0x40000000
    """

    def __init__(self, peripheral_map, logger=None):
        """
        peripheral_map: dict mapping base_address -> peripheral object
                       Each peripheral must have read(offset, size) and write(offset, value, size)
        """
        self.peripheral_map = peripheral_map
        self.logger = logger

    def resolve_address(self, bb_addr):
        """Convert bit-band alias address to (target_addr, bit_number)."""
        byte_offset = (bb_addr - PERIPH_BB_BASE) // 32
        bit_number = ((bb_addr - PERIPH_BB_BASE) % 32) // 4
        target_addr = PERIPH_BASE + byte_offset
        return target_addr, bit_number

    def _find_peripheral(self, addr):
        """Find the peripheral that owns this address. O(1) lookup."""
        base = addr & 0xFFFFFC00
        periph = self.peripheral_map.get(base)
        if periph:
            return periph, addr - base
        return None, 0

    def read(self, bb_addr, size=4):
        target_addr, bit = self.resolve_address(bb_addr)
        periph, offset = self._find_peripheral(target_addr)

        if periph is None:
            return 0

        # Align to 32-bit register boundary and adjust bit position.
        # Bit-band targets a byte address; if it's not word-aligned,
        # the bit position within the 32-bit register must be shifted.
        reg_offset = offset & ~0x3
        actual_bit = bit + (offset & 0x3) * 8
        reg_val = periph.read(reg_offset, 4)
        return (reg_val >> actual_bit) & 1

    def write(self, bb_addr, value, size=4):
        target_addr, bit = self.resolve_address(bb_addr)
        periph, offset = self._find_peripheral(target_addr)

        if periph is None:
            return

        reg_offset = offset & ~0x3
        actual_bit = bit + (offset & 0x3) * 8
        reg_val = periph.read(reg_offset, 4)

        if value & 1:
            reg_val |= (1 << actual_bit)
        else:
            reg_val &= ~(1 << actual_bit)

        periph.write(reg_offset, reg_val, 4)
