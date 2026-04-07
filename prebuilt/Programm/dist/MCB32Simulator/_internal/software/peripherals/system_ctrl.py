"""
@file      system_ctrl.py
@project   MCB32 Simulator
@author    Nils Achermann
@date      2026-04-05
@license   Apache License 2.0

@brief     System Control Peripheral Stubs: SCB, AFIO, EXTI, USART, Timer.

SCBModel: System Control Block (CPUID, VTOR, AIRCR etc.) for Cortex-M3.
AFIOModel: Alternate Function I/O remapping register store (pass-through).
EXTIModel: External interrupt configuration (IMR/RTSR/FTSR/PR).
USARTPeripheral: Always reports TXE=1 so firmware UART writes never stall.
TimerPeripheral: TIM2/3/4 with prescaler, ARR, and UIF generation.

@dependencies
- None
"""


# =============================================================================
# SCB (System Control Block) Model
# =============================================================================
class SCBModel:
    """Minimal System Control Block."""

    def __init__(self, logger=None):
        self.logger = logger
        self.CPUID = 0x411FC231  # Cortex-M3 r1p1
        self.ICSR = 0
        self.VTOR = 0
        self.AIRCR = 0xFA050000
        self.SCR = 0
        self.CCR = 0x00000200
        self._regs = {}

    def read(self, offset, size=4):
        reg_map = {
            0x00: self.CPUID, 0x04: self.ICSR, 0x08: self.VTOR,
            0x0C: self.AIRCR, 0x10: self.SCR, 0x14: self.CCR,
        }
        return reg_map.get(offset, self._regs.get(offset, 0))

    def write(self, offset, value, size=4):
        if offset == 0x04:
            self.ICSR = value
        elif offset == 0x08:
            self.VTOR = value
        elif offset == 0x0C:
            self.AIRCR = value
        elif offset == 0x10:
            self.SCR = value
        elif offset == 0x14:
            self.CCR = value
        else:
            self._regs[offset] = value


# =============================================================================
# AFIO Model (Alternate Function I/O)
# =============================================================================
class AFIOModel:
    def __init__(self, logger=None):
        self._regs = {}

    def read(self, offset, size=4):
        return self._regs.get(offset, 0)

    def write(self, offset, value, size=4):
        self._regs[offset] = value


# =============================================================================
# EXTI Model
# =============================================================================
class EXTIModel:
    def __init__(self, logger=None):
        self._regs = {}
        self.IMR = 0
        self.EMR = 0
        self.RTSR = 0
        self.FTSR = 0
        self.PR = 0

    def read(self, offset, size=4):
        m = {0x00: self.IMR, 0x04: self.EMR, 0x08: self.RTSR,
             0x0C: self.FTSR, 0x14: self.PR}
        return m.get(offset, self._regs.get(offset, 0))

    def write(self, offset, value, size=4):
        if offset == 0x00: self.IMR = value
        elif offset == 0x04: self.EMR = value
        elif offset == 0x08: self.RTSR = value
        elif offset == 0x0C: self.FTSR = value
        elif offset == 0x14: self.PR = value  # Write 1 to clear
        else: self._regs[offset] = value


# =============================================================================
# USART Model (minimal - keeps TXE=1 so firmware never blocks on UART output)
# =============================================================================
class USARTPeripheral:
    """Minimal USART - always ready to transmit, never receives."""
    def __init__(self, logger=None):
        self._regs = {}

    def read(self, offset, size=4):
        if offset == 0x00:
            return 0xC0  # SR: TXE=1 (bit7) + TC=1 (bit6), RXNE=0
        return self._regs.get(offset, 0)
    def write(self, offset, value, size=4):
        self._regs[offset] = value


# =============================================================================
# Timer Model (TIM2/3/4)
# =============================================================================
class TimerPeripheral:
    def __init__(self, name, logger=None):
        self.name = name
        self.logger = logger
        self._regs = {}
        self.CR1 = 0
        self.SR = 0
        self.CNT = 0
        self.PSC = 0
        self.ARR = 0xFFFF
        self.DIER = 0
        self._enabled = False

    def read(self, offset, size=4):
        m = {0x00: self.CR1, 0x0C: self.DIER, 0x10: self.SR,
             0x24: self.CNT, 0x28: self.PSC, 0x2C: self.ARR}
        return m.get(offset, self._regs.get(offset, 0))

    def write(self, offset, value, size=4):
        if offset == 0x00:
            self.CR1 = value
            self._enabled = bool(value & 1)
        elif offset == 0x0C:
            self.DIER = value
        elif offset == 0x10:
            self.SR = self.SR & ~value  # Write 0 to clear
        elif offset == 0x24:
            self.CNT = value & 0xFFFF
        elif offset == 0x28:
            self.PSC = value & 0xFFFF
        elif offset == 0x2C:
            self.ARR = value & 0xFFFF
        else:
            self._regs[offset] = value

    def tick(self, cycles):
        """Advance timer. Returns True if update interrupt should fire."""
        if not self._enabled or self.ARR == 0:
            return False
        prescaled = cycles // (self.PSC + 1) if self.PSC > 0 else cycles
        self.CNT = (self.CNT + prescaled) & 0xFFFF
        if self.CNT >= self.ARR:
            self.CNT = 0
            self.SR |= 1  # UIF
            if self.DIER & 1:  # UIE
                return True
        return False
