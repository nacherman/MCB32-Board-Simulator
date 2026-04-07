#!/usr/bin/env python3
"""
Build script for MCB32 Board Simulator
Creates the distributable Setup.exe installer.

Usage:
    py build_installer.py          # Full build (PyInstaller + NSIS)
    py build_installer.py --exe    # PyInstaller only (create .exe)
    py build_installer.py --nsis   # NSIS only (create Setup.exe from existing dist/)
"""

import os
import sys
import subprocess
import shutil
import argparse

# Import patcher
try:
    import patch_exe_security
    PATCHER_AVAILABLE = True
except ImportError:
    PATCHER_AVAILABLE = False
    print("WARNING: patch_exe_security.py not found - CFG/CET patching disabled")

# Paths
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, '..', '..'))
SPEC_FILE = os.path.join(SCRIPT_DIR, 'build_exe.spec')
NSI_FILE = os.path.join(SCRIPT_DIR, 'installer.nsi')
DIST_DIR = os.path.join(SCRIPT_DIR, 'dist')
BUILD_DIR = os.path.join(SCRIPT_DIR, 'build')
NSIS_EXE = r'C:\Program Files (x86)\NSIS\makensis.exe'


def clean_build():
    """Remove previous build artifacts."""
    print("=" * 60)
    print("CLEANING previous build...")
    print("=" * 60)
    for d in [DIST_DIR, BUILD_DIR]:
        if os.path.exists(d):
            print(f"  Removing {d}")
            shutil.rmtree(d, ignore_errors=True)
    print("  Done.\n")


def build_exe():
    """Run PyInstaller to create the .exe application."""
    print("=" * 60)
    print("STEP 1: Building .exe with PyInstaller...")
    print("=" * 60)

    if not os.path.exists(SPEC_FILE):
        print(f"ERROR: Spec file not found: {SPEC_FILE}")
        return False

    cmd = [sys.executable, '-m', 'PyInstaller', '--clean', '--noconfirm', 
           '--distpath', DIST_DIR, '--workpath', BUILD_DIR, SPEC_FILE]
    print(f"  Running: {' '.join(cmd)}\n")

    result = subprocess.run(cmd, cwd=PROJECT_ROOT)

    if result.returncode != 0:
        print(f"\nERROR: PyInstaller failed with exit code {result.returncode}")
        return False

    exe_path = os.path.join(DIST_DIR, 'MCB32Simulator', 'MCB32Simulator.exe')
    if os.path.exists(exe_path):
        size_mb = os.path.getsize(exe_path) / (1024 * 1024)
        print(f"\n  SUCCESS: {exe_path} ({size_mb:.1f} MB)")
        
        # PATCH: Disable CFG/CET security mitigations
        if PATCHER_AVAILABLE:
            print("\n" + "=" * 60)
            print("STEP 1.5: Patching security mitigations (CFG/CET)...")
            print("=" * 60)
            old_dir = os.getcwd()
            os.chdir(SCRIPT_DIR)
            try:
                patch_success = patch_exe_security.patch_exe_security_mitigations(exe_path)
                if not patch_success:
                    print("\nWARNING: Patching failed - exe may crash on selftest!")
                    print("  The exe has CFG/CET enabled which breaks Unicorn JIT")
            finally:
                os.chdir(old_dir)
        else:
            print("\nWARNING: Patcher not available - exe may crash on selftest!")
        
        return True
    else:
        print(f"\nERROR: Expected output not found: {exe_path}")
        return False


def build_installer():
    """Run NSIS to create the Setup.exe installer."""
    print("\n" + "=" * 60)
    print("STEP 2: Building installer with NSIS...")
    print("=" * 60)

    if not os.path.exists(NSIS_EXE):
        print(f"ERROR: NSIS not found at: {NSIS_EXE}")
        print("  Install NSIS from https://nsis.sourceforge.io/")
        return False

    if not os.path.exists(NSI_FILE):
        print(f"ERROR: NSI script not found: {NSI_FILE}")
        return False

    dist_app = os.path.join(DIST_DIR, 'MCB32Simulator')
    if not os.path.exists(dist_app):
        print(f"ERROR: PyInstaller output not found: {dist_app}")
        print("  Run with --exe first, or run without flags for full build.")
        return False

    cmd = [NSIS_EXE, NSI_FILE]
    print(f"  Running: {' '.join(cmd)}\n")

    result = subprocess.run(cmd, cwd=SCRIPT_DIR)

    if result.returncode != 0:
        print(f"\nERROR: NSIS failed with exit code {result.returncode}")
        return False

    setup_path = os.path.join(SCRIPT_DIR, 'MCB32Simulator_Setup.exe')
    if os.path.exists(setup_path):
        size_mb = os.path.getsize(setup_path) / (1024 * 1024)
        print(f"\n  SUCCESS: {setup_path} ({size_mb:.1f} MB)")
        print(f"\n  This is your distributable installer!")
        return True
    else:
        print(f"\nERROR: Expected output not found: {setup_path}")
        return False


def main():
    parser = argparse.ArgumentParser(description='Build MCB32 Board Simulator installer')
    parser.add_argument('--exe', action='store_true', help='Only build the .exe (PyInstaller step)')
    parser.add_argument('--nsis', action='store_true', help='Only build the installer (NSIS step)')
    parser.add_argument('--no-clean', action='store_true', help='Skip cleaning previous build')
    args = parser.parse_args()

    print()
    print("  MCB32 Board Simulator - Build System")
    print("  =====================================")
    print(f"  Python:     {sys.version.split()[0]}")
    print(f"  PyInstaller: py -m PyInstaller")
    print(f"  NSIS:       {NSIS_EXE}")
    print()

    if args.exe:
        if not args.no_clean:
            clean_build()
        success = build_exe()
    elif args.nsis:
        success = build_installer()
    else:
        # Full build
        if not args.no_clean:
            clean_build()
        success = build_exe()
        if success:
            success = build_installer()

    print("\n" + "=" * 60)
    if success:
        print("BUILD COMPLETE!")
    else:
        print("BUILD FAILED!")
    print("=" * 60)

    return 0 if success else 1


if __name__ == '__main__':
    sys.exit(main())
