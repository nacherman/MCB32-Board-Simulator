#!/usr/bin/env python3
"""
@file      build_dll.py
@project   MCB32 Simulator
@author    Nils Achermann
@date      2026-04-05
@license   Apache License 2.0

@brief     Build script for stm32_periph.dll - the C peripheral simulation engine.

Compiles all c_engine/src/*.c files into a single shared library (DLL on Windows,
.so on Linux) placed at the project root where sim_engine.py and sim_worker.py
expect to find it.

@dependencies
- subprocess, sys, os
"""

import subprocess
import sys
import os

# ── Paths ────────────────────────────────────────────────────────────────────

# This script lives in software/c_engine/, project root is two levels up
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))  # software/c_engine/
SOFTWARE_DIR = os.path.dirname(SCRIPT_DIR)                # software/
ROOT = os.path.dirname(SOFTWARE_DIR)                      # project root
ENGINE_DIR = SCRIPT_DIR                                   # software/c_engine/
SRC_DIR = os.path.join(ENGINE_DIR, "src")
INC_DIR = os.path.join(ENGINE_DIR, "include")

# Output DLL placed in prebuilt/ directory
PREBUILT_DIR = os.path.join(ROOT, "prebuilt")
if sys.platform == "win32":
    OUTPUT = os.path.join(PREBUILT_DIR, "stm32_periph.dll")
else:
    OUTPUT = os.path.join(PREBUILT_DIR, "stm32_periph.so")

# ── Source files (order matters for some linkers) ────────────────────────────

SOURCES = [
    os.path.join(SRC_DIR, "lcd.c"),
    os.path.join(SRC_DIR, "gpio.c"),
    os.path.join(SRC_DIR, "spi.c"),
    os.path.join(SRC_DIR, "adc.c"),
    os.path.join(SRC_DIR, "timer.c"),
    os.path.join(SRC_DIR, "usart.c"),
    os.path.join(SRC_DIR, "i2c.c"),
    os.path.join(SRC_DIR, "system.c"),
    os.path.join(SRC_DIR, "touch.c"),
    os.path.join(SRC_DIR, "debug.c"),
    os.path.join(SRC_DIR, "sync.c"),
    os.path.join(SRC_DIR, "core.c"),
]

# ── Compiler flags ────────────────────────────────────────────────────────────

CFLAGS = [
    "-O2",              # Optimize for speed
    "-Wall",            # Enable warnings
    f"-I{INC_DIR}",     # Include c_engine/include/ for stm32_periph.h
    "-std=c99",
]

if sys.platform == "win32":
    CFLAGS += ["-shared", "-o", OUTPUT]
else:
    CFLAGS += ["-shared", "-fPIC", "-o", OUTPUT]


def build():
    """Compile all C sources into the shared library."""
    print(f"Building {OUTPUT}")
    print(f"Sources: {len(SOURCES)} files from {SRC_DIR}")

    cmd = ["gcc"] + CFLAGS + SOURCES
    print("Command:", " ".join(cmd))

    result = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if result.stdout:
        print(result.stdout)
    if result.stderr:
        print(result.stderr)

    if result.returncode == 0:
        print(f"\nBuild successful: {OUTPUT}")
    else:
        print(f"\nBuild FAILED (exit code {result.returncode})")
        sys.exit(result.returncode)


def clean():
    """Remove the compiled DLL."""
    if os.path.exists(OUTPUT):
        os.remove(OUTPUT)
        print(f"Removed {OUTPUT}")
    else:
        print("Nothing to clean.")


if __name__ == "__main__":
    if "--clean" in sys.argv:
        clean()
    else:
        build()
