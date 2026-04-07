# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec file for MCB32 Board Simulator
# Build with:  py -m PyInstaller build_exe.spec

import os
import sys
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules, collect_all

block_cipher = None

# Project root - Calculate from SPECPATH (PyInstaller sets this automatically)
# SPECPATH is the directory containing this .spec file
# prebuilt/Programm -> prebuilt -> Board_Simulator
PROJECT_ROOT = os.path.abspath(os.path.join(SPECPATH, '..', '..'))

# Output directories - keep everything in prebuilt/Programm
DISTPATH = os.path.join(SPECPATH, 'dist')
BUILDPATH = os.path.join(SPECPATH, 'build')

# Collect EVERYTHING for unicorn and elftools so PyInstaller bundles them
# properly as importable packages (not just data files).
unicorn_datas, unicorn_binaries, unicorn_hiddenimports = collect_all('unicorn')
elftools_datas, elftools_binaries, elftools_hiddenimports = collect_all('elftools')

# Data files to include alongside the exe
datas = [
    # Logo for window icon (runtime)
    (os.path.join(PROJECT_ROOT, 'docs', 'Logo', 'NA-Logo_SIM.png'), os.path.join('docs', 'Logo')),
    # Default config
    (os.path.join(PROJECT_ROOT, 'simulator_config.json'), '.'),
    # Prebuilt DLLs
    (os.path.join(PROJECT_ROOT, 'prebuilt', 'accel.dll'), 'prebuilt'),
    (os.path.join(PROJECT_ROOT, 'prebuilt', 'stm32_periph.dll'), 'prebuilt'),
    # ALL software files (Recursive) - including config_manager.py and subfolders
    (os.path.join(PROJECT_ROOT, 'software'), 'software'),
]
datas += unicorn_datas
datas += elftools_datas

# Binaries
binaries = []
binaries += unicorn_binaries
binaries += elftools_binaries

a = Analysis(
    [os.path.join(PROJECT_ROOT, 'main.py')],
    pathex=[
        PROJECT_ROOT,
        os.path.join(PROJECT_ROOT, 'software'),
    ],
    binaries=binaries,
    datas=datas,
    hiddenimports=[
        # Core modules
        'PyQt5',
        'PyQt5.QtWidgets',
        'PyQt5.QtCore',
        'PyQt5.QtGui',
        'PyQt5.sip',
        'json',
        'socket',
        'threading',
        'struct',
        'ctypes',
        'pathlib',
        'xml.etree.ElementTree',
        'uuid',
        'tempfile',
        'subprocess',
    ] + unicorn_hiddenimports + elftools_hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # Standard excludes - large packages we don't need
        'matplotlib',
        'numpy',
        'scipy',
        'pandas',
        'tkinter',
        'PIL',
        'cv2',
        'test',
        'unittest',
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,  # --onedir mode
    name='MCB32Simulator',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,  # Set to True for debugging crashes
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=os.path.join(PROJECT_ROOT, 'prebuilt', 'Programm', 'NA-Logo_SIM.ico'),
    version_info=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='MCB32Simulator',
)
