"""
@file      sim_worker.py
@project   MCB32 Simulator
@author    Nils Achermann
@date      2026-04-05
@license   Apache License 2.0

@brief     Multiprocess Simulation Worker.

Runs the Unicorn ARM emulation + peripheral models in a separate process,
communicating with the GUI via shared memory (framebuffer) and queues (commands/events).
This avoids GIL contention and lets the GUI remain responsive while
the emulation runs at full speed on a dedicated CPU core.

@dependencies
- os, sys, time, struct, ctypes, multiprocessing
"""

import os
import sys
import time
import struct
import ctypes
import multiprocessing as mp
from multiprocessing import shared_memory

# Try to load the C acceleration library
_accel = None
def _load_accel():
    global _accel
    if _accel is not None:
        return _accel
    dll_name = "accel.dll" if sys.platform == "win32" else "accel.so"
    # Navigate from software/engine/ -> software/ -> root/ -> prebuilt/
    project_root = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
    dll_path = os.path.join(project_root, "prebuilt", dll_name)
    # In frozen exe, __file__ resolves inside _MEIPASS; the prebuilt/ data
    # folder is copied there by the .spec file.
    if not os.path.exists(dll_path) and getattr(sys, 'frozen', False):
        _mei = getattr(sys, '_MEIPASS', os.path.dirname(sys.executable))
        dll_path = os.path.join(_mei, "prebuilt", dll_name)
    print(f"[sim_worker] Searching for accel.dll: {dll_path}")
    print(f"[sim_worker] Exists: {os.path.exists(dll_path)}, Frozen: {getattr(sys, 'frozen', False)}")
    if os.path.exists(dll_path):
        try:
            _accel = ctypes.CDLL(dll_path)
            _accel.accel_reset()
            _accel.accel_spi_byte.argtypes = [ctypes.c_uint8]
            _accel.accel_spi_byte.restype = ctypes.c_int
            has_lcd_cmd = hasattr(_accel, 'accel_lcd_command')
            has_lcd_data = hasattr(_accel, 'accel_lcd_data')
            print(f"[sim_worker] accel.dll loaded: has_lcd_command={has_lcd_cmd}, has_lcd_data={has_lcd_data}")
            if has_lcd_cmd:
                _accel.accel_lcd_command.argtypes = [ctypes.c_uint8]
                _accel.accel_lcd_command.restype = None
            if has_lcd_data:
                _accel.accel_lcd_data.argtypes = [ctypes.c_uint8]
                _accel.accel_lcd_data.restype = None
            # accel_spi_batch is optional (not present in all versions)
            if hasattr(_accel, 'accel_spi_batch'):
                _accel.accel_spi_batch.argtypes = [ctypes.POINTER(ctypes.c_uint8), ctypes.c_int]
                _accel.accel_spi_batch.restype = None
            _accel.accel_copy_framebuffer.argtypes = [ctypes.POINTER(ctypes.c_uint8), ctypes.c_int]
            _accel.accel_copy_framebuffer.restype = None
            _accel.accel_get_width.restype = ctypes.c_int
            _accel.accel_get_height.restype = ctypes.c_int
            _accel.accel_is_writing_pixels.restype = ctypes.c_int
            _accel.accel_get_framebuffer.restype = ctypes.POINTER(ctypes.c_uint8)
            return _accel
        except Exception as e:
            print(f"[sim_worker] Failed to load accel.dll: {e}")
    else:
        print(f"[sim_worker] accel.dll not found at: {dll_path}")
    return None


# Command types for the queue
CMD_STOP = "stop"
CMD_LOAD_ELF = "load_elf"
CMD_SET_INPUT = "set_input"
CMD_TOUCH = "touch"
CMD_RELEASE = "release"
CMD_GET_STATUS = "get_status"

# Event types from worker -> GUI
EVT_LOG = "log"
EVT_LED = "led"
EVT_FRAME_READY = "frame_ready"
EVT_STATUS = "status"
EVT_ERROR = "error"
EVT_LOADED = "loaded"


def _worker_main(cmd_queue, evt_queue, shm_name, shm_size, elf_path):
    """Main function for the simulation worker process."""
    # In a PyInstaller frozen subprocess the main startup code in main.py may
    # not have added 'software/' to sys.path yet.  Add it here so that the
    # peripheral models (peripherals/, engine/, …) are importable.
    import sys as _sys_w, os as _os_w
    _here = _os_w.path.dirname(_os_w.path.abspath(__file__))  # engine/
    _sw = _os_w.path.dirname(_here)                           # software/
    if _sw not in _sys_w.path:
        _sys_w.path.insert(0, _sw)
    # In frozen mode, modules are bundled at the top level of PyInstaller's
    # archive, so no extra path is needed — but add the _MEIPASS root as well
    # to cover all configurations.
    if getattr(_sys_w, 'frozen', False):
        _mei = getattr(_sys_w, '_MEIPASS', _os_w.path.dirname(_sys_w.executable))
        if _mei not in _sys_w.path:
            _sys_w.path.insert(0, _mei)
        _mei_sw = _os_w.path.join(_mei, 'software')
        if _mei_sw not in _sys_w.path:
            _sys_w.path.insert(0, _mei_sw)

    # Diagnostic log file — traces startup steps so we can see where the
    # subprocess crashes without a debugger.  Written to TEMP so it survives
    # even a hard process death.
    import tempfile as _tf
    _diag = _os_w.path.join(_tf.gettempdir(), "mcb32_worker_diag.txt")
    def _dbg(msg):
        try:
            with open(_diag, "a") as _f:
                _f.write(msg + "\n")
                _f.flush()
        except Exception:
            pass
    _dbg(f"worker_main started pid={_os_w.getpid()} elf={elf_path}")
    _dbg(f"sys.path={_sys_w.path[:4]}")

    try:
        _dbg("importing unicorn...")
        from unicorn import (
            Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_PROT_ALL,
            UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE,
            UC_HOOK_MEM_READ_UNMAPPED, UC_HOOK_MEM_WRITE_UNMAPPED,
        )
        _dbg("unicorn ok")
        from unicorn.arm_const import (
            UC_ARM_REG_SP, UC_ARM_REG_PC, UC_ARM_REG_LR,
            UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
            UC_ARM_REG_R12, UC_ARM_REG_XPSR
        )
        _dbg("importing elftools...")
        from elftools.elf.elffile import ELFFile
        _dbg("importing peripherals...")
        from peripherals import PeripheralRegistry
        from peripherals.memory_map import (
            FLASH_BASE, FLASH_SIZE, RAM_BASE, RAM_SIZE,
            PERIPH_BASE, PERIPH_BB_BASE, SPI3_BASE
        )
        _dbg("all imports ok")
    except ImportError as e:
        _dbg(f"ImportError: {e}")
        evt_queue.put((EVT_ERROR, f"Missing dependency: {e}"))
        return

    # Attach shared memory for framebuffer
    shm = shared_memory.SharedMemory(name=shm_name)
    fb_buf = shm.buf

    # State header in shared memory (first 32 bytes):
    # [0:4]   = frame_counter (uint32)
    # [4:8]   = width (uint32)
    # [8:12]  = height (uint32)
    # [12:16] = total_cycles_low (uint32)
    # [16:20] = total_cycles_high (uint32)
    # [20:24] = fps * 100 (uint32)
    # [24:28] = led_state (uint32, bits 0-7)
    # [28:32] = reserved
    # [32:...]  = framebuffer RGB888 data
    HEADER_SIZE = 32
    FB_OFFSET = HEADER_SIZE

    accel = _load_accel()
    use_c_accel = accel is not None
    
    # DEBUG: Write to file for packaged version diagnostics
    _dbg_file = None
    try:
        import tempfile
        _dbg_file = open(os.path.join(tempfile.gettempdir(), 'mcb32_worker_debug.log'), 'w')
        _dbg_file.write(f"=== Worker Starting ===\n")
        _dbg_file.write(f"use_c_accel: {use_c_accel}\n")
        _dbg_file.write(f"frozen: {getattr(sys, 'frozen', False)}\n")
        if use_c_accel:
            has_cmd = hasattr(accel, 'accel_lcd_command')
            has_data = hasattr(accel, 'accel_lcd_data')
            _dbg_file.write(f"has_lcd_command: {has_cmd}\n")
            _dbg_file.write(f"has_lcd_data: {has_data}\n")
        _dbg_file.flush()
    except:
        pass
    
    if use_c_accel:
        evt_queue.put((EVT_LOG, ("Using C acceleration for pixel processing", "info", "System")))
        accel.accel_reset()

    def log(msg, level="", cat="System"):
        try:
            evt_queue.put_nowait((EVT_LOG, (msg, level, cat)))
        except:
            pass

    log(f"Worker process started (PID {os.getpid()})", "info", "System")
    _dbg(f"Worker log: started PID={os.getpid()}")

    # Set up emulator
    _dbg("Creating Uc()...")
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    _dbg("Uc() ok, mapping memory...")
    uc.mem_map(FLASH_BASE, FLASH_SIZE, UC_PROT_ALL)
    uc.mem_map(RAM_BASE, RAM_SIZE, UC_PROT_ALL)
    uc.mem_map(PERIPH_BASE, 0x00100000, UC_PROT_ALL)
    uc.mem_map(PERIPH_BB_BASE, 0x02000000, UC_PROT_ALL)
    uc.mem_map(0xE0000000, 0x00100000, UC_PROT_ALL)
    uc.mem_map(0xFFFF0000, 0x10000, UC_PROT_ALL)
    _dbg("memory mapped ok")

    periphs = PeripheralRegistry(logger=log)
    _dbg("PeripheralRegistry ok")

    # Pre-write hot read values
    uc.mem_write(SPI3_BASE + 0x08, struct.pack('<H', 0x0002))
    uc.mem_write(0x40021000, struct.pack('<I', 0x00000083))

    # If using C accel, redirect SPI writes to C
    _lcd_spi_bytes = 0
    _lcd_commands = 0
    _lcd_data = 0
    if use_c_accel:
        def _spi_to_c(data):
            nonlocal _lcd_spi_bytes, _lcd_commands, _lcd_data
            byte = data & 0xFF
            _lcd_spi_bytes += 1
            # Prefer DC-aware entry points when available so command/data bytes
            # are interpreted correctly (required for LCD init + pixel writes).
            if hasattr(accel, 'accel_lcd_command') and hasattr(accel, 'accel_lcd_data'):
                dc = periphs._lcd_bb_pending_dc
                if dc:
                    accel.accel_lcd_data(byte)
                    _lcd_data += 1
                else:
                    accel.accel_lcd_command(byte)
                    _lcd_commands += 1
                    if _lcd_commands <= 10 and _dbg_file:
                        _dbg_file.write(f"[LCD] Command byte 0x{byte:02X} (dc={dc})\n")
                        _dbg_file.flush()
                periphs._lcd_bb_pending_dc = 1
            else:
                accel.accel_spi_byte(byte)
                if _lcd_spi_bytes <= 10 and _dbg_file:
                    _dbg_file.write(f"[LCD] SPI byte 0x{byte:02X} (no DC routing)\n")
                    _dbg_file.flush()
        periphs.spi3.on_data_write = _spi_to_c

    # MMIO hooks
    def hw_hook(uc_inst, access, addr, size, value, user_data):
        periphs.write_mmio(addr, value, size)

    def hr_hook(uc_inst, access, addr, size, value, user_data):
        val = periphs.read_mmio(addr, size)
        try:
            if size == 1: uc_inst.mem_write(addr, struct.pack('<B', val & 0xFF))
            elif size == 2: uc_inst.mem_write(addr, struct.pack('<H', val & 0xFFFF))
            else: uc_inst.mem_write(addr, struct.pack('<I', val & 0xFFFFFFFF))
        except: pass

    def hu_hook(uc_inst, access, addr, size, value, user_data):
        try: uc_inst.mem_map(addr & ~0xFFF, 0x1000, UC_PROT_ALL)
        except: pass
        return True

    _dbg("registering hooks...")
    uc.hook_add(UC_HOOK_MEM_READ, hr_hook, begin=PERIPH_BASE, end=PERIPH_BASE + 0x100000)
    uc.hook_add(UC_HOOK_MEM_WRITE, hw_hook, begin=PERIPH_BASE, end=PERIPH_BASE + 0x100000)
    uc.hook_add(UC_HOOK_MEM_READ, hr_hook, begin=PERIPH_BB_BASE, end=PERIPH_BB_BASE + 0x2000000)
    uc.hook_add(UC_HOOK_MEM_WRITE, hw_hook, begin=PERIPH_BB_BASE, end=PERIPH_BB_BASE + 0x2000000)
    uc.hook_add(UC_HOOK_MEM_READ, hr_hook, begin=0xE0000000, end=0xE0100000)
    uc.hook_add(UC_HOOK_MEM_WRITE, hw_hook, begin=0xE0000000, end=0xE0100000)
    uc.hook_add(UC_HOOK_MEM_READ_UNMAPPED | UC_HOOK_MEM_WRITE_UNMAPPED, hu_hook)
    _dbg("hooks ok")

    # Load ELF
    loaded = 0
    try:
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
                        except: pass
            if loaded == 0:
                for section in elf.iter_sections():
                    if section.header.sh_flags & 0x2:
                        addr = section.header.sh_addr
                        data = section.data()
                        if len(data) > 0 and addr >= FLASH_BASE:
                            try:
                                uc.mem_write(addr, data)
                                loaded += len(data)
                            except: pass
    except Exception as e:
        evt_queue.put((EVT_ERROR, f"ELF load error: {e}"))
        shm.close()
        return

    vt_data = uc.mem_read(FLASH_BASE, 256)
    vector_table = struct.unpack('<64I', bytes(vt_data))
    uc.reg_write(UC_ARM_REG_SP, vector_table[0])
    uc.reg_write(UC_ARM_REG_PC, vector_table[1] & ~1)
    uc.reg_write(UC_ARM_REG_XPSR, 0x01000000)

    for addr in range(0xFFFFFFF0, 0x100000000, 2):
        try: uc.mem_write(addr & 0xFFFFFFFF, b'\xfe\xe7')
        except: pass

    _dbg(f"ELF loaded {loaded} bytes, sending EVT_LOADED")
    log(f"Loaded {loaded} bytes. Ready.", "info", "System")
    evt_queue.put((EVT_LOADED, loaded))
    _dbg("EVT_LOADED sent, entering emulation loop")

    # LED tracking
    last_led_state = 0
    def on_leds(odr_value):
        nonlocal last_led_state
        new_state = (odr_value >> 8) & 0xFF
        if new_state != last_led_state:
            for i in range(8):
                old_bit = (last_led_state >> i) & 1
                new_bit = (new_state >> i) & 1
                if old_bit != new_bit:
                    try: evt_queue.put_nowait((EVT_LED, (i, new_bit)))
                    except: pass
            last_led_state = new_state
    periphs.gpioe.on_odr_write = on_leds

    def fix_exc_return():
        pc = uc.reg_read(UC_ARM_REG_PC)
        if pc >= 0xFFFFFFF0:
            try:
                sp = uc.reg_read(UC_ARM_REG_SP)
                f = struct.unpack('<8I', bytes(uc.mem_read(sp, 32)))
                uc.reg_write(UC_ARM_REG_R0, f[0])
                uc.reg_write(UC_ARM_REG_R1, f[1])
                uc.reg_write(UC_ARM_REG_R2, f[2])
                uc.reg_write(UC_ARM_REG_R3, f[3])
                uc.reg_write(UC_ARM_REG_R12, f[4])
                uc.reg_write(UC_ARM_REG_LR, f[5])
                uc.reg_write(UC_ARM_REG_PC, f[6] & ~1)
                uc.reg_write(UC_ARM_REG_XPSR, f[7] | 0x01000000)
                uc.reg_write(UC_ARM_REG_SP, sp + 32)
            except: pass

    # Input state
    touched = False
    touch_x = 0
    touch_y = 0
    touch_logged = False

    # The Unicorn JIT (QEMU TCG) requires a thread stack of at least 8 MB in
    # PyInstaller frozen executables.  The default multiprocessing worker thread
    # has only ~1 MB, causing a STATUS_STACK_BUFFER_OVERRUN crash at the first
    # emu_start() call.  Run the entire emulation loop on a new thread whose
    # stack has been enlarged before creation via threading.stack_size().
    import threading as _threading

    # Mutable state shared between the emulation thread and the main loop
    _state = {
        'running': True,
        'total_cycles': 0,
        'frame_counter': 0,
        'current_fps': 0.0,
        'last_led_state': last_led_state,
        'touched': False,
        'touch_x': 0,
        'touch_y': 0,
        'touch_logged': False,
        'last_frame_time': time.perf_counter(),
        'fps_counter': 0,
        'fps_timer': time.perf_counter(),
        'lcd_notice_sent': False,
    }

    # 1ms batch at 72 MHz — same granularity as SimulationEngine.SYSTICK_CYCLES
    BATCH_SIZE = 72_000

    log("Emulation started", "info", "System")

    def _emu_loop():
        """Emulation loop — runs on a large-stack thread."""
        # Allow Unicorn's QEMU TCG JIT on this thread.
        # (1) ACG opt-out: blocks VirtualProtect(PAGE_EXECUTE_*) in frozen exes.
        # (2) CET shadow stack opt-out: PyInstaller bootloader enables CET; Unicorn's
        #     TCG JIT uses irregular CALL/RET patterns that violate the shadow stack
        #     → STATUS_STACK_BUFFER_OVERRUN (0xC0000409).  Opt this thread out.
        if sys.platform == 'win32':
            try:
                import ctypes as _ct_emu
                _THREAD_DYNAMIC_CODE_ALLOW = _ct_emu.c_uint32(1)
                _ct_emu.windll.kernel32.SetThreadInformation(
                    _ct_emu.windll.kernel32.GetCurrentThread(),
                    2,  # ThreadDynamicCodePolicy (ACG opt-out)
                    _ct_emu.byref(_THREAD_DYNAMIC_CODE_ALLOW),
                    4,
                )
                _dbg("SetThreadInformation(ACG opt-out) called")
            except Exception as _eti:
                _dbg(f"SetThreadInformation(ACG) failed: {_eti}")
            try:
                import ctypes as _ct_cet
                _cet_policy = _ct_cet.c_uint32(0)  # 0 = opt out / disable shadow stack
                _ret_cet = _ct_cet.windll.kernel32.SetThreadInformation(
                    _ct_cet.windll.kernel32.GetCurrentThread(),
                    4,  # ThreadCetUserShadowStackPolicy (Windows 10 20H1+)
                    _ct_cet.byref(_cet_policy),
                    4,
                )
                _dbg(f"SetThreadInformation(CET shadow stack opt-out) ret={_ret_cet}")
            except Exception as _eti_cet:
                _dbg(f"SetThreadInformation(CET) failed: {_eti_cet}")

        s = _state
        while s['running']:
            # Process commands (non-blocking)
            while not cmd_queue.empty():
                try:
                    cmd = cmd_queue.get_nowait()
                except:
                    break
                if cmd[0] == CMD_STOP:
                    s['running'] = False
                    break
                elif cmd[0] == CMD_SET_INPUT:
                    inp = cmd[1]
                    periphs.gpioa.set_input_bit(0, inp.get('button0', 0))
                    periphs.gpioc.set_input_bit(13, inp.get('button1', 0))
                    periphs.gpiod.set_input_bit(11, inp.get('joy_right', 0))
                    periphs.gpiod.set_input_bit(12, inp.get('joy_up', 0))
                    periphs.gpiod.set_input_bit(13, inp.get('joy_left', 0))
                    periphs.gpiod.set_input_bit(14, inp.get('joy_down', 0))
                    periphs.gpiod.set_input_bit(15, inp.get('joy_select', 0))
                    for i in range(8):
                        periphs.gpioc.set_input_bit(i, inp.get(f'p0_{i}', 0))
                    periphs.adc1.set_pot_value(inp.get('pot_value', 0))
                elif cmd[0] == CMD_TOUCH:
                    s['touched'] = True
                    s['touch_x'] = cmd[1]
                    s['touch_y'] = cmd[2]
                elif cmd[0] == CMD_RELEASE:
                    s['touched'] = False

            if not s['running']:
                break

            # Sync touch — map display coords to ADS7846 raw values.
            if s['touched']:
                periphs.gpioe.set_input_bit(3, 0)
                raw_x = int((239 - s['touch_y']) * 4095 / 239) & 0xFFF
                raw_y = int(s['touch_x'] * 4095 / 319) & 0xFFF
                periphs._touch_raw_x = raw_x
                periphs._touch_raw_y = raw_y
                if not s['touch_logged']:
                    log(f"Touch DOWN ({s['touch_x']},{s['touch_y']}) -> raw({raw_x:#05x},{raw_y:#05x})", "debug", "Touch")
                    s['touch_logged'] = True
            else:
                if s['touch_logged']:
                    log("Touch UP", "debug", "Touch")
                    s['touch_logged'] = False
                periphs.gpioe.set_input_bit(3, 1)

            # Execute batch
            fix_exc_return()
            pc = uc.reg_read(UC_ARM_REG_PC)
            try:
                uc.emu_start(pc | 1, 0, count=BATCH_SIZE)
            except:
                pass
            fix_exc_return()
            s['total_cycles'] += BATCH_SIZE
            if not s['lcd_notice_sent'] and s['total_cycles'] >= 5_000_000:
                if _lcd_spi_bytes == 0:
                    log("No LCD SPI traffic detected from firmware; black TFT is expected.", "warn", "System")
                else:
                    if use_c_accel and hasattr(accel, 'accel_lcd_command'):
                        log(f"LCD traffic: {_lcd_commands} cmds, {_lcd_data} data bytes (DC-aware routing)", "info", "System")
                    else:
                        log(f"LCD SPI traffic detected ({_lcd_spi_bytes} bytes, no DC routing).", "info", "System")
                if _dbg_file:
                    _dbg_file.write(f"After 5M cycles: _lcd_spi_bytes={_lcd_spi_bytes}, _lcd_commands={_lcd_commands}, _lcd_data={_lcd_data}\n")
                    _dbg_file.flush()
                s['lcd_notice_sent'] = True

            # Frame update at ~30 FPS
            now = time.perf_counter()
            if now - s['last_frame_time'] > 0.033:
                tc = s['total_cycles']
                fc = s['frame_counter']
                if use_c_accel:
                    w = accel.accel_get_width()
                    h = accel.accel_get_height()
                    fb_size = w * h * 3
                    struct.pack_into('<I', fb_buf, 0, fc)
                    struct.pack_into('<I', fb_buf, 4, w)
                    struct.pack_into('<I', fb_buf, 8, h)
                    struct.pack_into('<I', fb_buf, 12, tc & 0xFFFFFFFF)
                    struct.pack_into('<I', fb_buf, 16, (tc >> 32) & 0xFFFFFFFF)
                    struct.pack_into('<I', fb_buf, 20, int(s['current_fps'] * 100))
                    struct.pack_into('<I', fb_buf, 24, s['last_led_state'])
                    dst = (ctypes.c_uint8 * fb_size).from_buffer(shm.buf, FB_OFFSET)
                    accel.accel_copy_framebuffer(dst, fb_size)
                    del dst
                else:
                    w = periphs.ili9341.width
                    h = periphs.ili9341.height
                    fb_data = bytes(periphs.ili9341.framebuffer)
                    struct.pack_into('<I', fb_buf, 0, fc)
                    struct.pack_into('<I', fb_buf, 4, w)
                    struct.pack_into('<I', fb_buf, 8, h)
                    struct.pack_into('<I', fb_buf, 12, tc & 0xFFFFFFFF)
                    struct.pack_into('<I', fb_buf, 16, (tc >> 32) & 0xFFFFFFFF)
                    struct.pack_into('<I', fb_buf, 20, int(s['current_fps'] * 100))
                    struct.pack_into('<I', fb_buf, 24, s['last_led_state'])
                    fb_buf[FB_OFFSET:FB_OFFSET + len(fb_data)] = fb_data

                s['frame_counter'] += 1
                try:
                    evt_queue.put_nowait((EVT_FRAME_READY, s['frame_counter']))
                except:
                    pass
                s['last_frame_time'] = now

                s['fps_counter'] += 1
                elapsed = now - s['fps_timer']
                if elapsed >= 1.0:
                    s['current_fps'] = s['fps_counter'] / elapsed
                    s['fps_counter'] = 0
                    s['fps_timer'] = now

            time.sleep(0.0005)

        tc = s['total_cycles']
        log(f"Worker stopped ({tc / 1e6:.0f}M cycles, {s['current_fps']:.1f} FPS)", "info", "System")
        try:
            del dst
        except Exception:
            pass
        shm.close()

    _dbg("spawning emulation thread with 8MB stack")
    _old_stack = _threading.stack_size(8 * 1024 * 1024)
    _emu_thread = _threading.Thread(target=_emu_loop, daemon=True)
    _emu_thread.start()
    _threading.stack_size(_old_stack)
    _dbg("emulation thread started, joining")
    _emu_thread.join()


class SimWorkerProcess:
    """Manages the simulation worker process from the GUI side."""

    HEADER_SIZE = 32
    FB_OFFSET = 32
    SHM_SIZE = 32 + 320 * 240 * 3 + 4096  # header + framebuffer + padding

    def __init__(self):
        self._process = None
        self._cmd_queue = None
        self._evt_queue = None
        self._shm = None
        self._frame_buf = None

    def start(self, elf_path):
        """Start the worker process with given ELF firmware."""
        self._cmd_queue = mp.Queue(maxsize=256)
        self._evt_queue = mp.Queue(maxsize=1024)
        self._shm = shared_memory.SharedMemory(create=True, size=self.SHM_SIZE)
        # Zero out shared memory
        self._shm.buf[:self.SHM_SIZE] = b'\x00' * self.SHM_SIZE

        self._process = mp.Process(
            target=_worker_main,
            args=(self._cmd_queue, self._evt_queue, self._shm.name, self.SHM_SIZE, elf_path),
            daemon=True
        )
        self._process.start()

    def stop(self):
        """Stop the worker process."""
        if self._cmd_queue:
            try: self._cmd_queue.put_nowait((CMD_STOP,))
            except: pass
        if self._process:
            self._process.join(timeout=3)
            if self._process.is_alive():
                self._process.terminate()
            self._process = None
        if self._shm:
            try:
                self._shm.close()
                self._shm.unlink()
            except: pass
            self._shm = None
        self._cmd_queue = None
        self._evt_queue = None

    def is_alive(self):
        return self._process is not None and self._process.is_alive()

    def send_input(self, input_state):
        """Send input state dict to worker."""
        if self._cmd_queue:
            try: self._cmd_queue.put_nowait((CMD_SET_INPUT, input_state))
            except: pass

    def send_touch(self, x, y):
        if self._cmd_queue:
            try: self._cmd_queue.put_nowait((CMD_TOUCH, x, y))
            except: pass

    def send_release(self):
        if self._cmd_queue:
            try: self._cmd_queue.put_nowait((CMD_RELEASE,))
            except: pass

    def get_events(self, max_events=50):
        """Drain events from the worker (non-blocking)."""
        events = []
        if not self._evt_queue:
            return events
        for _ in range(max_events):
            try:
                events.append(self._evt_queue.get_nowait())
            except:
                break
        return events

    def read_framebuffer(self):
        """Read framebuffer from shared memory. Returns (width, height, bytes, stats)."""
        if not self._shm:
            return None
        buf = self._shm.buf
        frame_counter = struct.unpack_from('<I', buf, 0)[0]
        w = struct.unpack_from('<I', buf, 4)[0]
        h = struct.unpack_from('<I', buf, 8)[0]
        cycles_low = struct.unpack_from('<I', buf, 12)[0]
        cycles_high = struct.unpack_from('<I', buf, 16)[0]
        fps_x100 = struct.unpack_from('<I', buf, 20)[0]
        led_state = struct.unpack_from('<I', buf, 24)[0]

        if w == 0 or h == 0 or w > 320 or h > 320:
            return None

        fb_size = w * h * 3
        fb_data = bytes(buf[self.FB_OFFSET:self.FB_OFFSET + fb_size])

        return {
            'width': w,
            'height': h,
            'data': fb_data,
            'frame': frame_counter,
            'cycles': cycles_low | (cycles_high << 32),
            'fps': fps_x100 / 100.0,
            'led_state': led_state,
        }
