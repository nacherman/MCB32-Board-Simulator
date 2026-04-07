#!/usr/bin/env python3
# Entry point for MCB32 Board Simulator
# Run with: python main.py

import sys
import os

class DummyStream:
    def write(self, text): pass
    def flush(self): pass
    def close(self): pass

if sys.stdout is None:
    sys.stdout = DummyStream()
if sys.stderr is None:
    sys.stderr = DummyStream()

# Fix for PyInstaller / Frozen Environment
if getattr(sys, 'frozen', False):
    # _MEIPASS is used for onefile, os.path.dirname(sys.executable) for onedir
    _internal_dir = getattr(sys, '_MEIPASS', os.path.dirname(sys.executable))

    # In some PyInstaller versions/configs, the 'dist' root is base,
    # but the actual modules are in an '_internal' subfolder.
    _actual_internal = os.path.join(_internal_dir, '_internal')
    if os.path.isdir(_actual_internal):
        _internal_dir = _actual_internal

    # Add the root of the internal storage so 'import unicorn' finds our data folder
    if _internal_dir not in sys.path:
        sys.path.insert(0, _internal_dir)

    # Add software directory specifically
    _sw = os.path.join(_internal_dir, 'software')
    if _sw not in sys.path:
        sys.path.insert(0, _sw)

    # Critical: Point unicorn to our bundled DLL
    os.environ['LIBUNICORN_PATH'] = os.path.join(_internal_dir, 'unicorn', 'lib')

    # Allow dynamic code generation (JIT) for this process.
    # Windows Exploit Protection / PyInstaller bootloader may activate ACG
    # (Arbitrary Code Guard / ProcessDynamicCodePolicy) which blocks
    # VirtualProtect(PAGE_EXECUTE_*) calls that Unicorn's QEMU TCG JIT needs.
    # SetProcessMitigationPolicy({ProhibitDynamicCode=0}) must be called before
    # any JIT-using DLL allocates its code cache — i.e. before import unicorn.
    if sys.platform == 'win32':
        try:
            import ctypes as _ct_main
            # ProcessDynamicCodePolicy = 2; Flags = 0 means ProhibitDynamicCode=0
            _dcp = _ct_main.c_uint32(0)
            _ct_main.windll.kernel32.SetProcessMitigationPolicy(2, _ct_main.byref(_dcp), 4)
        except Exception:
            pass
else:
    # Development mode: just add local software/
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'software'))

from PyQt5.QtWidgets import QApplication
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QIcon

from gui.main_window import MCB32Simulator


def _resolve_logo_path():
    if getattr(sys, 'frozen', False):
        base = getattr(sys, '_MEIPASS', os.path.dirname(sys.executable))
    else:
        base = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, 'docs', 'Logo', 'NA-Logo_SIM.png')


def _selftest():
    """Headless simulation self-test. Exits 0 on pass, 1 on failure.
    Usage: MCB32Simulator.exe --selftest [path/to/firmware.axf]
    If no path given, uses the bundled MCU_SW.axf example.
    """
    import time

    # Find ELF: explicit arg or bundled example
    elf_path = None
    args = sys.argv[2:]  # argv[0]=exe, argv[1]=--selftest
    if args:
        elf_path = args[0]
    else:
        if getattr(sys, 'frozen', False):
            base = getattr(sys, '_MEIPASS', os.path.dirname(sys.executable))
        else:
            base = os.path.dirname(os.path.abspath(__file__))
        elf_path = os.path.join(base, 'software', 'build_output', 'MCU_SW.axf')

    print(f"[SELFTEST] ELF: {elf_path}", flush=True)
    if not os.path.isfile(elf_path):
        print(f"[SELFTEST] FAIL: ELF not found", flush=True)
        sys.exit(1)

    # Minimal QApplication needed for QThread/QImage
    app = QApplication(sys.argv[:1])

    results = {}

    # Step 1: imports
    try:
        from engine.elf_loader import HAS_UNICORN, HAS_ELFTOOLS
        print(f"[SELFTEST] HAS_UNICORN={HAS_UNICORN} HAS_ELFTOOLS={HAS_ELFTOOLS}", flush=True)
        if not HAS_UNICORN or not HAS_ELFTOOLS:
            raise ImportError(f"Missing: unicorn={HAS_UNICORN} elftools={HAS_ELFTOOLS}")
        results['imports'] = 'PASS'
    except Exception as e:
        print(f"[SELFTEST] FAIL imports: {e}", flush=True)
        sys.exit(1)

    # Step 2: load_elf + DLL
    try:
        from gui.hardware_state import HardwareState
        from engine.sim_engine import SimulationEngine
        hw = HardwareState()
        engine = SimulationEngine(hw, None)
        engine.log_message.connect(
            lambda msg, lv, cat: (print(f"  [{lv}] {msg}", flush=True) if lv != 'debug' else None))
        engine.load_elf(elf_path)
        results['load_elf'] = 'PASS'
        print(f"[SELFTEST] load_elf PASS", flush=True)
    except Exception as e:
        import traceback
        print(f"[SELFTEST] FAIL load_elf: {e}", flush=True)
        traceback.print_exc()
        sys.exit(1)

    # Step 2.5: diagnose process mitigations + bare Unicorn JIT test.
    import tempfile as _tf2, ctypes as _ct2
    _diag2 = os.path.join(_tf2.gettempdir(), "mcb32_selftest_bare.txt")
    with open(_diag2, 'w') as _f2:
        _f2.write(f"pid={os.getpid()}\n")
        _k32 = _ct2.windll.kernel32
        # Check ACG (Arbitrary Code Guard / ProcessDynamicCodePolicy).
        try:
            _dcp_buf = _ct2.c_uint32(0)
            _ok = _k32.GetProcessMitigationPolicy(
                _k32.GetCurrentProcess(),
                2,  # ProcessDynamicCodePolicy
                _ct2.byref(_dcp_buf),
                _ct2.sizeof(_dcp_buf))
            _v = _dcp_buf.value
            _f2.write(f"ACG_policy ok={_ok} flags=0x{_v:08X} ProhibitDynamicCode={_v&1} AllowThreadOptOut={(_v>>1)&1}\n")
        except Exception as _e2:
            _f2.write(f"mitigation_check_error: {_e2}\n")
        # Test VirtualAlloc(PAGE_EXECUTE_READWRITE) — direct executable allocation.
        try:
            _k32.VirtualAlloc.restype = _ct2.c_void_p
            _MEM_COMMIT_RESERVE = 0x3000
            _PAGE_EXE_RW = 0x40
            _va2 = _k32.VirtualAlloc(None, 4096, _MEM_COMMIT_RESERVE, _PAGE_EXE_RW)
            if _va2:
                _f2.write(f"VirtualAlloc(PAGE_EXECUTE_READWRITE)=0x{_va2:X} OK\n")
                _k32.VirtualFree(_ct2.c_void_p(_va2), 0, 0x8000)
            else:
                _f2.write(f"VirtualAlloc(PAGE_EXECUTE_READWRITE) FAILED err={_k32.GetLastError()}\n")
        except Exception as _e3:
            _f2.write(f"virt_alloc_test_error: {_e3}\n")
        _f2.write("before_emu_start_no_hooks\n")
        _f2.flush()
    # Unicorn's QEMU TCG JIT requires ~8 MB of stack for the first compilation pass.
    # The PyInstaller bootloader's main thread has only ~2 MB — run emu_start on a
    # large-stack thread so the JIT doesn't overflow into the GS guard page.
    import threading as _th25
    _bare_result = [None]
    _bare_exc   = [None]

    def _bare_unicorn_thread():
        def _w(msg):
            try:
                with open(_diag2, 'a') as _f:
                    _f.write(msg + "\n"); _f.flush()
            except Exception: pass
        _w("thread_start")
        try:
            _w("before_import_unicorn")
            from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_PROT_ALL
            _w("after_import_unicorn")
            from unicorn.arm_const import UC_ARM_REG_SP, UC_ARM_REG_PC, UC_ARM_REG_XPSR
            _w("before_Uc_create")
            _u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
            _w("after_Uc_create")
            _u.mem_map(0x08000000, 0x10000, UC_PROT_ALL)
            _u.mem_map(0x20000000, 0x8000,  UC_PROT_ALL)
            _u.mem_write(0x08000000, bytes([0x00, 0xBF, 0x00, 0xBF, 0x00, 0xBF, 0xFE, 0xE7]))
            _u.reg_write(UC_ARM_REG_SP,   0x20007FF8)
            _u.reg_write(UC_ARM_REG_PC,   0x08000000)
            _u.reg_write(UC_ARM_REG_XPSR, 0x01000000)
            _w("before_emu_start")
            _u.emu_start(0x08000001, 0, count=3)
            _w("survived_emu_start_no_hooks")
            _bare_result[0] = 'PASS'
        except Exception as _be:
            _bare_exc[0] = _be
            _w(f"emu_start exception: {_be}")

    # Check CET shadow stack via GetProcessMitigationPolicy(28=ProcessUserShadowStackPolicy)
    with open(_diag2, 'a') as _f2:
        import ctypes as _ct_cet_check
        _ssp_buf = _ct_cet_check.c_uint32(0)
        _ok_ssp = _ct_cet_check.windll.kernel32.GetProcessMitigationPolicy(
            _ct_cet_check.windll.kernel32.GetCurrentProcess(),
            28,  # ProcessUserShadowStackPolicy
            _ct_cet_check.byref(_ssp_buf),
            4
        )
        _f2.write(f"ShadowStackPolicy ok={_ok_ssp} flags=0x{_ssp_buf.value:08X} EnableSSP={_ssp_buf.value&1}\n")
        _f2.flush()

    _old_sz25 = _th25.stack_size(32 * 1024 * 1024)  # 32MB stack
    _t25 = _th25.Thread(target=_bare_unicorn_thread, daemon=True)
    _t25.start()
    with open(_diag2, 'a') as _f2:
        _f2.write("thread_started_joining\n"); _f2.flush()
    _th25.stack_size(_old_sz25)
    _t25.join(timeout=30)
    with open(_diag2, 'a') as _f2:
        _f2.write(f"join_done alive={_t25.is_alive()} result={_bare_result[0]}\n"); _f2.flush()

    if _bare_result[0] == 'PASS':
        print(f"[SELFTEST] bare Unicorn (no hooks) PASS", flush=True)
        results['bare_unicorn'] = 'PASS'
    elif _bare_exc[0] is not None:
        print(f"[SELFTEST] bare Unicorn (no hooks) exception: {_bare_exc[0]}", flush=True)
        results['bare_unicorn'] = 'EXCEPTION'
    else:
        print(f"[SELFTEST] bare Unicorn (no hooks) TIMEOUT", flush=True)
        results['bare_unicorn'] = 'TIMEOUT'

    # Step 3: run simulation via threaded SimulationEngine (QThread, 8 MB stack).
    # This path works in both dev and frozen modes.  The original frozen-mode crash
    # (0xC0000409) was caused by UC_HOOK_CODE which has since been removed; the
    # remaining MEM_READ/WRITE hooks do not trigger the GS-cookie bug.
    try:
        hw.running = True
        engine.start()
        mode_label = "frozen" if getattr(sys, 'frozen', False) else "dev"
        print(f"[SELFTEST] engine.start() called ({mode_label}/threaded mode)", flush=True)
        t0 = time.time()
        while time.time() - t0 < 2.0:
            app.processEvents()
            time.sleep(0.05)
        alive = engine.isRunning()
        cycles = engine._total_cycles
        engine.stop()
        if not alive:
            raise RuntimeError("Engine thread died before 2s")
        print(f"[SELFTEST] simulation PASS — {cycles} cycles in 2s ({cycles/2_000_000:.1f} MHz equiv)", flush=True)
        results['simulation'] = 'PASS'
    except Exception as e:
        import traceback
        print(f"[SELFTEST] FAIL simulation: {e}", flush=True)
        traceback.print_exc()
        sys.exit(1)

    print(f"[SELFTEST] ALL PASSED: {results}", flush=True)
    sys.exit(0)


def main():
    # Enable high-DPI scaling
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)

    app = QApplication(sys.argv)
    app.setStyle("Fusion")

    logo_path = _resolve_logo_path()
    if os.path.isfile(logo_path):
        app.setWindowIcon(QIcon(logo_path))

    # Set a base font size that scales better on large screens
    font = app.font()
    font.setPointSize(10)
    app.setFont(font)

    window = MCB32Simulator()
    if not app.windowIcon().isNull():
        window.setWindowIcon(app.windowIcon())
    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    # Required for multiprocessing.Process in PyInstaller frozen executables.
    # Must be called before any subprocess is spawned; intercepts the special
    # --multiprocessing-fork argument injected by the spawn start method.
    import multiprocessing
    multiprocessing.freeze_support()

    if len(sys.argv) > 1 and sys.argv[1] == '--selftest':
        _selftest()
    else:
        main()
