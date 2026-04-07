"""
@file      constants.py
@project   MCB32 Simulator
@author    Nils Achermann
@date      2026-04-05
@license   Apache License 2.0

@brief     ARM Cortex-M3 memory map and exception constants for Unicorn emulation.

Matches the STM32F107VC physical memory layout used by the MCB32 board.
These are imported by all other engine modules to avoid duplication.

@dependencies
- None
"""

# Memory map constants
FLASH_BASE = 0x08000000
FLASH_SIZE = 0x00040000
RAM_BASE   = 0x20000000
RAM_SIZE   = 0x00010000
PERIPH_BASE = 0x40000000
PERIPH_SIZE = 0x00100000
PERIPH_BB_BASE = 0x42000000
PERIPH_BB_SIZE = 0x02000000
SYS_BASE   = 0xE0000000
SYS_SIZE   = 0x00100000

SYSTICK_EXCEPTION = 15  # Vector table index for SysTick
