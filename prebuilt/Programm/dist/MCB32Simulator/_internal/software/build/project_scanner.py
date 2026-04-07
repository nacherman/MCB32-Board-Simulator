# build/project_scanner.py
# Project scanning helpers — source collection, include path resolution, TouchP0P1 detection.
# All functions receive a BuildSystem instance (bs) as first argument for emit/project access.

import os
import subprocess
import sys

# Handle PyInstaller frozen mode
if getattr(sys, 'frozen', False):
    BASE_DIR = getattr(sys, '_MEIPASS', os.path.dirname(sys.executable))
    BASE_DIR = os.path.join(BASE_DIR, "software")
else:
    BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

BOARD_SUPPORT_DIR = os.path.join(BASE_DIR, "board_support")
REIMPL_DIR = os.path.join(BASE_DIR, "touchp0p1_reimpl")

from .toolchain import load_external_libs


def collect_sources(bs, proj_dir, native_libs=False):
    """Collect source files from the Keil project."""
    c_sources = []
    asm_sources = []
    lib_files = []
    seen = set()

    bs._emit("--- Collecting source files ---", "info")
    for fname, ftype, fpath, ftype_num in bs.project['source_files']:
        full_path = _resolve_path(fpath, proj_dir)
        if not os.path.exists(full_path):
            full_path = _search_file(fname, proj_dir)
        if not full_path or not os.path.exists(full_path):
            bs._emit(f"  MISSING: {fname}", "warn")
            continue
        if fname in seen:
            continue
        seen.add(fname)

        if ftype_num == '1':
            c_sources.append(full_path)
            bs._emit(f"  [C] {fname}", "")
        elif ftype_num == '2':
            asm_sources.append(full_path)
            bs._emit(f"  [ASM] {fname}", "")
        elif ftype_num == '4':
            if native_libs:
                # ARMCC can link .lib files directly
                lib_files.append(full_path)
                bs._emit(f"  [LIB] {fname}", "")
            else:
                bs._emit(f"  [LIB] {fname} (skipped, GCC incompatible)", "warn")

    # Scan RTE directory
    rte_dir = os.path.join(proj_dir, 'RTE')
    if os.path.isdir(rte_dir):
        bs._emit("Scanning RTE directory...", "info")
        for root, dirs, files in os.walk(rte_dir):
            for f in files:
                if f in seen:
                    continue
                full = os.path.join(root, f)
                if f.endswith('.c'):
                    c_sources.append(full)
                    seen.add(f)
                    bs._emit(f"  [RTE] {f}", "")
                elif f.endswith('.s') or f.endswith('.S'):
                    asm_sources.append(full)
                    seen.add(f)
                    bs._emit(f"  [RTE] {f}", "")
                elif f.endswith('.lib') and native_libs:
                    lib_files.append(full)
                    seen.add(f)
                    bs._emit(f"  [RTE-LIB] {f}", "")

    # Search project tree for .lib files (ARMCC mode)
    if native_libs:
        for root, dirs, files in os.walk(proj_dir):
            for f in files:
                if f.endswith('.lib') and f not in seen:
                    lib_files.append(os.path.join(root, f))
                    seen.add(f)
                    bs._emit(f"  [LIB] {f} (found in project tree)", "info")

    # Also check board_support/lib for .lib files (ARMCC mode)
    if native_libs:
        bs_lib = os.path.join(BOARD_SUPPORT_DIR, "lib")
        if os.path.isdir(bs_lib):
            for f in os.listdir(bs_lib):
                if f.endswith('.lib') and f not in seen:
                    lib_files.append(os.path.join(bs_lib, f))
                    seen.add(f)
                    bs._emit(f"  [BOARD-LIB] {f}", "info")

    # External libraries
    ext_libs = load_external_libs()
    for lib in ext_libs.get('libraries', []):
        lib_path = lib.get('path', '')
        if os.path.isdir(lib_path):
            bs._emit(f"  [EXT] {lib.get('name', '')}", "info")
            for f in os.listdir(lib_path):
                full = os.path.join(lib_path, f)
                if f.endswith('.c') and f not in seen:
                    c_sources.append(full)
                    seen.add(f)
                elif f.endswith('.lib') and native_libs and f not in seen:
                    lib_files.append(full)
                    seen.add(f)

    return c_sources, asm_sources, lib_files


def collect_includes(bs, proj_dir):
    """Build include path list."""
    include_paths = []

    # Prefer touchp0p1_reimpl/cmsis if present, otherwise fall back to Keil pack headers
    reimpl_cmsis = os.path.join(REIMPL_DIR, "cmsis")
    if os.path.isdir(reimpl_cmsis):
        include_paths.append(reimpl_cmsis)
    else:
        # Find STM32F1xx device headers from the Keil pack installation
        for keil_root in (r'C:\Keil_v5', r'C:\Keil'):
            dfp_base = os.path.join(keil_root, 'ARM', 'PACK', 'Keil', 'STM32F1xx_DFP')
            if os.path.isdir(dfp_base):
                versions = sorted(
                    (d for d in os.listdir(dfp_base) if os.path.isdir(os.path.join(dfp_base, d))),
                    reverse=True)
                for ver in versions:
                    inc = os.path.join(dfp_base, ver, 'Device', 'Include')
                    if os.path.isfile(os.path.join(inc, 'stm32f10x.h')):
                        include_paths.append(inc)
                        break
                # Also add CMSIS core headers (for core_cm3.h, cmsis_armcc.h, etc.)
                cmsis_base = os.path.join(keil_root, 'ARM', 'PACK', 'ARM', 'CMSIS')
                if os.path.isdir(cmsis_base):
                    versions = sorted(
                        (d for d in os.listdir(cmsis_base) if os.path.isdir(os.path.join(cmsis_base, d))),
                        reverse=True)
                    for ver in versions:
                        inc = os.path.join(cmsis_base, ver, 'CMSIS', 'Include')
                        if os.path.isfile(os.path.join(inc, 'core_cm3.h')):
                            include_paths.append(inc)
                            break
                break

    include_paths += [
        os.path.join(BOARD_SUPPORT_DIR, "device"),
        os.path.join(BOARD_SUPPORT_DIR, "lib"),
        proj_dir,
    ]
    for inc in bs.project.get('include_paths', []):
        resolved = _resolve_path(inc, proj_dir)
        if os.path.isdir(resolved):
            include_paths.append(resolved)
    rte_dir = os.path.join(proj_dir, 'RTE')
    if os.path.isdir(rte_dir):
        for root, dirs, files in os.walk(rte_dir):
            if any(f.endswith('.h') for f in files):
                include_paths.append(root)
    # External libs
    ext_libs = load_external_libs()
    for lib in ext_libs.get('libraries', []):
        p = lib.get('path', '')
        if os.path.isdir(p):
            include_paths.append(p)
    return list(dict.fromkeys(include_paths))


def detect_touchp0p1(bs, c_sources, proj_dir):
    """Check if project uses TouchP0P1 library."""
    for src in c_sources:
        try:
            with open(src, 'r', errors='ignore') as f:
                if 'TouchP0P1.h' in f.read(4096):
                    return True
        except Exception:
            pass
    for root, dirs, files in os.walk(proj_dir):
        if 'TouchP0P1.lib' in files:
            return True
    return False


def run_cmd(bs, cmd, cwd=None):
    """Run a subprocess command, emitting output via bs._emit(). Returns True on success."""
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=60, cwd=cwd)
        out = (result.stdout + result.stderr).strip()
        if out:
            for line in out.split('\n'):
                ll = line.lower()
                if 'error' in ll and 'warning' not in ll:
                    bs._emit(line, "error")
                elif 'warning' in ll:
                    bs._emit(line, "warn")
                else:
                    bs._emit(line, "")
        if result.returncode != 0:
            bs._emit(f"Exit code: {result.returncode}", "error")
            return False
        return True
    except subprocess.TimeoutExpired:
        bs._emit("Command timed out!", "error")
        return False
    except Exception as e:
        bs._emit(f"Error: {e}", "error")
        return False


# ---------------------------------------------------------------------------
# Private path-resolution helpers (used internally by collect_sources/includes)
# ---------------------------------------------------------------------------

def _resolve_path(path, base_dir):
    if not path:
        return ""
    path = path.replace('\\', '/')
    if path.startswith('./'):
        path = path[2:]
    if os.path.isabs(path):
        return os.path.normpath(path)
    return os.path.normpath(os.path.join(base_dir, path))


def _search_file(filename, search_dir):
    for root, dirs, files in os.walk(search_dir):
        if filename in files:
            return os.path.join(root, filename)
    for root, dirs, files in os.walk(BOARD_SUPPORT_DIR):
        if filename in files:
            return os.path.join(root, filename)
    return None
