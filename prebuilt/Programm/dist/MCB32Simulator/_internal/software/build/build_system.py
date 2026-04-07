"""
Build System for MCB32 Board Simulator
========================================
Uses Keil ARMCC 5 compiler (armcc/armasm/armlink) for 100% compatibility
with Keil uVision projects and .lib libraries (TouchP0P1.lib etc).

ARMCC is used from the local Keil MDK installation because it requires
Keil's FlexNet license infrastructure (TOOLS.INI + registry) to run.
The compiler cannot be relocated - it must run from its install directory.

Falls back to the bundled GCC ARM toolchain if Keil is not installed.
"""

# build/build_system.py
# Slim BuildSystem QThread subclass — delegates actual build work to ArmccBuilder / GccBuilder.
# Path/source helpers live in project_scanner; toolchain detection lives in toolchain.

import os
import subprocess
import traceback

from PyQt5.QtCore import QThread, pyqtSignal

from .toolchain import ToolchainManager
from .build_armcc import ArmccBuilder


class BuildSystem(QThread):
    """Compiles a Keil project. Uses ARMCC if available, GCC as fallback."""

    build_output = pyqtSignal(str, str)  # (message, level)
    build_finished = pyqtSignal(bool, str)  # (success, elf_path)

    def __init__(self, parsed_project, parent=None):
        super().__init__(parent)
        self.project = parsed_project
        self.toolchain = ToolchainManager()

    def _emit(self, msg, level=""):
        self.build_output.emit(msg, level)

    def _run_cmd(self, cmd):
        """Run a subprocess command, emit output, return True on success."""
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
            out = (result.stdout + result.stderr).strip()
            if out:
                for line in out.split('\n'):
                    ll = line.lower()
                    if 'error' in ll and 'warning' not in ll:
                        self._emit(line, "error")
                    elif 'warning' in ll:
                        self._emit(line, "warn")
                    else:
                        self._emit(line, "")
            if result.returncode != 0:
                self._emit(f"Exit code: {result.returncode}", "error")
                return False
            return True
        except subprocess.TimeoutExpired:
            self._emit("Command timed out!", "error")
            return False
        except Exception as e:
            self._emit(f"Error: {e}", "error")
            return False

    def _resolve_path(self, path, base_dir):
        if not path:
            return ""
        path = path.replace('\\', '/')
        if path.startswith('./'):
            path = path[2:]
        if os.path.isabs(path):
            return os.path.normpath(path)
        return os.path.normpath(os.path.join(base_dir, path))

    def _search_file(self, filename, search_dir):
        from .project_scanner import _search_file as _sf
        return _sf(filename, search_dir)

    def run(self):
        try:
            if not self.toolchain.is_installed():
                self._emit("ERROR: Keil ARMCC 5 not found!", "error")
                self._emit("This simulator requires a local Keil MDK v5 installation (armcc.exe).", "error")
                self._emit("Please install Keil or update KEIL_SEARCH_PATHS in build/toolchain.py.", "error")
                self.build_finished.emit(False, "")
                return

            self._emit(f"Compiler: {self.toolchain.get_version()}", "info")
            self._emit(f"Mode: {self.toolchain.mode().upper()}", "info")

            if self.toolchain.mode() == 'armcc':
                ArmccBuilder().build(self)
            else:
                self._emit("ERROR: Mode not supported. Only ARMCC is supported.", "error")
                self.build_finished.emit(False, "")
        except Exception as e:
            self._emit(f"Build exception: {e}", "error")
            self._emit(traceback.format_exc(), "error")
            self.build_finished.emit(False, "")
