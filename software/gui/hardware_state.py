"""
@file      hardware_state.py
@project   MCB32 Simulator
@author    Nils Achermann
@date      2026-04-05
@license   Apache License 2.0

@brief     Hardware state mirror.

Tracks all STM32F107VC board inputs/outputs. Mirrors real STM32F107VC register
state in Python. Reset to all-zero/off on board reset, exactly like real hardware.

@dependencies
- PyQt5.QtGui
"""

from PyQt5.QtGui import QImage, QColor


class HardwareState:
    def __init__(self):
        self.reset()

    def reset(self):
        self.P0 = [0] * 8
        self.P0_display = [0] * 8  # Readback from sim engine (TouchP0[] in firmware RAM)
        self.P1 = [0] * 8
        self.button0 = 0
        self.button1 = 0
        self.joy_right = 0
        self.joy_up = 0
        self.joy_left = 0
        self.joy_down = 0
        self.joy_select = 0
        self.pot_angle = 0.0
        self.pot_value = 0
        self.adc1 = 0
        self.tft_image = QImage(320, 240, QImage.Format_RGB888)
        self.tft_image.fill(QColor(0, 0, 0))
        self.touch_x = 0
        self.touch_y = 0
        self.touched = False
        self.running = False
        self.boot_led = False

    @property
    def P0_byte(self):
        return sum(self.P0[i] << i for i in range(8))

    @property
    def P1_byte(self):
        return sum(self.P1[i] << i for i in range(8))
