"""
@file      commands.py
@project   MCB32 Simulator
@author    Nils Achermann
@date      2026-04-05
@license   Apache License 2.0

@brief     All _cmd_* handler functions for the Agent API, extracted from AgentAPI.

Each function takes `api` as its first parameter (replaces `self`).
Provides a multitude of simulator control and query commands like
cmd_status, cmd_touch, cmd_screenshot, memory interactions, engine debug info, etc.

@dependencies
- base64
- struct, ctypes, os
- PyQt5, unicorn (used locally in functions)
"""

import base64


def cmd_status(api):
    hw = api.sim.hw
    result = {
        "running": hw.running,
        "touched": hw.touched,
        "touch_x": hw.touch_x,
        "touch_y": hw.touch_y,
        "pot_value": hw.pot_value,
        "button0": hw.button0,
        "button1": hw.button1,
        "leds": list(hw.P1),
        "p0": list(hw.P0),
    }
    # Add engine stats if available
    engine = getattr(api.sim, '_sim_engine', None)
    if engine:
        result["total_cycles"] = getattr(engine, '_total_cycles', 0)
    worker = getattr(api.sim, '_sim_worker', None)
    if worker and worker.is_alive():
        fb_info = worker.read_framebuffer()
        if fb_info:
            result["total_cycles"] = fb_info['cycles']
            result["fps"] = fb_info['fps']
            result["frame"] = fb_info['frame']
    return {"result": result}


def cmd_touch(api, x, y):
    x = max(0, min(319, int(x)))
    y = max(0, min(239, int(y)))
    api.sim.hw.touch_x = x
    api.sim.hw.touch_y = y
    api.sim.hw.touched = True
    api.sim._log(f"API touch: ({x}, {y})", "debug", "Touch")
    # Send to worker if running, otherwise poke in-process engine
    worker = getattr(api.sim, '_sim_worker', None)
    if worker and worker.is_alive():
        worker.send_touch(x, y)
    else:
        engine = getattr(api.sim, '_sim_engine', None)
        if engine and hasattr(engine, '_hw_state') and engine._hw_state:
            engine._c_set_touch(engine._hw_state, x, y, 1)
    return {"result": "ok", "x": x, "y": y}


def cmd_release(api):
    api.sim.hw.touched = False
    api.sim._log("API release", "debug", "Touch")
    worker = getattr(api.sim, '_sim_worker', None)
    if worker and worker.is_alive():
        worker.send_release()
    else:
        engine = getattr(api.sim, '_sim_engine', None)
        if engine and hasattr(engine, '_hw_state') and engine._hw_state:
            engine._c_set_touch(engine._hw_state, 0, 0, 0)
    return {"result": "ok"}


def cmd_screenshot(api, raw=False, touch_overlay=False):
    hw = api.sim.hw
    img = hw.tft_image
    if img is None or img.isNull():
        return {"error": "No display image available"}

    overlay_info = {}
    if touch_overlay:
        # Draw touch markers on a copy of the image
        from PyQt5.QtGui import QPainter, QColor, QPen, QImage
        from PyQt5.QtCore import Qt, QPoint
        img = img.copy()  # Don't modify original
        painter = QPainter(img)
        painter.setRenderHint(QPainter.Antialiasing)

        # Red crosshair: where the GUI injected the touch
        if hw.touched:
            tx, ty = hw.touch_x, hw.touch_y
            pen = QPen(QColor(255, 0, 0), 2)
            painter.setPen(pen)
            painter.drawLine(tx - 10, ty, tx + 10, ty)
            painter.drawLine(tx, ty - 10, tx, ty + 10)
            painter.drawEllipse(QPoint(tx, ty), 6, 6)
            overlay_info["gui_touch"] = {"x": tx, "y": ty}

        # Green crosshair: where firmware detected the touch (from debug struct)
        engine = getattr(api.sim, '_sim_engine', None)
        if engine and engine._uc:
            import struct
            try:
                magic = struct.unpack('<I', bytes(engine._uc.mem_read(0x20008000, 4)))[0]
                if magic == 0xDEADBEEF:
                    fx = struct.unpack('<I', bytes(engine._uc.mem_read(0x20008004, 4)))[0]
                    fy = struct.unpack('<I', bytes(engine._uc.mem_read(0x20008008, 4)))[0]
                    is_t = struct.unpack('<I', bytes(engine._uc.mem_read(0x20008028, 4)))[0]
                    if is_t and fx < 320 and fy < 240:
                        pen = QPen(QColor(0, 255, 0), 2)
                        painter.setPen(pen)
                        painter.drawLine(fx - 10, fy, fx + 10, fy)
                        painter.drawLine(fx, fy - 10, fx, fy + 10)
                        painter.drawEllipse(QPoint(fx, fy), 8, 8)
                        overlay_info["fw_touch"] = {"x": int(fx), "y": int(fy)}
            except Exception:
                pass
        painter.end()

    if raw:
        ptr = img.constBits()
        ptr.setsize(img.byteCount() if hasattr(img, 'byteCount') else img.sizeInBytes())
        data = bytes(ptr)
        result = {
            "result": base64.b64encode(data).decode('ascii'),
            "width": img.width(),
            "height": img.height(),
            "format": "rgb888"
        }
    else:
        from PyQt5.QtCore import QBuffer, QIODevice
        buffer = QBuffer()
        buffer.open(QIODevice.WriteOnly)
        img.save(buffer, "PNG")
        data = bytes(buffer.data())
        buffer.close()
        result = {
            "result": base64.b64encode(data).decode('ascii'),
            "width": img.width(),
            "height": img.height(),
            "format": "png"
        }
    if overlay_info:
        result["touch_overlay"] = overlay_info
    return result


def cmd_get_leds(api):
    return {"result": list(api.sim.hw.P1)}


def cmd_set_p0(api, value):
    value = int(value) & 0xFF
    for i in range(8):
        api.sim.hw.P0[i] = (value >> i) & 1
    return {"result": "ok", "value": value}


def cmd_button(api, btn_id, pressed):
    btn_id = int(btn_id)
    if btn_id == 0:
        api.sim.hw.button0 = 1 if pressed else 0
    elif btn_id == 1:
        api.sim.hw.button1 = 1 if pressed else 0
    else:
        return {"error": f"Invalid button: {btn_id}"}
    return {"result": "ok"}


def cmd_joy(api, direction, pressed):
    valid = ['up', 'down', 'left', 'right', 'select']
    if direction not in valid:
        return {"error": f"Invalid direction: {direction}. Use: {valid}"}
    setattr(api.sim.hw, f'joy_{direction}', 1 if pressed else 0)
    return {"result": "ok"}


def cmd_set_pot(api, value):
    value = max(0, min(255, int(value)))
    api.sim.hw.pot_value = value
    api.sim.hw.pot_angle = value / 255 * 270
    api.sim.hw.adc1 = value
    return {"result": "ok", "value": value}


def cmd_start(api):
    try:
        from PyQt5.QtCore import QTimer
        QTimer.singleShot(0, api.sim._start_sim)
        return {"result": "ok"}
    except Exception as e:
        return {"error": str(e)}


def cmd_stop(api):
    try:
        from PyQt5.QtCore import QTimer
        QTimer.singleShot(0, api.sim._stop_sim)
        return {"result": "ok"}
    except Exception as e:
        return {"error": str(e)}


def cmd_reset(api):
    try:
        from PyQt5.QtCore import QTimer
        QTimer.singleShot(0, api.sim._reset_board)
        return {"result": "ok"}
    except Exception as e:
        return {"error": str(e)}


def cmd_touch_debug(api):
    result = {
        "hw_touched": api.sim.hw.touched,
        "hw_touch_x": api.sim.hw.touch_x,
        "hw_touch_y": api.sim.hw.touch_y,
    }
    engine = getattr(api.sim, '_sim_engine', None)
    if engine and getattr(engine, '_periph', None) and getattr(engine, '_hw_state', None):
        p = engine._periph
        hs = engine._hw_state
        # Ensure debug export signatures are configured once.
        if not hasattr(p, '_lcd_debug_configured'):
            import ctypes
            p.stm32_get_lcd_debug.argtypes = [ctypes.c_void_p, ctypes.c_int]
            p.stm32_get_lcd_debug.restype = ctypes.c_uint32
            p._lcd_debug_configured = True
        g = lambda f: p.stm32_get_lcd_debug(hs, f)
        result["gpioe_odr"] = f"{p.stm32_get_gpio_odr(hs, 4):#010x}"
        result["touch_pressed"] = g(20)
        result["touch_raw_set"] = f"x={g(21)>>16} y={g(21)&0xFFFF}"
        result["touch_raw_sent"] = f"x={g(19)>>16} y={g(19)&0xFFFF}"
        result["touch_edges"] = g(16)
        result["touch_cmds"] = g(17)
        result["touch_cs"] = g(18)
        result["touch_cmd_count"] = g(24)
        trace_count = g(24)
        if trace_count > 16:
            trace_count = 16
        result["touch_cmd_trace"] = [
            f"cmd=0x{(g(25+i)>>24)&0xFF:02X} ch={((g(25+i)>>20)&0xF)} raw={((g(25+i)>>4)&0xFFF)}"
            for i in range(trace_count) if g(25+i) != 0
        ]
    return {"result": result}


def cmd_speed_estimate(api):
    """Estimate how fast the code would run on real 72MHz hardware."""
    result = {}
    engine = getattr(api.sim, '_sim_engine', None)
    if engine:
        cycles = engine._total_cycles
        hw_freq = 72_000_000  # 72 MHz
        hw_time = cycles / hw_freq if hw_freq > 0 else 0
        result["total_cycles"] = cycles
        result["hw_clock_mhz"] = 72
        result["hw_elapsed_seconds"] = round(hw_time, 3)
        result["hw_elapsed_readable"] = f"{hw_time:.3f}s"
    worker = getattr(api.sim, '_sim_worker', None)
    if worker and worker.is_alive():
        fb_info = worker.read_framebuffer()
        if fb_info:
            cycles = fb_info['cycles']
            hw_freq = 72_000_000
            hw_time = cycles / hw_freq
            result["total_cycles"] = cycles
            result["hw_clock_mhz"] = 72
            result["hw_elapsed_seconds"] = round(hw_time, 3)
            result["hw_elapsed_readable"] = f"{hw_time:.3f}s"
            result["sim_fps"] = fb_info['fps']
            result["sim_frame"] = fb_info['frame']
    return {"result": result}


def cmd_build(api, project_path):
    """Load project, build, and auto-start simulation."""
    if not project_path:
        return {"error": "No project path provided"}
    try:
        import os
        if not os.path.exists(project_path):
            return {"error": f"File not found: {project_path}"}
        # Store path and set flag - _on_tick on GUI thread will pick it up
        api._pending_build_path = project_path
        return {"result": "ok", "project": project_path, "note": "build queued, will auto-run when done"}
    except Exception as e:
        return {"error": str(e)}


def cmd_lcd_debug(api):
    """Query LCD debug state from C engine."""
    engine = getattr(api.sim, '_sim_engine', None)
    if not engine or not engine._hw_state:
        return {"error": "No engine"}
    try:
        import ctypes
        p = engine._periph
        if not hasattr(p, '_lcd_debug_configured'):
            p.stm32_get_lcd_debug.argtypes = [ctypes.c_void_p, ctypes.c_int]
            p.stm32_get_lcd_debug.restype = ctypes.c_uint32
            p._lcd_debug_configured = True
        hs = engine._hw_state
        g = lambda f: p.stm32_get_lcd_debug(hs, f)
        last4 = g(15)
        return {"result": {
            "madctl": f"0x{g(0):02X}",
            "width": g(1), "height": g(2),
            "current_cmd": f"0x{g(3):02X}",
            "writing_pixels": g(4),
            "pending_dc": g(5),
            "window": f"col={g(6)}-{g(7)} row={g(8)}-{g(9)}",
            "fifo": f"pos={g(10)}/{g(11)}",
            "total_pixels": g(12),
            "total_commands": g(13),
            "total_data_bytes": g(14),
            "last_cmds": f"{(last4>>24)&0xFF:02X} {(last4>>16)&0xFF:02X} {(last4>>8)&0xFF:02X} {last4&0xFF:02X}",
            "p1_area_green": g(57),
            "p1_area_nonblack": g(58),
            "touch_edges": g(16),
            "touch_cmds": g(17),
            "touch_cs": g(18),
            "touch_raw_sent": f"x={g(19)>>16} y={g(19)&0xFFFF}",
            "touch_pressed": g(20),
            "touch_raw_set": f"x={g(21)>>16} y={g(21)&0xFFFF}",
            "touch_cmd_count": g(24),
            "touch_cmd_trace": [
                f"cmd=0x{(g(25+i)>>24)&0xFF:02X} ch={((g(25+i)>>20)&0xF)} raw={((g(25+i)>>4)&0xFFF)} screen={((g(25+i)>>4)&0xFFF)*320//4096 if ((g(25+i)>>20)&0xF)==5 else ((g(25+i)>>4)&0xFFF)*240//4096}"
                for i in range(min(16, g(24) if g(24) < 16 else 16)) if g(25+i) != 0
            ],
            "rddid_cmd_count": g(60),
            "fifo_bytes_served": g(61),
            "fifo_served_idx": g(62),
            "fifo_last_served": [f"0x{g(63+i):02X}" for i in range(8)],
            "spi3_dc0_cmd":    g(71),
            "spi3_dc1_data":   g(72),
            "spi3_fallback":   g(73),
            "spi3_fifo":       g(74),
            "dc_edges_total":  g(75),
            "dc_edges_cmd":    g(76),
            "dc_edges_data":   g(77),
            "rdid1_0xDA":      g(78),
            "rdid2_0xDB":      g(79),
            "rdid3_0xDC":      g(80),
            "rddst_0x09":      g(81),
        }}
    except Exception as e:
        return {"error": str(e)}


def cmd_load_elf(api, elf_path):
    if not elf_path:
        return {"error": "No ELF path provided"}
    try:
        import os
        if not os.path.exists(elf_path):
            return {"error": f"File not found: {elf_path}"}
        api.sim._elf_path = elf_path
        # Queue an auto-start on the GUI thread via _on_tick
        api.sim._pending_start_elf = elf_path
        return {"result": "ok", "elf": elf_path, "note": "simulation will auto-start"}
    except Exception as e:
        return {"error": str(e)}


def cmd_write_mem(api, addr, value, size=4):
    """Write to Unicorn emulator memory."""
    engine = getattr(api.sim, '_sim_engine', None)
    if not engine or not engine._uc:
        return {"error": "No engine running"}
    try:
        import struct
        addr = int(addr)
        value = int(value)
        if size == 1:
            engine._uc.mem_write(addr, struct.pack('<B', value & 0xFF))
        elif size == 2:
            engine._uc.mem_write(addr, struct.pack('<H', value & 0xFFFF))
        else:
            engine._uc.mem_write(addr, struct.pack('<I', value & 0xFFFFFFFF))
        return {"result": "ok", "addr": f"{addr:#010x}", "value": f"{value:#x}"}
    except Exception as e:
        return {"error": str(e)}


def cmd_read_mem(api, addr, size=4):
    """Read memory from the Unicorn emulator."""
    engine = getattr(api.sim, '_sim_engine', None)
    if not engine or not engine._uc:
        return {"error": "No engine running"}
    try:
        import struct
        addr = int(addr)
        data = bytes(engine._uc.mem_read(addr, int(size)))
        if size == 4:
            val = struct.unpack('<I', data)[0]
            return {"result": f"{val:#010x}", "raw": data.hex(), "decimal": val}
        elif size == 2:
            val = struct.unpack('<H', data)[0]
            return {"result": f"{val:#06x}", "raw": data.hex(), "decimal": val}
        else:
            return {"result": data.hex()}
    except Exception as e:
        return {"error": str(e)}


def cmd_fb_analyze(api, x0=None, y0=None, x1=None, y1=None):
    """Analyze framebuffer: pixel counts, color stats, sample pixels.
    Optional region (x0,y0)-(x1,y1); defaults to full display."""
    engine = getattr(api.sim, '_sim_engine', None)
    if not engine or not getattr(engine, '_hw_state', None):
        return {"error": "No engine running"}
    try:
        p = engine._periph
        hs = engine._hw_state

        # Full-display stats
        total = p.stm32_get_fb_width(hs) * p.stm32_get_fb_height(hs)
        nonblack = p.stm32_count_nonblack_pixels(hs)
        w = p.stm32_get_fb_width(hs)
        h = p.stm32_get_fb_height(hs)

        # Count green pixels (fills for active LEDs): R<80 G>150 B<80
        green = p.stm32_count_color_in_region(hs, 0, 0, w-1, h-1,
                                               0, 80, 150, 255, 0, 80)
        # Count yellow pixels (text labels): R>150 G>150 B<80
        yellow = p.stm32_count_color_in_region(hs, 0, 0, w-1, h-1,
                                                150, 255, 150, 255, 0, 80)

        result = {
            "width": w, "height": h,
            "total_pixels": total,
            "nonblack_pixels": nonblack,
            "nonblack_pct": round(100.0 * nonblack / total, 2) if total else 0,
            "green_pixels": green,
            "yellow_pixels": yellow,
            "gpioe_odr": f"{p.stm32_get_gpio_odr(hs, 4):#010x}",
            "p1_state": f"{(p.stm32_get_gpio_odr(hs, 4) >> 8) & 0xFF:#04x}",
        }

        # Sample a 10x10 grid of pixels
        samples = {}
        for sy in range(0, h, h // 5 or 1):
            for sx in range(0, w, w // 5 or 1):
                px = p.stm32_get_pixel(hs, sx, sy)
                if px != 0:
                    samples[f"{sx},{sy}"] = f"#{px:06X}"
        result["nonblack_samples"] = samples

        # Optional region analysis
        if x0 is not None and y0 is not None and x1 is not None and y1 is not None:
            x0, y0, x1, y1 = int(x0), int(y0), int(x1), int(y1)
            region_nonblack = p.stm32_count_color_in_region(
                hs, x0, y0, x1, y1, 1, 255, 0, 255, 0, 255)
            region_green = p.stm32_count_color_in_region(
                hs, x0, y0, x1, y1, 0, 80, 150, 255, 0, 80)
            result["region"] = {
                "x0": x0, "y0": y0, "x1": x1, "y1": y1,
                "area": (x1-x0+1)*(y1-y0+1),
                "nonblack": region_nonblack,
                "green": region_green,
            }
            # Sample pixels in region
            region_samples = {}
            step_x = max(1, (x1-x0) // 5)
            step_y = max(1, (y1-y0) // 5)
            for sy in range(y0, y1+1, step_y):
                for sx in range(x0, x1+1, step_x):
                    px = p.stm32_get_pixel(hs, sx, sy)
                    region_samples[f"{sx},{sy}"] = f"#{px:06X}"
            result["region"]["samples"] = region_samples

        return {"result": result}
    except Exception as e:
        return {"error": str(e)}


def cmd_debug_engine(api):
    """Return internal simulation engine state for debugging."""
    engine = getattr(api.sim, '_sim_engine', None)
    if not engine:
        return {"error": "No engine running"}
    result = {
        "total_cycles": engine._total_cycles,
        "fps": engine._fps,
    }
    if engine._periph and engine._hw_state:
        result["ticks"] = engine._periph.stm32_get_ticks(engine._hw_state)
        result["systick_pending"] = engine._periph.stm32_systick_pending(engine._hw_state)
    if engine._uc:
        from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_SP, UC_ARM_REG_LR
        result["pc"] = f"{engine._uc.reg_read(UC_ARM_REG_PC):#010x}"
        result["sp"] = f"{engine._uc.reg_read(UC_ARM_REG_SP):#010x}"
        result["lr"] = f"{engine._uc.reg_read(UC_ARM_REG_LR):#010x}"
    if engine._vector_table:
        result["systick_handler"] = f"{engine._vector_table[15]:#010x}"
    result["touchp0_all_addr"] = f"{engine._touchp0_all_addr:#010x}"
    result["touchp0_arr_addr"] = f"{engine._touchp0_arr_addr:#010x}"
    result["cal_addrs"] = {k: f"{v:#010x}" for k, v in engine._cal_addrs.items()}
    sim = api.sim
    result["elf_path"] = getattr(sim, '_elf_path', None)
    return {"result": result}
