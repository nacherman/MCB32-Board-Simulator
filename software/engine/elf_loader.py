"""
@file      elf_loader.py
@project   MCB32 Simulator
@author    Nils Achermann
@date      2026-04-05
@license   Apache License 2.0

@brief     ELF firmware loader for Unicorn memory maps.

Parses segments and loads them into Unicorn memory.
Handles PT_LOAD segments and falls back to SHF_ALLOC sections.
Also extracts touch-calibration and TSC symbol addresses from the symbol table.

@dependencies
- os, struct
- .constants
- unicorn, elftools
"""

import os
import struct

from .constants import (
    FLASH_BASE, FLASH_SIZE,
    RAM_BASE, RAM_SIZE,
    PERIPH_BASE, PERIPH_SIZE,
    PERIPH_BB_BASE, PERIPH_BB_SIZE,
    SYS_BASE, SYS_SIZE,
)

try:
    from unicorn import (
        Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_PROT_ALL,
        UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE,
        UC_HOOK_MEM_READ_UNMAPPED, UC_HOOK_MEM_WRITE_UNMAPPED,
    )
    from unicorn.arm_const import (
        UC_ARM_REG_SP, UC_ARM_REG_PC, UC_ARM_REG_XPSR
    )
    HAS_UNICORN = True
except ImportError:
    HAS_UNICORN = False

try:
    from elftools.elf.elffile import ELFFile
    HAS_ELFTOOLS = True
except ImportError:
    HAS_ELFTOOLS = False


def install_mmio_hooks(
    uc,
    hook_periph_write,
    hook_periph_read,
    hook_bb_write,
    hook_bb_read,
    hook_sys_write,
    hook_sys_read,
    hook_unmapped,
):
    # === Peripheral hooks ===
    # WRITE hook on entire range — all writes go through C engine
    uc.hook_add(UC_HOOK_MEM_WRITE, hook_periph_write,
                begin=PERIPH_BASE, end=PERIPH_BASE + PERIPH_SIZE)
    # READ hooks ONLY on registers that need computed values.
    # Most registers are synced to Unicorn memory by the write hook,
    # so firmware reads them at native speed without Python overhead.
    # Only these need on-read computation:
    #   GPIO IDR (0x08): depends on pin mode + external input
    #   GPIO ODR (0x0C): may be stale after bit-band writes
    #   SPI SR (0x08): TXE/BSY depend on timing
    #   ADC SR (0x00): EOC depends on timing
    #   TIM SR (0x10): UIF depends on counting
    #   TIM CNT (0x24): computed from elapsed ticks
    for gpio_base in [0x40010800, 0x40010C00, 0x40011000, 0x40011400, 0x40011800]:
        uc.hook_add(UC_HOOK_MEM_READ, hook_periph_read,
                    begin=gpio_base, end=gpio_base + 0x10)  # CRL,CRH,IDR,ODR
    for spi_base in [0x40013000, 0x40003800, 0x40003C00]:  # SPI1,SPI2,SPI3
        uc.hook_add(UC_HOOK_MEM_READ, hook_periph_read,
                    begin=spi_base + 0x08, end=spi_base + 0x10)  # SR,DR
    for adc_base in [0x40012400, 0x40012800]:  # ADC1,ADC2
        uc.hook_add(UC_HOOK_MEM_READ, hook_periph_read,
                    begin=adc_base, end=adc_base + 0x04)  # SR only
        uc.hook_add(UC_HOOK_MEM_READ, hook_periph_read,
                    begin=adc_base + 0x4C, end=adc_base + 0x50)  # DR
    for tim_base in [0x40000000, 0x40000400, 0x40000800, 0x40012C00]:  # TIM2-4,TIM1
        uc.hook_add(UC_HOOK_MEM_READ, hook_periph_read,
                    begin=tim_base + 0x10, end=tim_base + 0x14)  # SR
        uc.hook_add(UC_HOOK_MEM_READ, hook_periph_read,
                    begin=tim_base + 0x24, end=tim_base + 0x28)  # CNT
    # USART SR
    for usart_base in [0x40013800, 0x40004400, 0x40004800]:
        uc.hook_add(UC_HOOK_MEM_READ, hook_periph_read,
                    begin=usart_base, end=usart_base + 0x04)  # SR only
    # RCC: synced per-step in the main loop (not via read hook —
    # too much overhead from firmware polling loops).

    # I2C1/I2C2: need read hooks for SR1/SR2 status (STMPE811 probe)
    for i2c_base in [0x40005400, 0x40005800]:
        uc.hook_add(UC_HOOK_MEM_READ, hook_periph_read,
                    begin=i2c_base, end=i2c_base + 0x24)  # All I2C registers

    # Bit-band: both read and write through C engine
    uc.hook_add(UC_HOOK_MEM_WRITE, hook_bb_write,
                begin=PERIPH_BB_BASE, end=PERIPH_BB_BASE + PERIPH_BB_SIZE)
    uc.hook_add(UC_HOOK_MEM_READ, hook_bb_read,
                begin=PERIPH_BB_BASE, end=PERIPH_BB_BASE + PERIPH_BB_SIZE)

    # System region: SysTick, NVIC, SCB
    uc.hook_add(UC_HOOK_MEM_WRITE, hook_sys_write,
                begin=SYS_BASE, end=SYS_BASE + SYS_SIZE)
    uc.hook_add(UC_HOOK_MEM_READ, hook_sys_read,
                begin=SYS_BASE, end=SYS_BASE + SYS_SIZE)

    # Unmapped memory handler
    uc.hook_add(UC_HOOK_MEM_READ_UNMAPPED | UC_HOOK_MEM_WRITE_UNMAPPED, hook_unmapped)


def load_elf(uc, elf_path, log_fn,
             hook_periph_write, hook_periph_read,
             hook_bb_write, hook_bb_read,
             hook_sys_write, hook_sys_read,
             hook_unmapped, install_hooks=True):
    """Parse an ELF firmware file, map memory regions, install MMIO hooks,
    load all PT_LOAD segments into Unicorn, and extract symbol addresses.

    Args:
        uc            : Unicorn Uc instance (already created).
        elf_path      : Path to the .elf firmware file.
        log_fn        : callable(msg, level, category) for logging.
        hook_*        : Unicorn hook callbacks from SimulationEngine.

    Returns:
        dict with keys:
          'vector_table'         : tuple of 64 uint32 words
          'tsc_touch_handle_addr': int
          'showp0p1_addr'        : int
          'touchp0_all_addr'     : int
          'touchp0_arr_addr'     : int
          'cal_addrs'            : dict of calibration symbol name -> address
          'bytes_loaded'         : int
    """
    if not HAS_UNICORN:
        raise ImportError("pip install unicorn")
    if not HAS_ELFTOOLS:
        raise ImportError("pip install pyelftools")

    log_fn(f"Loading: {os.path.basename(elf_path)}", "info", "System")

    # Map memory regions
    uc.mem_map(FLASH_BASE, FLASH_SIZE, UC_PROT_ALL)
    uc.mem_map(RAM_BASE, RAM_SIZE, UC_PROT_ALL)
    uc.mem_map(PERIPH_BASE, PERIPH_SIZE, UC_PROT_ALL)
    uc.mem_map(PERIPH_BB_BASE, PERIPH_BB_SIZE, UC_PROT_ALL)
    uc.mem_map(SYS_BASE, SYS_SIZE, UC_PROT_ALL)
    uc.mem_map(0xFFFF0000, 0x10000, UC_PROT_ALL)

    if install_hooks:
        install_mmio_hooks(
            uc,
            hook_periph_write,
            hook_periph_read,
            hook_bb_write,
            hook_bb_read,
            hook_sys_write,
            hook_sys_read,
            hook_unmapped,
        )

    # Load ELF segments
    loaded = 0
    with open(elf_path, 'rb') as f:
        elf = ELFFile(f)
        for seg in elf.iter_segments():
            if seg.header.p_type == 'PT_LOAD':
                addr = seg.header.p_paddr
                data = seg.data()
                if len(data) > 0 and addr >= FLASH_BASE:
                    try:
                        uc.mem_write(addr, data)
                        loaded += len(data)
                    except:
                        pass
        if loaded == 0:
            for section in elf.iter_sections():
                if section.header.sh_flags & 0x2:
                    addr = section.header.sh_addr
                    data = section.data()
                    if len(data) > 0 and addr >= FLASH_BASE:
                        try:
                            uc.mem_write(addr, data)
                            loaded += len(data)
                        except:
                            pass

    # Read vector table
    vt_data = uc.mem_read(FLASH_BASE, 256)
    vector_table = struct.unpack('<64I', bytes(vt_data))
    uc.reg_write(UC_ARM_REG_SP, vector_table[0])
    uc.reg_write(UC_ARM_REG_PC, vector_table[1] & ~1)
    uc.reg_write(UC_ARM_REG_XPSR, 0x01000000)

    # EXC_RETURN trampoline
    for addr in range(0xFFFFFFF0, 0x100000000, 2):
        try:
            uc.mem_write(addr & 0xFFFFFFFF, b'\xfe\xe7')
        except:
            pass

    # Find key symbols from ELF (addresses change with each build!)
    tsc_touch_handle_addr = 0
    showp0p1_addr = 0
    touchp0_all_addr = 0
    touchp0_arr_addr = 0
    cal_addrs = {}  # Calibration matrix symbol addresses
    touchp0_size = 0
    cal_symbols = {'divider', 'An', 'Bn', 'Cn', 'Dn', 'En', 'Fn'}
    try:
        with open(elf_path, 'rb') as f2:
            elf2 = ELFFile(f2)
            for section in elf2.iter_sections():
                if section.header.sh_type == 'SHT_SYMTAB':
                    for sym in section.iter_symbols():
                        if sym.name == 'TouchAllP0':
                            touchp0_all_addr = sym.entry.st_value
                        elif sym.name == 'TouchP0':
                            touchp0_arr_addr = sym.entry.st_value
                            touchp0_size = sym.entry.st_size
                        elif sym.name == 'TSC_TouchHandle':
                            tsc_touch_handle_addr = sym.entry.st_value
                        elif sym.name == 'ShowP0P1Pits':
                            showp0p1_addr = sym.entry.st_value
                        elif sym.name in cal_symbols:
                            cal_addrs[sym.name] = sym.entry.st_value
    except:
        pass
    # Fallback for stripped/partial symbol tables: in TouchP0P1 layout,
    # TouchAllP0 is the byte immediately before TouchP0[8].
    if not touchp0_all_addr and touchp0_arr_addr and touchp0_size >= 8:
        touchp0_all_addr = touchp0_arr_addr - 1
    if cal_addrs:
        log_fn(
            f"Touch cal symbols: {', '.join(f'{k}=0x{v:X}' for k, v in sorted(cal_addrs.items()))}",
            "debug", "Touch"
        )

    log_fn(f"Loaded {loaded} bytes. Ready.", "info", "System")

    return {
        'vector_table':          vector_table,
        'tsc_touch_handle_addr': tsc_touch_handle_addr,
        'showp0p1_addr':         showp0p1_addr,
        'touchp0_all_addr':      touchp0_all_addr,
        'touchp0_arr_addr':      touchp0_arr_addr,
        'cal_addrs':             cal_addrs,
        'bytes_loaded':          loaded,
    }
