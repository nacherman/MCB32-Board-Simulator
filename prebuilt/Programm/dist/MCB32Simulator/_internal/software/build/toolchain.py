# build/toolchain.py
# Compiler toolchain detection and management.
# Priority: ARMCC 5 (Keil MDK local install, requires FlexNet license).
# ARMCC cannot be relocated — it must run from its Keil install directory.

import os
import sys
import subprocess
import json

# Import centralized config manager
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
try:
    from config_manager import load_config, get_application_path, get_resource_path
except ImportError:
    # Fallback if config_manager not available
    def get_application_path():
        return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    def load_config():
        return {}
    def get_resource_path(path):
        return os.path.join(get_application_path(), path)

BASE_DIR = get_application_path()
EXTERNAL_LIBS_CONFIG = get_resource_path("software/external_libs.json")
if not os.path.exists(EXTERNAL_LIBS_CONFIG):
    EXTERNAL_LIBS_CONFIG = os.path.join(BASE_DIR, "external_libs.json")

# Common Keil installation paths to search
KEIL_SEARCH_PATHS = [
    r"C:\Keil_v5\ARM\ARMCC",
    r"C:\Keil\ARM\ARMCC",
    r"C:\Program Files\Keil_v5\ARM\ARMCC",
    r"C:\Program Files (x86)\Keil_v5\ARM\ARMCC",
    r"C:\Program Files\Keil\ARM\ARMCC",
    r"C:\Program Files (x86)\Keil\ARM\ARMCC",
]


def load_keil_path_from_config():
    """Load custom Keil path from simulator_config.json."""
    try:
        config = load_config()
        return config.get('keil_path', '').strip()
    except Exception as e:
        print(f"Warning: Could not load Keil path from config: {e}")
        return ''


class ToolchainManager:
    """Detects and manages the compiler toolchain.

    Requires Keil ARMCC 5 (from local Keil MDK installation).
    """

    def __init__(self):
        self._armcc_dir = None  # Path to ARMCC bin/ directory
        self._mode = None  # 'armcc'
        self._detect()

    def _detect(self):
        """Auto-detect available compiler."""
        # First, try custom path from config
        custom_path = load_keil_path_from_config()
        if custom_path:
            # Try to find ARMCC in the custom path
            search_paths = [
                os.path.join(custom_path, "ARM", "ARMCC"),
                os.path.join(custom_path, "ARMCC"),
                custom_path,  # In case they pointed directly to ARM\ARMCC
            ]
            for path in search_paths:
                if self._try_armcc_path(path):
                    return
        
        # Fall back to common installation paths
        for path in KEIL_SEARCH_PATHS:
            if self._try_armcc_path(path):
                return

    def _try_armcc_path(self, path):
        """Try to detect ARMCC at the given path. Returns True if found."""
        candidates = [
            os.path.join(path, "bin", "armcc.exe"),
            os.path.join(path, "Bin", "armcc.exe"),
            os.path.join(path, "bin40", "armcc.exe"),
            os.path.join(path, "ARM", "ARMCC", "bin", "armcc.exe"),
        ]
        for armcc in candidates:
            if not os.path.isfile(armcc):
                continue
            armcc_dir = os.path.dirname(armcc)
            # Best effort probe; do not require a specific banner text.
            try:
                subprocess.run([armcc, "--vsn"], capture_output=True, text=True, timeout=5)
            except Exception:
                pass
            self._armcc_dir = armcc_dir
            self._mode = 'armcc'
            return True
        return False

    def is_installed(self):
        return self._mode is not None

    def mode(self):
        return self._mode

    def get_version(self):
        if self._mode == 'armcc':
            try:
                result = subprocess.run(
                    [os.path.join(self._armcc_dir, "armcc.exe"), "--vsn"],
                    capture_output=True, text=True, timeout=5)
                lines = (result.stdout + result.stderr).strip().split('\n')
                return lines[0] if lines else "ARMCC (unknown version)"
            except Exception:
                return "ARMCC (version check failed)"
        return "No compiler"

    def armcc(self):
        return os.path.join(self._armcc_dir, "armcc.exe") if self._armcc_dir else None

    def armasm(self):
        return os.path.join(self._armcc_dir, "armasm.exe") if self._armcc_dir else None

    def armlink(self):
        return os.path.join(self._armcc_dir, "armlink.exe") if self._armcc_dir else None

    def fromelf(self):
        return os.path.join(self._armcc_dir, "fromelf.exe") if self._armcc_dir else None


def load_external_libs():
    if os.path.isfile(EXTERNAL_LIBS_CONFIG):
        try:
            with open(EXTERNAL_LIBS_CONFIG, 'r') as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError):
            pass
    return {"libraries": []}
