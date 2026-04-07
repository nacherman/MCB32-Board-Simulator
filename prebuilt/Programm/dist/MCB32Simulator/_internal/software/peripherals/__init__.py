"""
@file      __init__.py
@project   MCB32 Simulator
@author    Nils Achermann
@date      2026-04-05
@license   Apache License 2.0

@brief     peripherals package for STM32F107VC simulation.

Re-exports all public symbols for backwards compatibility with code that
previously imported directly from peripheral_models.py.

@dependencies
- .memory_map
- .registry
"""

from .memory_map import *
from .registry import PeripheralRegistry
