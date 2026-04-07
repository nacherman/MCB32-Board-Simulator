"""
@file      sim_engine.py
@project   MCB32 Simulator
@author    Nils Achermann
@date      2026-04-05
@license   Apache License 2.0

@brief     SimulationEngine - MCB32 Board Simulator core.

QThread subclass that drives the Unicorn ARM Cortex-M3 emulation loop.
Peripheral I/O is routed through the C engine (stm32_periph.dll) via
ctypes MMIO hooks. ELF loading and DLL setup are in sibling modules.

@dependencies
- struct, ctypes, threading, time
- PyQt5.QtCore, PyQt5.QtGui
- unicorn
- .constants, .periph_loader, .elf_loader
"""

import struct
import ctypes
import threading
import time
import sys
import subprocess
import os
import tempfile
import uuid

from PyQt5.QtCore import QThread, pyqtSignal
from PyQt5.QtGui import QImage

try:
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_PROT_ALL
    from unicorn.arm_const import (
        UC_ARM_REG_SP, UC_ARM_REG_PC, UC_ARM_REG_LR,
        UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
        UC_ARM_REG_R12, UC_ARM_REG_XPSR
    )
    HAS_UNICORN = True
except ImportError:
    HAS_UNICORN = False

from .constants import (
    FLASH_BASE, PERIPH_BASE, PERIPH_SIZE,
    SYS_BASE, SYSTICK_EXCEPTION,
)
from .periph_loader import load_periph_engine
from .elf_loader import load_elf, install_mmio_hooks


class SimulationEngine(QThread):
    log_message      = pyqtSignal(str, str, str)
    led_changed      = pyqtSignal(int, int)
    p0_changed       = pyqtSignal(int, int)
    tft_updated      = pyqtSignal(QImage)
    simulation_error = pyqtSignal(str)

    SYSTICK_CYCLES = 72000   # 1 ms at 72 MHz
    FRAME_INTERVAL = 0.033   # ~30 FPS
    _frozen_unicorn_checked = False
    _frozen_unicorn_ok = False

    def __init__(self, hw_state, parent=None):
        super().__init__(parent)
        # Unicorn's JIT needs substantial stack space — PyInstaller frozen binaries
        # default to a smaller stack than the Python interpreter, causing a
        # STATUS_STACK_BUFFER_OVERRUN crash during tight ARM loops.
        self.setStackSize(8 * 1024 * 1024)  # 8 MB
        self.hw = hw_state
        self._running = False
        self._uc = None
        self._mutex = threading.Lock()
        self._vector_table = None
        self._total_cycles = 0
        self._touch_logged = False
        self._fps = 0.0
        self._fps_counter = 0
        self._fps_timer = 0.0
        # C peripheral engine (set by load_periph_engine)
        self._eng = None       # engine object returned by load_periph_engine()
        self._hw_state = None  # ctypes pointer to STM32_State (eng.hw_state)
        self._periph = None    # raw ctypes DLL (eng.dll)
        self._periph_buf = None
        self._last_led_state = 0
        self._last_gpioe_odr = 0
        self._last_p0_state = 0
        # TouchP0 mask addresses (found from ELF symbols)
        self._touchp0_all_addr = 0
        self._touchp0_arr_addr = 0
        self._touchp0_enabled = False
        self._tsc_touch_handle_addr = 0
        # Touch minimum hold: firmware polls every 25ms sim time, quick
        # clicks get missed.  Keep touch pressed for >= 50 steps (50ms).
        self._touch_hold_remaining = 0
        self._touch_last_raw_x = 0
        self._touch_last_raw_y = 0
        # SysTick nesting prevention — Cortex-M3 can't preempt itself
        self._systick_active = False
        # Debug: periodic state dump
        self._debug_dump_interval = 5.0  # seconds
        self._debug_dump_timer = 0.0
        self._last_p0_val = -1  # track P0 input changes for logging
    def _log(self, msg, level="", category="System"):
        self.log_message.emit(msg, level, category)

    # =========================================================================
    # ELF Loading — delegates to periph_loader and elf_loader
    # =========================================================================
    def load_elf(self, elf_path):
        if not HAS_UNICORN:
            raise ImportError("pip install unicorn")
        if not self._check_frozen_unicorn_runtime():
            raise ImportError(
                "Packaged Unicorn runtime self-test failed. "
                "Use the source Python run for full simulation."
            )

        # Create Unicorn instance
        uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        self._uc = uc

        # Load ELF first (memory maps + firmware), defer MMIO hooks until
        # after C peripheral engine is initialized.
        info = load_elf(
            uc, elf_path, self._log,
            hook_periph_write=self._hook_periph_write,
            hook_periph_read=self._hook_periph_read,
            hook_bb_write=self._hook_bb_write,
            hook_bb_read=self._hook_bb_read,
            hook_sys_write=self._hook_sys_write,
            hook_sys_read=self._hook_sys_read,
            hook_unmapped=self._hook_unmapped,
            install_hooks=False,
        )

        # Load C peripheral engine
        eng = load_periph_engine(self._log)
        self._eng = eng
        self._hw_state = eng.hw_state
        self._periph = eng.dll
        self._periph_buf = eng.buf

        # Cache hot-path function references on self (matches original layout)
        self._c_write            = eng.c_write
        self._c_read             = eng.c_read
        self._c_bb_write         = eng.c_bb_write
        self._c_bb_read          = eng.c_bb_read
        self._c_sys_write        = eng.c_sys_write
        self._c_sys_read         = eng.c_sys_read
        self._c_tick             = eng.c_tick
        self._c_systick_pending  = eng.c_systick_pending
        self._c_set_gpio_input   = eng.c_set_gpio_input
        self._c_set_touch        = eng.c_set_touch
        self._c_set_touch_raw    = eng.c_set_touch_raw
        self._c_set_adc_channel  = eng.c_set_adc_channel
        self._c_get_fb_width     = eng.c_get_fb_width
        self._c_get_fb_height    = eng.c_get_fb_height
        self._c_copy_framebuffer = eng.c_copy_framebuffer
        self._c_lcd_dirty        = eng.c_lcd_dirty
        self._c_count_nonblack   = eng.c_count_nonblack
        self._c_get_pixel        = eng.c_get_pixel
        self._c_get_gpio_odr     = eng.c_get_gpio_odr
        self._c_count_color_region = eng.c_count_color_region
        self._c_save_lcd_spi     = eng.c_save_lcd_spi
        self._c_restore_lcd_spi  = eng.c_restore_lcd_spi

        install_mmio_hooks(
            uc,
            self._hook_periph_write,
            self._hook_periph_read,
            self._hook_bb_write,
            self._hook_bb_read,
            self._hook_sys_write,
            self._hook_sys_read,
            self._hook_unmapped,
        )

        self._vector_table          = info['vector_table']
        self._tsc_touch_handle_addr = info['tsc_touch_handle_addr']
        self._showp0p1_addr         = info['showp0p1_addr']
        self._touchp0_all_addr      = info['touchp0_all_addr']
        self._touchp0_arr_addr      = info['touchp0_arr_addr']
        self._cal_addrs             = info['cal_addrs']

        # GPIO sync hooks disabled for now — periph_write GPIOE sync
        # handles the P1 output state. Code hooks have too much overhead.

        # Pre-enable SysTick ONLY if the firmware has a real SysTick handler.
        # Firmware that doesn't define a SysTick handler (e.g. simple GPIO
        # test programs) uses Keil's default handler which is an infinite
        # loop (B . = 0xE7FE).  Delivering SysTick to such firmware would
        # freeze execution permanently.
        if not self._is_default_handler(self._vector_table[SYSTICK_EXCEPTION]):
            try:
                self._c_sys_write(self._hw_state, 0xE000E014, 71999)
                self._c_sys_write(self._hw_state, 0xE000E010, 0x07)
                self._log("SysTick pre-enabled (72 kHz, 1 ms/tick)", "debug", "System")
            except Exception as _e:
                self._log(f"SysTick pre-enable failed: {_e}", "warn", "System")
        else:
            self._log("SysTick handler is default (infinite loop) — skipping pre-enable", "debug", "System")

        # Initial sync: write C engine state to Unicorn memory
        self._sync_periph_to_uc()

    def _check_frozen_unicorn_runtime(self):
        """
        No longer necessary because LIBUNICORN_PATH properly configures the PyInstaller
        bundled DLL path, so importing unicorn will not crash the UI runtime.
        """
        return True
    # =========================================================================
    # Unicorn Hooks — route ALL MMIO through C engine
    # =========================================================================
    def _hook_periph_write(self, uc, access, addr, size, value, user_data):
        """Peripheral write: update C engine state."""
        self._c_write(self._hw_state, addr, value, size)

    def _hook_periph_read(self, uc, access, addr, size, value, user_data):
        """Peripheral read: inject C engine computed value into Unicorn memory.
        Always read from word-aligned address so byte reads at odd offsets
        (e.g., LDRB from 0x4001180D = GPIOE ODR byte 1) get the correct byte
        from the full 32-bit register value."""
        word_addr = addr & ~3
        val = self._c_read(self._hw_state, word_addr, 4)
        uc.mem_write(word_addr, struct.pack('<I', val))

    def _hook_bb_write(self, uc, access, addr, size, value, user_data):
        """Bit-band write: atomic RMW through C engine.
        Do NOT eagerly sync GPIOE ODR to Unicorn — the periph_read hook
        handles on-demand sync. Eager sync prevents TSC_P0P1Refresh from
        detecting P1 state changes (oldP1 always == newP1)."""
        self._c_bb_write(self._hw_state, addr, value)

    def _hook_bb_read(self, uc, access, addr, size, value, user_data):
        """Bit-band read: compute bit value through C engine."""
        val = self._c_bb_read(self._hw_state, addr)
        uc.mem_write(addr, struct.pack('<I', val))

    def _hook_sys_write(self, uc, access, addr, size, value, user_data):
        """System register write (SysTick, NVIC, SCB)."""
        self._c_sys_write(self._hw_state, addr, value)

    def _hook_sys_read(self, uc, access, addr, size, value, user_data):
        """System register read."""
        val = self._c_sys_read(self._hw_state, addr)
        uc.mem_write(addr, struct.pack('<I', val))

    def _hook_sync_gpio_state(self, uc, address, size, user_data):
        """Code hook at library display functions — sync GPIOE IDR/ODR and
        GPIOC IDR to Unicorn memory for correct P1/P0 reads."""
        try:
            hs = self._hw_state
            # GPIOE IDR + ODR (P1 outputs)
            for off in (0x08, 0x0C):
                v = self._c_read(hs, 0x40011800 + off, 4)
                uc.mem_write(0x40011800 + off, struct.pack('<I', v))
            # GPIOC IDR (P0 inputs)
            v = self._c_read(hs, 0x40011008, 4)
            uc.mem_write(0x40011008, struct.pack('<I', v))
        except Exception:
            pass

    def _hook_unmapped(self, uc, access, addr, size, value, user_data):
        try:
            uc.mem_map(addr & ~0xFFF, 0x1000, UC_PROT_ALL)
        except:
            pass
        return True

    # =========================================================================
    # Sync C engine state to Unicorn memory
    # =========================================================================
    def _sync_periph_to_uc(self):
        """Bulk sync all peripheral register state from C engine to Unicorn memory."""
        self._periph.stm32_sync_periph_to_buffer(self._hw_state, self._periph_buf, PERIPH_SIZE)
        try:
            self._uc.mem_write(PERIPH_BASE, bytes(self._periph_buf))
        except:
            pass

    # =========================================================================
    # Exception Handling
    # =========================================================================
    def _fix_exc_return(self):
        pc = self._uc.reg_read(UC_ARM_REG_PC)
        if pc >= 0xFFFFFFF0:
            try:
                sp = self._uc.reg_read(UC_ARM_REG_SP)
                f = struct.unpack('<8I', bytes(self._uc.mem_read(sp, 32)))
                self._uc.reg_write(UC_ARM_REG_R0, f[0])
                self._uc.reg_write(UC_ARM_REG_R1, f[1])
                self._uc.reg_write(UC_ARM_REG_R2, f[2])
                self._uc.reg_write(UC_ARM_REG_R3, f[3])
                self._uc.reg_write(UC_ARM_REG_R12, f[4])
                self._uc.reg_write(UC_ARM_REG_LR, f[5])
                self._uc.reg_write(UC_ARM_REG_PC, f[6] & ~1)
                self._uc.reg_write(UC_ARM_REG_XPSR, f[7] | 0x01000000)
                self._uc.reg_write(UC_ARM_REG_SP, sp + 32)
            except:
                pass
            # Restore LCD SPI DC state that was saved before the ISR ran.
            # This prevents the ISR's SPI writes from corrupting the
            # interrupted code's dc_valid/pending_dc.
            if getattr(self, '_systick_active', False):
                self._c_restore_lcd_spi(self._hw_state)
                self._systick_active = False

    def _is_default_handler(self, addr):
        """Check if addr points to a default infinite-loop handler.
        Keil's startup code uses 'B .' (0xE7FE in Thumb) as the default
        handler for all unclaimed exceptions.  Delivering an interrupt to
        such a handler would freeze the firmware permanently."""
        if not addr or addr == 0xFFFFFFFF:
            return True
        try:
            insn = struct.unpack('<H', bytes(self._uc.mem_read(addr & ~1, 2)))[0]
            return insn == 0xE7FE  # B . (branch to self)
        except:
            return True

    def _deliver_systick_interrupt(self):
        """Inject SysTick interrupt inline (push exception frame, set PC to handler)."""
        uc = self._uc
        if not self._vector_table:
            return
        handler = self._vector_table[SYSTICK_EXCEPTION]
        if self._is_default_handler(handler):
            return
        # Save LCD SPI DC state before the ISR runs.  The ISR may do its
        # own 9-bit SPI writes that consume/overwrite dc_valid/pending_dc.
        # On real hardware the DC bit is already on the wire, so the ISR
        # can't corrupt it.  Restore happens in _fix_exc_return.
        self._c_save_lcd_spi(self._hw_state)
        self._systick_active = True
        try:
            pc = uc.reg_read(UC_ARM_REG_PC)
            if pc >= 0xFFFFFFF0:
                return
            lr = uc.reg_read(UC_ARM_REG_LR)
            r0 = uc.reg_read(UC_ARM_REG_R0)
            r1 = uc.reg_read(UC_ARM_REG_R1)
            r2 = uc.reg_read(UC_ARM_REG_R2)
            r3 = uc.reg_read(UC_ARM_REG_R3)
            r12 = uc.reg_read(UC_ARM_REG_R12)
            xpsr = uc.reg_read(UC_ARM_REG_XPSR)
            sp = uc.reg_read(UC_ARM_REG_SP)
            sp -= 32
            frame = struct.pack('<8I', r0, r1, r2, r3, r12, lr, pc | 1, xpsr)
            uc.mem_write(sp, frame)
            uc.reg_write(UC_ARM_REG_SP, sp)
            uc.reg_write(UC_ARM_REG_LR, 0xFFFFFFF9)
            uc.reg_write(UC_ARM_REG_PC, handler & ~1)
            uc.reg_write(UC_ARM_REG_XPSR, xpsr | 0x01000000)
        except:
            pass

    def _step(self, count):
        pc = self._uc.reg_read(UC_ARM_REG_PC)
        if pc >= 0xFFFFFFF0:
            self._fix_exc_return()
            pc = self._uc.reg_read(UC_ARM_REG_PC)
        try:
            self._uc.emu_start(pc | 1, 0, count=count)
        except Exception as e:
            self._log(f"Emulation error at PC=0x{pc:08X}: {e}", "error", "System")
            import traceback
            self._log(f"Traceback: {traceback.format_exc()}", "debug", "System")
            self._running = False
            raise e
        # Do NOT fix exc_return here — let the main loop skip the SysTick
        # check when PC is in EXC_RETURN range, then fix at START of next
        # _step.  Fixing here + immediately delivering the next SysTick
        # starves the main thread (ISR fires every batch, main code never
        # runs between _fix_exc_return and the next _deliver_systick).
        self._total_cycles += count
        self._c_tick(self._hw_state, count)

    # =========================================================================
    # Main Emulation Loop
    # =========================================================================
    def run(self):
        if not self._uc:
            self._log("No firmware!", "error", "System")
            return

        # Allow Unicorn's QEMU TCG JIT on this thread.
        # (1) ACG opt-out: PyInstaller may enable ProcessDynamicCodePolicy which
        #     blocks VirtualProtect(PAGE_EXECUTE_*).  Per-thread opt-out allows JIT.
        # (2) CET shadow stack opt-out: PyInstaller bootloader enables CET.
        #     Unicorn's TCG JIT generates native code with irregular CALL/RET patterns
        #     that violate the shadow stack → STATUS_STACK_BUFFER_OVERRUN (0xC0000409).
        #     NtSetInformationThread(ThreadCetUserShadowStackPolicy=0x3D, policy=0)
        #     disables the shadow stack for this thread.  Requires AllowThreadOptOut
        #     (CET_STRICT=False in PE GuardFlags), which the current bootloader has.
        if sys.platform == 'win32':
            try:
                import ctypes as _ct_run
                _THREAD_DYNAMIC_CODE_ALLOW = _ct_run.c_uint32(1)
                _ct_run.windll.kernel32.SetThreadInformation(
                    _ct_run.windll.kernel32.GetCurrentThread(),
                    2,  # ThreadDynamicCodePolicy (ACG opt-out)
                    _ct_run.byref(_THREAD_DYNAMIC_CODE_ALLOW),
                    4,
                )
            except Exception:
                pass
            try:
                import ctypes as _ct_cet
                _cet_policy = _ct_cet.c_uint32(0)  # 0 = opt out / disable shadow stack
                _ct_cet.windll.kernel32.SetThreadInformation(
                    _ct_cet.windll.kernel32.GetCurrentThread(),
                    4,  # ThreadCetUserShadowStackPolicy (Windows 10 20H1+)
                    _ct_cet.byref(_cet_policy),
                    4,
                )
            except Exception:
                pass

        self._running = True
        self._total_cycles = 0
        self._log("Emulation started", "info", "System")

        last_frame = time.perf_counter()
        self._fps_timer = time.perf_counter()
        self._fps_counter = 0

        try:
            while self._running:
                # === Re-inject touch calibration matrix every batch ===
                # The firmware's main loop corrupts the cal matrix at 0x20000028–0x20000040
                # (divider, An-Fn) by writing unrelated data to those SRAM addresses.
                # TSC_TouchHandle calls getTSCxy which reads the matrix during a SysTick ISR
                # batch.  By re-injecting BEFORE every _step(), the ISR batch always starts
                # with fresh correct values, regardless of what the previous batch wrote.
                # Identity mapping: TSC_X = raw_x * 240/4096 ≈ display_y,
                #                   TSC_Y = raw_y * 320/4096 ≈ display_x
                _ca = self._cal_addrs
                if len(_ca) >= 7 and self._total_cycles > 2_000_000:
                    try:
                        _p = struct.pack
                        self._uc.mem_write(_ca['divider'], _p('<i', 4096))
                        self._uc.mem_write(_ca['An'],      _p('<i', 240))
                        self._uc.mem_write(_ca['Bn'],      _p('<i', 0))
                        self._uc.mem_write(_ca['Cn'],      _p('<i', 0))
                        self._uc.mem_write(_ca['Dn'],      _p('<i', 0))
                        self._uc.mem_write(_ca['En'],      _p('<i', 320))
                        self._uc.mem_write(_ca['Fn'],      _p('<i', 0))
                    except Exception:
                        pass

                # === Force TouchAllP0 = 0xFF ===
                # GPIOC PC0-PC7 are now pull-up (IDR=1), so P0_x = TouchP0[x] AND 1 = TouchP0[x].
                # TouchAllP0 must stay 0xFF so the P0 byte-wide macro also works.
                # The proprietary library resets TouchAllP0 in some paths; override unconditionally.
                if self._touchp0_all_addr and self._total_cycles > 2_000_000:
                    try:
                        self._uc.mem_write(self._touchp0_all_addr, bytes([0xFF]))
                    except Exception:
                        pass

                # === Execute one batch ===
                self._step(self.SYSTICK_CYCLES)

                # === Sync RCC ready flags to Unicorn memory ===
                # Unicorn's write-after-hook overwrites our computed values.
                # Syncing once per step ensures firmware polling loops see
                # correct ready flags within one 72000-cycle batch.
                try:
                    for rcc_off in (0, 4):  # CR, CFGR
                        v = self._c_read(self._hw_state, 0x40021000 + rcc_off, 4)
                        self._uc.mem_write(0x40021000 + rcc_off, struct.pack('<I', v))
                except:
                    pass

                # === SysTick check ===
                # Skip when PC is in EXC_RETURN range (ISR just finished).
                # Also skip if we're already inside a SysTick ISR — Cortex-M3
                # SysTick can't preempt itself (same priority).  The pending
                # flag stays set and fires immediately when the ISR returns.
                pc_now = self._uc.reg_read(UC_ARM_REG_PC)
                if (pc_now < 0xFFFFFFF0
                    and not self._systick_active
                    and self._c_systick_pending(self._hw_state)):
                    self._deliver_systick_interrupt()

                # === Input sync ===
                with self._mutex:
                    hw = self.hw
                    p = self._periph
                    hs = self._hw_state

                    # P0 inputs (GPIOC bits 0-7): PC0-PC7 are input-with-pull-up.
                    # IDR bits 0-7 are now always 1 (pull-up) — P0_x = TouchP0[x] AND 1 = TouchP0[x].
                    # GUI P0 buttons write directly to TouchP0[i] in firmware RAM so the
                    # library's P0_x macro sees them without going through GPIOC IDR.
                    p0_val = 0
                    for i in range(8):
                        if hw.P0[i]:
                            p0_val |= (1 << i)
                    if p0_val and self._touchp0_arr_addr and self._total_cycles > 2_000_000:
                        try:
                            tp0 = bytearray(self._uc.mem_read(self._touchp0_arr_addr, 8))
                            for i in range(8):
                                if hw.P0[i]:
                                    tp0[i] = 1  # assert this bit for the GUI button
                            self._uc.mem_write(self._touchp0_arr_addr, bytes(tp0))
                        except Exception:
                            pass

                    # Button0 on PA0, Button1 on PC13
                    gpioa_input = hw.button0 & 1
                    # Only drive PC13 (button1) — bits 0-7 left un-driven for pull-up
                    gpioc_input = (hw.button1 & 1) << 13
                    # Joystick on PD11-15
                    gpiod_input = ((hw.joy_right & 1) << 11) | ((hw.joy_up & 1) << 12) | \
                                  ((hw.joy_left & 1) << 13) | ((hw.joy_down & 1) << 14) | \
                                  ((hw.joy_select & 1) << 15)

                    self._c_set_gpio_input(hs, 0, gpioa_input)
                    self._c_set_gpio_input(hs, 2, gpioc_input)
                    self._c_set_gpio_input(hs, 3, gpiod_input)

                # Touch — inject known-good calibration matrix + matching raw values.
                # The firmware's InitTouchScreen runs a calibration that produces
                # garbage values (nobody touches screen during sim calibration).
                # Fix: after firmware boots, overwrite the cal matrix with known
                # values, then compute raw ADS7846 values that round-trip correctly.
                #
                # Firmware uses: TSC_X = (An*rx + Bn*ry + Cn)/Div
                #                TSC_Y = (Dn*rx + En*ry + Fn)/Div
                # From testing: TSC_X ≈ display_y, TSC_Y ≈ display_x
                # So we set up cal matrix:  TSC_X = rx*240/4096  (display Y axis)
                #                           TSC_Y = ry*320/4096  (display X axis)
                # Div=4096, An=240, Bn=0, Cn=0, Dn=0, En=320, Fn=0
                if hw.touched:
                    # Compute raw ADS7846 values for the injected cal matrix.
                    dx, dy = hw.touch_x, hw.touch_y
                    raw_x = max(0, min(4095, (dy * 4096) // 240))
                    # Firmware's TCS_SPI_ReadPos inverts Y: stored_y = 4095 - raw_y,
                    # so TSCy = 320*(4095 - raw_y)/4096 ≈ 320 - display_x.
                    # This maps correctly to the pit array: bit 0 at left (low display_x
                    # → high TSCy ≈ 299), bit 7 at right (high display_x → low TSCy ≈ 47).
                    raw_y = max(0, min(4095, (dx * 4096) // 320))
                    self._c_set_touch_raw(hs, raw_x, raw_y, 1)
                    self._touch_last_raw_x = raw_x
                    self._touch_last_raw_y = raw_y
                    self._touch_hold_remaining = 50  # hold for >=50ms sim time
                    if not getattr(self, '_touch_logged', False):
                        self._log(f"Touch: GUI({dx},{dy}) -> raw_x={raw_x} raw_y={raw_y} -> expected TSCx≈{dy} TSCy≈{320-dx}", "debug", "Touch")
                        self._touch_logged = True
                else:
                    if self._touch_hold_remaining > 0:
                        # GUI released but hold period active — keep touch pressed
                        # so firmware service cycle (every 25ms) sees it.
                        self._touch_hold_remaining -= 1
                        self._c_set_touch_raw(hs, self._touch_last_raw_x,
                                              self._touch_last_raw_y, 1)
                    else:
                        if getattr(self, '_touch_logged', False):
                            self._log("Touch RELEASED", "debug", "Touch")
                            self._touch_logged = False
                        self._c_set_touch(hs, 0, 0, 0)

                    # ADC (potentiometer on channel 14)
                    pot_raw = (hw.pot_value * 4095) // 255 if hw.pot_value > 0 else 0
                    self._c_set_adc_channel(hs, 14, pot_raw)

                    # === Check LED state changes (GPIOE ODR bits 8-15) ===
                    odr = self._c_read(self._hw_state, 0x4001180C, 4)
                    led_state = (odr >> 8) & 0xFF
                    if led_state != self._last_led_state:
                        for i in range(8):
                            old_bit = (self._last_led_state >> i) & 1
                            new_bit = (led_state >> i) & 1
                            if old_bit != new_bit:
                                try:
                                    self.led_changed.emit(i, new_bit)
                                except:
                                    pass
                        self._last_led_state = led_state

                    # === Check P0 readback (TouchP0[] in firmware RAM) ===
                    # Mirrors the LED readback above so the port monitor can reflect
                    # the library's effective P0 state. Writes to a separate
                    # hw.P0_display[] field via p0_changed signal — existing user-input
                    # path (hw.P0[] → TouchP0[]) is untouched.
                    if self._touchp0_arr_addr:
                        try:
                            tp0_bytes = bytes(self._uc.mem_read(self._touchp0_arr_addr, 8))
                            new_p0_state = 0
                            for i in range(8):
                                if tp0_bytes[i]:
                                    new_p0_state |= (1 << i)
                            if new_p0_state != self._last_p0_state:
                                for i in range(8):
                                    old_bit = (self._last_p0_state >> i) & 1
                                    new_bit = (new_p0_state >> i) & 1
                                    if old_bit != new_bit:
                                        try:
                                            self.p0_changed.emit(i, new_bit)
                                        except:
                                            pass
                                self._last_p0_state = new_p0_state
                        except:
                            pass

                    # === TouchAllP0 status log ===
                    if not self._touchp0_enabled and (led_state & 0x01) and self._touchp0_all_addr:
                        self._touchp0_enabled = True
                        self._log("P0 input system active: GPIOC pull-up + TouchP0 library-managed "
                                  f"(all_addr=0x{self._touchp0_all_addr:08X}, "
                                  f"arr_addr=0x{self._touchp0_arr_addr:08X})",
                                  "info", "System")

                    # Sync GPIOC IDR for P0 input reads (firmware reads via bit-band
                    # which goes through hooks, but TSC_P0P1Refresh reads via LDRB).
                    # Do NOT sync GPIOE ODR here — let the periph_read hook handle
                    # it on-demand so TSC_P0P1Refresh can detect P1 changes.
                    try:
                        cidr = self._c_read(self._hw_state, 0x40011008, 4)
                        self._uc.mem_write(0x40011008, struct.pack('<I', cidr))
                    except:
                        pass

                    # === Frame update ===
                    now = time.perf_counter()
                    if now - last_frame > self.FRAME_INTERVAL:
                        try:
                            hs = self._hw_state
                            w = self._c_get_fb_width(hs)
                            h = self._c_get_fb_height(hs)
                            fb_size = w * h * 3
                            buf = (ctypes.c_uint8 * fb_size)()
                            self._c_copy_framebuffer(hs, buf, fb_size)
                            img = QImage(bytes(buf), w, h, w * 3, QImage.Format_RGB888).copy()
                            if w == 240 and h == 320:
                                from PyQt5.QtGui import QTransform
                                # GRAM is 240×320 (portrait). Rotate 90° CW to get
                                # landscape 320×240 display orientation.
                                img = img.transformed(QTransform().rotate(90))
                            # Debug overlay: draw touch markers by writing pixels directly
                            if hw.touched and hasattr(self, '_touch_cal_matrix') and self._touch_cal_matrix:
                                try:
                                    gx, gy = hw.touch_x, hw.touch_y
                                    An, Bn, Cn, Dn, En, Fn, Div, det = self._touch_cal_matrix
                                    ts = self._periph.stm32_get_lcd_debug(self._hw_state, 21)
                                    act_rx = ts >> 16
                                    act_ry = ts & 0xFFFF
                                    fwd_x = (An * act_rx + Bn * act_ry + Cn) // Div
                                    fwd_y = (Dn * act_rx + En * act_ry + Fn) // Div
                                    # Draw RED cross at GUI touch pos, GREEN at lib fwd pos
                                    iw, ih = img.width(), img.height()
                                    for dx in range(-6, 7):
                                        for px, py, r, g, b in [
                                            (gx+dx, gy, 255, 0, 0), (gx, gy+dx, 255, 0, 0),
                                            (fwd_x+dx, fwd_y, 0, 255, 0), (fwd_x, fwd_y+dx, 0, 255, 0),
                                        ]:
                                            if 0 <= px < iw and 0 <= py < ih:
                                                img.setPixel(px, py, (r << 16) | (g << 8) | b)
                                    self._debug_overlay_info = f"GUI({gx},{gy}) Lib({fwd_x},{fwd_y}) raw({act_rx},{act_ry})"
                                except:
                                    pass
                            self.tft_updated.emit(img)
                        except:
                            pass
                        last_frame = now

                    self._fps_counter += 1
                    elapsed = now - self._fps_timer
                    if elapsed >= 1.0:
                        self._fps = self._fps_counter / elapsed
                        self._fps_counter = 0
                        self._fps_timer = now

                    # === Debug: log P0 input changes ===
                    if p0_val != self._last_p0_val:
                        self._log(f"P0 input changed: 0x{p0_val:02X} "
                                  f"(bits: {p0_val:08b})", "debug", "P0")
                        self._last_p0_val = p0_val

                    # === Debug: periodic state dump ===
                    if now - self._debug_dump_timer > self._debug_dump_interval:
                        self._debug_dump_timer = now
                        try:
                            # Read TouchAllP0 from firmware RAM
                            tap0 = 0
                            if self._touchp0_all_addr:
                                raw = bytes(self._uc.mem_read(self._touchp0_all_addr, 1))
                                tap0 = raw[0]
                            # GPIOC IDR (what C engine returns for P0 pins)
                            cidr_val = self._c_read(self._hw_state, 0x40011008, 4)
                            self._log(
                                f"[DBG] cycles={self._total_cycles/1e6:.0f}M "
                                f"fps={self._fps:.1f} "
                                f"LEDs=0x{led_state:02X} "
                                f"P0_in=0x{p0_val:02X} "
                                f"GPIOC_IDR=0x{cidr_val:04X} "
                                f"TouchAllP0=0x{tap0:02X} "
                                f"tp0_en={self._touchp0_enabled}",
                                "debug", "System")
                        except:
                            pass

                    # Yield to Qt (sleep(0) yields CPU without 0.1ms penalty)
                    time.sleep(0)

        except Exception as e:
            self._log(f"Main loop crash: {e}", "error", "System")
            import traceback
            self._log(f"Traceback: {traceback.format_exc()}", "debug", "System")
            self._running = False

        self._log(f"Stopped ({self._total_cycles / 1e6:.0f}M cycles)", "info", "System")

    def stop(self):
        self._running = False
        if self._uc:
            try:
                self._uc.emu_stop()
            except:
                pass
        self.wait(5000)
        if self._hw_state and self._periph:
            self._periph.stm32_destroy(self._hw_state)
            self._hw_state = None
        self._uc = None

