"""
@file      event_handlers.py
@project   MCB32 Simulator
@author    Nils Achermann
@date      2026-04-05
@license   Apache License 2.0

@brief     Event handlers for UI events.

Board input to simulation state, display updates, logging. Mixin class providing
all runtime event callbacks for MCB32Simulator.
Handles buttons, joystick, potentiometer, TFT touch, tick, LED/TFT updates.

@dependencies
- PyQt5.QtGui, PyQt5.QtCore
"""

from PyQt5.QtGui import QImage
from PyQt5.QtCore import Qt


class EventHandlersMixin:
    """Mixin providing all event handler callbacks for MCB32Simulator."""

    def _on_button_press(self, num):
        if num == 0:
            self.hw.button0 = 1
        else:
            self.hw.button1 = 1
        self._sync_inputs_to_worker()
        self.board.update()

    def _on_button_release(self, num):
        if num == 0:
            self.hw.button0 = 0
        else:
            self.hw.button1 = 0
        self._sync_inputs_to_worker()
        self.board.update()

    def _on_joy_press(self, direction):
        setattr(self.hw, f'joy_{direction}', 1)
        self._sync_inputs_to_worker()
        self.board.update()

    def _on_joy_release(self, direction):
        setattr(self.hw, f'joy_{direction}', 0)
        self._sync_inputs_to_worker()
        self.board.update()

    def _on_pot_change(self, angle):
        self.hw.pot_angle = angle
        self.hw.pot_value = int(angle / 270 * 255)
        self.hw.adc1 = self.hw.pot_value
        self._sync_inputs_to_worker()
        self.board.update()

    def _on_tft_touch(self, tx, ty):
        self.hw.touch_x = tx
        self.hw.touch_y = ty
        self.hw.touched = True
        self._log(f"Touch DOWN at display ({tx}, {ty})", "debug", "Touch")
        # Forward to worker process if running
        if self._sim_worker and self._sim_worker.is_alive():
            self._sim_worker.send_touch(tx, ty)

    def _on_tft_release(self):
        self.hw.touched = False
        self._log("Touch UP", "debug", "Touch")
        if self._sim_worker and self._sim_worker.is_alive():
            self._sim_worker.send_release()

    def _on_tick(self):
        # Drain worker events if in multiprocess mode
        if self._sim_worker and self._sim_worker.is_alive():
            events = self._sim_worker.get_events(max_events=100)
            for evt_type, evt_data in events:
                if evt_type == "log":
                    self._log(*evt_data)
                elif evt_type == "led":
                    idx, val = evt_data
                    self.hw.P1[idx] = val
                elif evt_type == "frame_ready":
                    fb_info = self._sim_worker.read_framebuffer()
                    if fb_info and fb_info['data']:
                        img = QImage(fb_info['data'], fb_info['width'], fb_info['height'],
                                     fb_info['width'] * 3, QImage.Format_RGB888).copy()
                        if fb_info['width'] == 240 and fb_info['height'] == 320:
                            from PyQt5.QtGui import QTransform
                            # GRAM is 240×320 (portrait). Rotate 90° CW to get
                            # landscape 320×240 display orientation.
                            img = img.transformed(QTransform().rotate(90))
                        self.hw.tft_image = img
                elif evt_type == "error":
                    self._log(str(evt_data), "error", "System")
                elif evt_type == "loaded":
                    self._log(f"Worker loaded {evt_data} bytes", "info", "System")

        # Process pending API build requests (must run on GUI thread)
        if self._agent_api and hasattr(self._agent_api, '_pending_build_path'):
            path = self._agent_api._pending_build_path
            if path:
                self._agent_api._pending_build_path = None
                self.auto_load_build_run(path)

        # Process pending API direct-ELF start requests (must run on GUI thread)
        pending_elf = getattr(self, '_pending_start_elf', None)
        if pending_elf:
            self._pending_start_elf = None
            self._elf_path = pending_elf
            if self.hw.running:
                self._stop_sim()
            self._start_sim()

        self.port_monitor.update_display()
        self.board.update()

    def _on_sim_led_changed(self, index, value):
        self.hw.P1[index] = value

    def _on_sim_p0_changed(self, index, value):
        self.hw.P0_display[index] = value

    def _on_sim_tft_updated(self, image):
        self.hw.tft_image = image

    def _on_scheme_changed(self, scheme_name):
        self.config['color_scheme'] = scheme_name
        self._apply_color_scheme(scheme_name)
        self._log(f"Color scheme changed to: {scheme_name}", "info")

    def _on_rotation_changed(self, degrees):
        self.config['board_rotation'] = degrees
        self.board.set_rotation(degrees)
        self._log(f"Board rotation set to {degrees} degrees", "info")

    def _on_keil_path_changed(self, path):
        self.config['keil_path'] = path
        if path:
            self._log(f"Keil installation path set to: {path}", "info")
            self._log("Restart the application or reload the project to apply changes", "warning")
        else:
            self._log("Keil installation path cleared (using auto-detection)", "info")
            self._log("Restart the application or reload the project to apply changes", "warning")

    def _log(self, msg, level="", category="System"):
        self.console.log(msg, level, category)
