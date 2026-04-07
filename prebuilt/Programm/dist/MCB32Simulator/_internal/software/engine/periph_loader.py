"""
@file      periph_loader.py
@project   MCB32 Simulator
@author    Nils Achermann
@date      2026-04-05
@license   Apache License 2.0

@brief     Loads stm32_periph.dll C engine.

Configures ctypes function signatures and returns a namespace object with all
function references pre-bound for hot-path performance. Called once during simulator startup.

@dependencies
- os, sys, ctypes
- .constants
"""

import os
import sys
import ctypes

from .constants import PERIPH_SIZE


def load_periph_engine(log_fn):
    """Load stm32_periph.dll and set up all ctypes function signatures.

    Args:
        log_fn: callable(msg, level, category) for logging.

    Returns:
        A SimpleNamespace-like object with attributes:
          - dll      : the raw ctypes.CDLL instance
          - hw_state : opaque c_void_p returned by stm32_create()
          - buf      : (c_uint8 * PERIPH_SIZE) buffer for bulk sync
          - c_write, c_read, c_bb_write, c_bb_read,
            c_sys_write, c_sys_read, c_tick, c_systick_pending,
            c_set_gpio_input, c_set_touch, c_set_touch_raw,
            c_set_adc_channel, c_get_fb_width, c_get_fb_height,
            c_copy_framebuffer, c_lcd_dirty, c_count_nonblack,
            c_get_pixel, c_get_gpio_odr, c_count_color_region
    """
    dll_name = "stm32_periph.dll" if sys.platform == "win32" else "stm32_periph.so"
    
    # Handle PyInstaller frozen bundle vs. source execution
    if getattr(sys, 'frozen', False):
        # Running as PyInstaller bundle - DLL is in _MEIPASS temp directory
        bundle_dir = getattr(sys, '_MEIPASS', os.path.dirname(sys.executable))
        dll_path = os.path.join(bundle_dir, "prebuilt", dll_name)
        log_fn(f"[FROZEN MODE] Looking for DLL at: {dll_path}", "info", "System")
        log_fn(f"[FROZEN MODE] _MEIPASS={bundle_dir}", "info", "System")
        log_fn(f"[FROZEN MODE] DLL exists: {os.path.exists(dll_path)}", "info", "System")
        # Also try root of _MEIPASS if not in prebuilt subfolder
        if not os.path.exists(dll_path):
            dll_path_alt = os.path.join(bundle_dir, dll_name)
            log_fn(f"[FROZEN MODE] Trying alternate path: {dll_path_alt}", "info", "System")
            if os.path.exists(dll_path_alt):
                dll_path = dll_path_alt
    else:
        # Running from source - navigate to project root
        project_root = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
        dll_path = os.path.join(project_root, "prebuilt", dll_name)
    
    if not os.path.exists(dll_path):
        raise FileNotFoundError(
            f"{dll_name} not found at {dll_path} — check prebuilt/ directory"
        )

    p = ctypes.CDLL(dll_path)

    # Configure function signatures
    p.stm32_create.restype = ctypes.c_void_p
    p.stm32_destroy.argtypes = [ctypes.c_void_p]
    p.stm32_read.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int]
    p.stm32_read.restype = ctypes.c_uint32
    p.stm32_write.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_int]
    p.stm32_sys_read.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    p.stm32_sys_read.restype = ctypes.c_uint32
    p.stm32_sys_write.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32]
    p.stm32_bb_read.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    p.stm32_bb_read.restype = ctypes.c_uint32
    p.stm32_bb_write.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32]
    p.stm32_tick.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    p.stm32_systick_pending.argtypes = [ctypes.c_void_p]
    p.stm32_systick_pending.restype = ctypes.c_int
    p.stm32_set_gpio_input.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint16]
    p.stm32_set_touch.argtypes = [ctypes.c_void_p, ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint8]
    p.stm32_set_touch_raw.argtypes = [ctypes.c_void_p, ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint8]
    p.stm32_set_adc_channel.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint16]
    p.stm32_get_fb_width.argtypes = [ctypes.c_void_p]
    p.stm32_get_fb_width.restype = ctypes.c_int
    p.stm32_get_fb_height.argtypes = [ctypes.c_void_p]
    p.stm32_get_fb_height.restype = ctypes.c_int
    p.stm32_copy_framebuffer.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint8), ctypes.c_int]
    p.stm32_sync_periph_to_buffer.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint8), ctypes.c_int]
    p.stm32_get_ticks.argtypes = [ctypes.c_void_p]
    p.stm32_get_ticks.restype = ctypes.c_uint64

    # LCD dirty flag checker
    p.stm32_lcd_dirty.argtypes = [ctypes.c_void_p]
    p.stm32_lcd_dirty.restype = ctypes.c_int

    # Diagnostic exports
    p.stm32_count_nonblack_pixels.argtypes = [ctypes.c_void_p]
    p.stm32_count_nonblack_pixels.restype = ctypes.c_int

    p.stm32_get_pixel.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
    p.stm32_get_pixel.restype = ctypes.c_uint32

    p.stm32_get_gpio_odr.argtypes = [ctypes.c_void_p, ctypes.c_int]
    p.stm32_get_gpio_odr.restype = ctypes.c_uint32

    p.stm32_count_color_in_region.argtypes = [
        ctypes.c_void_p,
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        ctypes.c_uint8, ctypes.c_uint8,
        ctypes.c_uint8, ctypes.c_uint8,
        ctypes.c_uint8, ctypes.c_uint8,
    ]
    p.stm32_count_color_in_region.restype = ctypes.c_int

    # LCD SPI DC state save/restore across SysTick interrupt delivery
    p.stm32_save_lcd_spi_state.argtypes = [ctypes.c_void_p]
    p.stm32_restore_lcd_spi_state.argtypes = [ctypes.c_void_p]

    hw_state = p.stm32_create()
    buf = (ctypes.c_uint8 * PERIPH_SIZE)()

    log_fn("C peripheral engine loaded (stm32_periph.dll)", "info", "System")

    # Bundle everything into a plain object for easy attribute access
    class _Engine:
        pass

    eng = _Engine()
    eng.dll       = p
    eng.hw_state  = hw_state
    eng.buf       = buf
    # Cache ctypes function references for hot-path performance
    eng.c_write            = p.stm32_write
    eng.c_read             = p.stm32_read
    eng.c_bb_write         = p.stm32_bb_write
    eng.c_bb_read          = p.stm32_bb_read
    eng.c_sys_write        = p.stm32_sys_write
    eng.c_sys_read         = p.stm32_sys_read
    eng.c_tick             = p.stm32_tick
    eng.c_systick_pending  = p.stm32_systick_pending
    eng.c_set_gpio_input   = p.stm32_set_gpio_input
    eng.c_set_touch        = p.stm32_set_touch
    eng.c_set_touch_raw    = p.stm32_set_touch_raw
    eng.c_set_adc_channel  = p.stm32_set_adc_channel
    eng.c_get_fb_width     = p.stm32_get_fb_width
    eng.c_get_fb_height    = p.stm32_get_fb_height
    eng.c_copy_framebuffer = p.stm32_copy_framebuffer
    eng.c_lcd_dirty        = p.stm32_lcd_dirty
    eng.c_count_nonblack   = p.stm32_count_nonblack_pixels
    eng.c_get_pixel        = p.stm32_get_pixel
    eng.c_get_gpio_odr     = p.stm32_get_gpio_odr
    eng.c_count_color_region = p.stm32_count_color_in_region
    eng.c_save_lcd_spi      = p.stm32_save_lcd_spi_state
    eng.c_restore_lcd_spi   = p.stm32_restore_lcd_spi_state

    return eng
