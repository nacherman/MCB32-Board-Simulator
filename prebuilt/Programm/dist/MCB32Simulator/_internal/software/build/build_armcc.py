# build/build_armcc.py
# ARMCC build logic — wraps all _build_armcc() steps in ArmccBuilder.build(bs).
# Receives a BuildSystem instance (bs) so it can call bs._emit(), bs.toolchain, bs.project, etc.

import os
import re
import subprocess
import sys

# Handle PyInstaller frozen mode
if getattr(sys, 'frozen', False):
    # In frozen mode, use _MEIPASS for reading, but write to temp or exe directory
    BASE_DIR = getattr(sys, '_MEIPASS', os.path.dirname(sys.executable))
    # Use a writable location for build output
    BUILD_DIR = os.path.join(BASE_DIR, "software", "build_output")
else:
    BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    BUILD_DIR = os.path.join(BASE_DIR, "build_output")

from .project_scanner import collect_sources, collect_includes


class ArmccBuilder:
    """Handles the full ARMCC (Keil ARM Compiler 5) build pipeline.

    Call build(bs) where bs is a BuildSystem instance.
    """

    def build(self, bs):
        proj_dir = bs.project['project_dir']
        os.makedirs(BUILD_DIR, exist_ok=True)

        # Collect source files
        c_sources, asm_sources, lib_files = collect_sources(bs, proj_dir, native_libs=True)

        # Build include paths
        include_paths = collect_includes(bs, proj_dir)

        # Defines — only add STM32F10X_CL if no STM32F10X variant is set.
        # Do NOT inject USE_STDPERIPH_DRIVER: projects that need it declare it
        # in their .uvprojx; adding it unconditionally forces stm32f10x.h to
        # require stm32f10x_conf.h which may not exist in the project tree.
        defines = list(bs.project.get('defines', []))
        if not any('STM32F10X' in d for d in defines):
            defines.append('STM32F10X_CL')

        # Compile C files
        obj_files = []
        all_ok = True

        bs._emit("--- Compiling (ARMCC) ---", "info")
        armcc = bs.toolchain.armcc()

        for src in c_sources:
            if not os.path.exists(src):
                continue
            obj_name = os.path.splitext(os.path.basename(src))[0] + '.o'
            obj_path = os.path.join(BUILD_DIR, obj_name)

            cmd = [armcc, '--cpu', 'Cortex-M3', '-O1', '--c99']
            for d in defines:
                cmd.extend(['-D', d])
            for ip in include_paths:
                cmd.append(f'-I{ip}')
            cmd.extend(['-c', src, '-o', obj_path])

            bs._emit(f"CC {os.path.basename(src)}", "info")
            if not bs._run_cmd(cmd):
                all_ok = False
            else:
                obj_files.append(obj_path)

        # Assemble
        armasm = bs.toolchain.armasm()
        for src in asm_sources:
            if not os.path.exists(src):
                continue
            obj_name = os.path.splitext(os.path.basename(src))[0] + '.o'
            obj_path = os.path.join(BUILD_DIR, obj_name)

            cmd = [armasm, '--cpu', 'Cortex-M3', src, '-o', obj_path]
            bs._emit(f"AS {os.path.basename(src)}", "info")
            if not bs._run_cmd(cmd):
                all_ok = False
            else:
                obj_files.append(obj_path)

        if not all_ok or not obj_files:
            bs._emit("Compilation failed.", "error")
            bs.build_finished.emit(False, "")
            return

        # Link with armlink (supports Keil .lib files natively!)
        proj_name = bs.project.get('name', 'firmware')
        axf_path = os.path.join(BUILD_DIR, f"{proj_name}.axf")
        map_path = os.path.join(BUILD_DIR, f"{proj_name}.map")
        hex_path = os.path.join(BUILD_DIR, f"{proj_name}.hex")

        # Parse memory layout from CPU info
        cpu_info = bs.project.get('cpu_info', '')
        ro_base = '0x08000000'
        rw_base = '0x20000000'
        if 'IROM' in cpu_info:
            m = re.search(r'IROM\((0x[0-9A-Fa-f]+)', cpu_info)
            if m:
                ro_base = m.group(1)
            m = re.search(r'IRAM\((0x[0-9A-Fa-f]+)', cpu_info)
            if m:
                rw_base = m.group(1)

        armlink = bs.toolchain.armlink()
        cmd = [armlink, '--cpu', 'Cortex-M3',
               '--ro-base', ro_base, '--rw-base', rw_base,
               '--entry', 'Reset_Handler', '--first', '__Vectors',
               '--map', '--list', map_path]
        cmd.extend(obj_files)
        cmd.extend(lib_files)  # Add .lib files directly!
        cmd.extend(['-o', axf_path])

        bs._emit("--- Linking (ARMLINK) ---", "info")
        if not bs._run_cmd(cmd):
            bs._emit("Linking FAILED", "error")
            bs.build_finished.emit(False, "")
            return

        # Generate HEX
        fromelf = bs.toolchain.fromelf()
        if fromelf:
            bs._run_cmd([fromelf, '--i32', axf_path, '--output', hex_path])
            bs._emit(f"HEX: {hex_path}", "info")

        # Size info
        if fromelf:
            result = subprocess.run(
                [fromelf, '--text', '-z', axf_path],
                capture_output=True, text=True, timeout=10)
            if result.stdout:
                for line in result.stdout.strip().split('\n')[-5:]:
                    bs._emit(f"  {line}", "")

        bs._emit("=" * 50, "")
        bs._emit("BUILD SUCCESSFUL (ARMCC - 100% Keil compatible)", "info")
        # .axf is ELF format, simulation engine reads it directly
        bs.build_finished.emit(True, axf_path)
