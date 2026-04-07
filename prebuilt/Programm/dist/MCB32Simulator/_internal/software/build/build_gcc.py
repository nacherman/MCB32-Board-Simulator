# build/build_gcc.py
# GCC ARM fallback build logic — wraps all _build_gcc() steps in GccBuilder.build(bs).
# Receives a BuildSystem instance (bs) so it can call bs._emit(), bs.toolchain, bs.project, etc.

import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REIMPL_DIR = os.path.join(BASE_DIR, "touchp0p1_reimpl")
BOARD_SUPPORT_DIR = os.path.join(BASE_DIR, "board_support")
BUILD_DIR = os.path.join(BASE_DIR, "build_output")

from .project_scanner import collect_sources, collect_includes, detect_touchp0p1


class GccBuilder:
    """Handles the GCC ARM fallback build pipeline (with TouchP0P1 reimplementation support).

    Call build(bs) where bs is a BuildSystem instance.
    """

    def build(self, bs):
        proj_dir = bs.project['project_dir']
        os.makedirs(BUILD_DIR, exist_ok=True)

        c_sources, asm_sources, lib_files = collect_sources(bs, proj_dir, native_libs=False)

        # Auto-detect TouchP0P1 usage
        has_touchp0p1 = detect_touchp0p1(bs, c_sources, proj_dir)

        # Replace Keil startup with GCC version
        asm_sources = [s for s in asm_sources if 'startup' not in os.path.basename(s).lower()]
        gcc_startup = os.path.join(REIMPL_DIR, "startup_stm32f10x_cl_gcc.s")
        if os.path.exists(gcc_startup):
            asm_sources.append(gcc_startup)
            bs._emit("[BOARD] Using GCC startup assembly", "info")

        # Add system_stm32f10x.c if missing
        if not any('system_stm32f10x' in os.path.basename(s) for s in c_sources):
            bs_sys = os.path.join(BOARD_SUPPORT_DIR, "device", "system_stm32f10x.c")
            if os.path.exists(bs_sys):
                c_sources.append(bs_sys)

        # Add TouchP0P1 reimplementation
        if has_touchp0p1:
            bs._emit("--- Adding TouchP0P1 GCC reimplementation ---", "info")
            for name in ["touchp0p1_shim.c", "touchp0p1_graphics.c",
                         "touchp0p1_touch.c", "touchp0p1_peripherie.c",
                         "touchp0p1_print.c"]:
                src = os.path.join(REIMPL_DIR, name)
                if os.path.exists(src):
                    c_sources.append(src)
                    bs._emit(f"  [REIMPL] {name}", "")

        include_paths = collect_includes(bs, proj_dir)
        defines = list(bs.project.get('defines', []))
        if not any('STM32F10X' in d for d in defines):
            defines.append('STM32F10X_CL')
        if not any('USE_STDPERIPH' in d for d in defines):
            defines.append('USE_STDPERIPH_DRIVER')

        gcc = bs.toolchain.gcc_path()
        compile_flags = ['-mcpu=cortex-m3', '-mthumb', '-O1', '-std=c99', '-fno-lto',
                         '-ffunction-sections', '-fdata-sections',
                         '-Wno-unused-variable', '-Wno-unused-function']
        for d in defines:
            compile_flags.append(f'-D{d}')
        for ip in include_paths:
            compile_flags.append(f'-I{ip}')

        obj_files = []
        all_ok = True

        bs._emit("--- Compiling (GCC) ---", "info")
        for src in c_sources:
            if not os.path.exists(src):
                continue
            obj_name = os.path.splitext(os.path.basename(src))[0] + '.o'
            obj_path = os.path.join(BUILD_DIR, obj_name)
            cmd = [gcc] + compile_flags + ['-c', src, '-o', obj_path]
            bs._emit(f"CC {os.path.basename(src)}", "info")
            if bs._run_cmd(cmd):
                obj_files.append(obj_path)
            else:
                all_ok = False

        for src in asm_sources:
            if not os.path.exists(src):
                continue
            obj_name = os.path.splitext(os.path.basename(src))[0] + '.o'
            obj_path = os.path.join(BUILD_DIR, obj_name)
            cmd = [gcc, '-mcpu=cortex-m3', '-mthumb', '-g', '-fno-lto',
                   '-c', src, '-o', obj_path]
            for d in defines:
                cmd.append(f'-D{d}')
            bs._emit(f"AS {os.path.basename(src)}", "info")
            if bs._run_cmd(cmd):
                obj_files.append(obj_path)
            else:
                all_ok = False

        if not all_ok or not obj_files:
            bs._emit("Compilation failed.", "error")
            bs.build_finished.emit(False, "")
            return

        proj_name = bs.project.get('name', 'firmware')
        elf_path = os.path.join(BUILD_DIR, f"{proj_name}.elf")
        map_path = os.path.join(BUILD_DIR, f"{proj_name}.map")
        linker_script = os.path.join(REIMPL_DIR, "linker_stm32f107vc.ld")

        link_flags = ['-mcpu=cortex-m3', '-mthumb', '-nostartfiles', '-fno-lto',
                      '-Wl,--gc-sections', f'-Wl,-Map={map_path}',
                      '-specs=nosys.specs', '-specs=nano.specs']
        if os.path.exists(linker_script):
            link_flags.append(f'-T{linker_script}')

        cmd = [gcc] + link_flags + obj_files + ['-o', elf_path]
        bs._emit("--- Linking (GCC) ---", "info")
        if not bs._run_cmd(cmd):
            bs._emit("Linking FAILED", "error")
            bs.build_finished.emit(False, "")
            return

        bs._emit("=" * 50, "")
        bs._emit("BUILD SUCCESSFUL (GCC fallback)", "info")
        bs.build_finished.emit(True, elf_path)
