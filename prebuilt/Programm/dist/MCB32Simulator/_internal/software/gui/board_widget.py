"""
@file      board_widget.py
@project   MCB32 Simulator
@author    Nils Achermann
@date      2026-04-05
@license   Apache License 2.0

@brief     BoardWidget for drawing MCB32 UI.

Renders the MCB32 PCB and handles all mouse/keyboard input.
Portrait orientation, blue PCB, all components match the real board.
Supports rotation (0/90/180/270 degrees) and screen-only view mode.

@dependencies
- math
- PyQt5 Base Modules
"""

import math

from PyQt5.QtWidgets import QWidget, QSizePolicy
from PyQt5.QtCore import Qt, QRectF, QPointF, pyqtSignal
from PyQt5.QtGui import (
    QPainter, QColor, QPen, QBrush, QFont, QRadialGradient,
    QLinearGradient, QPainterPath, QImage
)


class BoardWidget(QWidget):
    """Draws the MCB32 board in portrait orientation with blue PCB.
    Supports rotation (0/90/180/270) and screen-only view mode."""

    BOARD_W = 580
    BOARD_H = 1060

    button_pressed = pyqtSignal(int)
    button_released = pyqtSignal(int)
    joy_pressed = pyqtSignal(str)
    joy_released = pyqtSignal(str)
    pot_changed = pyqtSignal(float)
    tft_touched = pyqtSignal(int, int)
    tft_released = pyqtSignal()
    reset_clicked = pyqtSignal()

    def __init__(self, hw_state, parent=None):
        super().__init__(parent)
        self.hw = hw_state
        self.setMinimumSize(400, 700)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)

        self._dragging_pot = False
        self._pressed_button = None
        self._pressed_joy = None
        self._pressing_tft = False
        self._rotation = 0  # 0, 90, 180, 270
        self._screen_only = False
        self._board_bg_color = QColor(40, 40, 50)
        self._pcb_colors = None  # Set via set_pcb_colors()

        self._init_layout()

    def set_rotation(self, degrees):
        self._rotation = degrees % 360
        self.update()

    def set_screen_only(self, enabled):
        self._screen_only = enabled
        self.update()

    def set_board_bg(self, color_str):
        self._board_bg_color = QColor(color_str)
        self.update()

    def set_pcb_colors(self, scheme):
        """Set PCB colors from a color scheme dict."""
        self._pcb_colors = scheme
        self.update()

    def _init_layout(self):
        W = self.BOARD_W

        # === TFT DAUGHTER BOARD ===
        self.tft_module_rect = QRectF(10, 0, W - 20, 400)
        self.tft_screen_rect = QRectF(50, 30, 480, 320)
        self.tft_mount_holes = [
            QPointF(28, 18), QPointF(W - 28, 18),
            QPointF(28, 382), QPointF(W - 28, 382),
        ]

        # === MAIN PCB ===
        self.pcb_rect = QRectF(20, 340, W - 40, 710)
        self.pcb_mount_holes = [
            QPointF(38, 358), QPointF(W - 38, 358),
            QPointF(38, 1032), QPointF(W - 38, 1032),
        ]

        # === MCU ===
        mcu_cx = W / 2
        mcu_cy = 650
        mcu_size = 120
        self.mcu_rect = QRectF(mcu_cx - mcu_size/2, mcu_cy - mcu_size/2,
                                mcu_size, mcu_size)

        # === 8x GREEN LEDs ===
        self.led_rects = []
        led_x = 65
        led_start_y = 480
        led_spacing = 24
        for i in range(8):
            y = led_start_y + (7 - i) * led_spacing
            self.led_rects.append(QRectF(led_x - 7, y - 7, 14, 14))

        # === POTENTIOMETER ===
        self.pot_center = QPointF(65, 430)
        self.pot_rect = QRectF(39, 404, 52, 52)

        # === JOYSTICK ===
        joy_cx, joy_cy = 70, 740
        js = 18
        self.joy_rect = QRectF(joy_cx - 32, joy_cy - 32, 64, 64)
        self.joy_up_rect = QRectF(joy_cx - js/2, joy_cy - 28, js, js)
        self.joy_down_rect = QRectF(joy_cx - js/2, joy_cy + 10, js, js)
        self.joy_left_rect = QRectF(joy_cx - 28, joy_cy - js/2, js, js)
        self.joy_right_rect = QRectF(joy_cx + 10, joy_cy - js/2, js, js)
        self.joy_select_rect = QRectF(joy_cx - js/2, joy_cy - js/2, js, js)

        # === BUTTONS ===
        btn_y = led_start_y + (7 - 5) * led_spacing - 17
        self.btn0_rect = QRectF(137, btn_y, 34, 34)
        self.btn1_rect = QRectF(417, btn_y, 34, 34)
        self.reset_rect = QRectF(490, 530, 34, 34)
        self.boot_switch_rect = QRectF(490, 580, 28, 28)

        # === UART ===
        self.uart1_rect = QRectF(490, 380, 24, 36)
        self.uart2_rect = QRectF(490, 420, 24, 36)

        # === GPIO PORT HEADERS ===
        self.port_headers = {}
        self.port_headers['PE_H'] = QRectF(140, 560, 28, 48)
        self.port_headers['PC_L'] = QRectF(140, 620, 28, 48)
        self.port_headers['PB_H'] = QRectF(140, 690, 28, 48)
        self.port_headers['PD_H'] = QRectF(140, 760, 28, 48)
        self.port_headers['PA_L'] = QRectF(420, 420, 28, 48)
        self.port_headers['PA'] = QRectF(420, 560, 28, 48)
        self.port_headers['PE'] = QRectF(420, 620, 28, 48)
        self.port_headers['PB'] = QRectF(420, 690, 28, 48)
        self.port_headers['PD'] = QRectF(420, 760, 28, 48)

        # === CONNECTORS ===
        self.usb_power_rect = QRectF(40, 990, 32, 48)
        self.usb_stlink_rect = QRectF(82, 990, 32, 48)
        self.ext_power_rect = QRectF(130, 995, 28, 38)
        self.sdcard_rect = QRectF(180, 995, 46, 34)
        self.ethernet_rect = QRectF(W - 90, 975, 46, 60)
        self.jtag_rect = QRectF(450, 880, 50, 26)

        # === Crystal ===
        self.crystal_rect = QRectF(260, 750, 20, 10)

        # === Voltage reg & cap ===
        self.vreg_rect = QRectF(130, 940, 30, 18)
        self.ecap_rect = QRectF(160, 930, 16, 22)

        # === SMD ===
        self.smd_ics = [
            QRectF(210, 560, 40, 18), QRectF(330, 560, 36, 16),
            QRectF(210, 740, 30, 14), QRectF(330, 740, 34, 14),
        ]
        self.smd_caps = [
            QRectF(210, 600, 8, 4), QRectF(225, 600, 8, 4),
            QRectF(210, 612, 8, 4), QRectF(225, 612, 8, 4),
            QRectF(345, 600, 8, 4), QRectF(360, 600, 8, 4),
            QRectF(345, 612, 8, 4), QRectF(360, 612, 8, 4),
            QRectF(270, 580, 4, 8), QRectF(290, 580, 4, 8),
            QRectF(310, 580, 4, 8),
        ]

    # --- Coordinate transforms (with rotation) ---
    def _get_effective_size(self):
        """Get board dimensions after rotation."""
        if self._rotation in (90, 270):
            return self.BOARD_H, self.BOARD_W
        return self.BOARD_W, self.BOARD_H

    def _board_to_widget(self, x, y):
        w, h = self.width(), self.height()
        bw, bh = self._get_effective_size()
        scale = min(w / bw, h / bh)
        ox = (w - bw * scale) / 2
        oy = (h - bh * scale) / 2

        if self._rotation == 0:
            wx, wy = x, y
        elif self._rotation == 90:
            wx, wy = self.BOARD_H - y, x
        elif self._rotation == 180:
            wx, wy = self.BOARD_W - x, self.BOARD_H - y
        elif self._rotation == 270:
            wx, wy = y, self.BOARD_W - x
        else:
            wx, wy = x, y

        return ox + wx * scale, oy + wy * scale, scale

    def _widget_to_board(self, wx, wy):
        w, h = self.width(), self.height()

        if self._screen_only:
            # In screen-only mode, map widget coords to TFT screen coords (320x240)
            disp_w, disp_h = 320.0, 240.0
            scale = min(w / disp_w, h / disp_h)
            ox = (w - disp_w * scale) / 2
            oy = (h - disp_h * scale) / 2
            # Map to board coordinates within the tft_screen_rect
            sr = self.tft_screen_rect
            bx = sr.left() + (wx - ox) / scale * sr.width() / disp_w
            by = sr.top() + (wy - oy) / scale * sr.height() / disp_h
            return bx, by

        bw, bh = self._get_effective_size()
        scale = min(w / bw, h / bh)
        ox = (w - bw * scale) / 2
        oy = (h - bh * scale) / 2

        rx = (wx - ox) / scale
        ry = (wy - oy) / scale

        if self._rotation == 0:
            return rx, ry
        elif self._rotation == 90:
            return ry, self.BOARD_H - rx
        elif self._rotation == 180:
            return self.BOARD_W - rx, self.BOARD_H - ry
        elif self._rotation == 270:
            return self.BOARD_W - ry, rx
        return rx, ry

    # --- Paint ---
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)

        w, h = self.width(), self.height()

        if self._screen_only:
            self._paint_screen_only(p, w, h)
            p.end()
            return

        bw, bh = self._get_effective_size()
        scale = min(w / bw, h / bh)
        ox = (w - bw * scale) / 2
        oy = (h - bh * scale) / 2

        p.translate(ox, oy)
        p.scale(scale, scale)

        # Apply rotation
        if self._rotation == 90:
            p.translate(self.BOARD_H, 0)
            p.rotate(90)
        elif self._rotation == 180:
            p.translate(self.BOARD_W, self.BOARD_H)
            p.rotate(180)
        elif self._rotation == 270:
            p.translate(0, self.BOARD_W)
            p.rotate(270)

        # Background
        p.fillRect(QRectF(-50, -50, self.BOARD_W + 100, self.BOARD_H + 100),
                    self._board_bg_color)

        self._draw_main_pcb(p)
        self._draw_tft_module(p)
        self._draw_mcu(p)
        self._draw_connectors(p)
        self._draw_port_headers(p)
        self._draw_smd_components(p)
        self._draw_crystal(p)
        self._draw_leds(p)
        self._draw_potentiometer(p)
        self._draw_buttons(p)
        self._draw_joystick(p)
        self._draw_sdcard(p)
        self._draw_vreg(p)
        self._draw_boot_switch(p)
        self._draw_silkscreen(p)

        p.end()

    def _paint_screen_only(self, p, w, h):
        """Draw only the TFT screen, scaled to fill the widget.
        Maintains the real 320x240 (4:3) aspect ratio."""
        # Use the actual display resolution ratio (320x240 = 4:3)
        disp_w = 320.0
        disp_h = 240.0
        scale = min(w / disp_w, h / disp_h)
        ox = (w - disp_w * scale) / 2
        oy = (h - disp_h * scale) / 2

        # Dark background
        p.fillRect(0, 0, w, h, self._board_bg_color)

        p.translate(ox, oy)
        p.scale(scale, scale)

        # Bezel
        p.setBrush(QBrush(QColor(10, 10, 10)))
        p.setPen(QPen(QColor(30, 30, 30), 2))
        p.drawRect(QRectF(-6, -6, disp_w + 12, disp_h + 12))

        # Screen
        p.setBrush(QBrush(QColor(2, 2, 4)))
        p.setPen(QPen(QColor(15, 15, 20), 1))
        p.drawRect(QRectF(0, 0, disp_w, disp_h))
        p.drawImage(QRectF(0, 0, disp_w, disp_h), self.hw.tft_image)

    def _pcb_color(self, key, fallback):
        """Get PCB color from scheme or use fallback."""
        if self._pcb_colors and key in self._pcb_colors:
            return QColor(self._pcb_colors[key])
        return QColor(*fallback) if isinstance(fallback, tuple) else QColor(fallback)

    def _draw_main_pcb(self, p):
        r = self.pcb_rect
        base = self._pcb_color('pcb_base', (25, 50, 100))
        light = self._pcb_color('pcb_light', (20, 42, 85))
        dark = self._pcb_color('pcb_dark', (18, 38, 78))
        border = self._pcb_color('pcb_border', (40, 70, 130))
        grad = QLinearGradient(r.left(), r.top(), r.right(), r.bottom())
        grad.setColorAt(0.0, base)
        grad.setColorAt(0.3, light)
        grad.setColorAt(0.7, dark)
        grad.setColorAt(1.0, base)
        p.setBrush(QBrush(grad))
        p.setPen(QPen(border, 2))
        path = QPainterPath()
        path.addRoundedRect(r, 8, 8)
        p.drawPath(path)
        for pt in self.pcb_mount_holes:
            grad = QRadialGradient(pt, 8)
            grad.setColorAt(0.0, QColor(130, 130, 130))
            grad.setColorAt(0.5, QColor(80, 80, 80))
            grad.setColorAt(1.0, QColor(40, 40, 40))
            p.setBrush(QBrush(grad))
            p.setPen(QPen(QColor(160, 160, 160), 1.5))
            p.drawEllipse(pt, 8, 8)

    def _draw_tft_module(self, p):
        r = self.tft_module_rect
        tft_base = self._pcb_color('pcb_tft_base', (30, 55, 110))
        tft_light = self._pcb_color('pcb_tft_light', (25, 48, 95))
        border = self._pcb_color('pcb_border', (45, 75, 140))
        grad = QLinearGradient(r.left(), r.top(), r.right(), r.bottom())
        grad.setColorAt(0.0, tft_base)
        grad.setColorAt(0.5, tft_light)
        grad.setColorAt(1.0, tft_base)
        p.setBrush(QBrush(grad))
        p.setPen(QPen(border, 2))
        path = QPainterPath()
        path.addRoundedRect(r, 6, 6)
        p.drawPath(path)
        for pt in self.tft_mount_holes:
            grad = QRadialGradient(pt, 6)
            grad.setColorAt(0.0, QColor(130, 130, 130))
            grad.setColorAt(1.0, QColor(60, 60, 60))
            p.setBrush(QBrush(grad))
            p.setPen(QPen(QColor(150, 150, 150), 1))
            p.drawEllipse(pt, 6, 6)
        screen_border = QRectF(self.tft_screen_rect.adjusted(-6, -6, 6, 6))
        p.setBrush(QBrush(QColor(10, 10, 10)))
        p.setPen(QPen(QColor(30, 30, 30), 1))
        p.drawRect(screen_border)
        p.setBrush(QBrush(QColor(2, 2, 4)))
        p.setPen(QPen(QColor(15, 15, 20), 1))
        p.drawRect(self.tft_screen_rect)
        p.drawImage(self.tft_screen_rect, self.hw.tft_image)
        p.setPen(QPen(QColor(255, 255, 255, 180)))
        p.setFont(QFont("Arial", 7, QFont.Bold))
        p.drawText(QRectF(r.left() + 20, r.bottom() - 22, r.width() - 40, 18),
                   Qt.AlignCenter, "ET-SPI-GLCD-ILI9341    WWW.ETT.CO.TH")

    def _draw_mcu(self, p):
        r = self.mcu_rect
        p.setBrush(QBrush(QColor(22, 22, 22)))
        p.setPen(QPen(QColor(60, 60, 60), 1.5))
        p.drawRoundedRect(r, 3, 3)
        p.setBrush(QBrush(QColor(70, 70, 70)))
        p.setPen(Qt.NoPen)
        p.drawEllipse(QPointF(r.left() + 10, r.top() + 10), 5, 5)
        p.setBrush(QBrush(QColor(185, 185, 185)))
        p.setPen(Qt.NoPen)
        pin_count = 25
        for i in range(pin_count):
            frac = (i + 0.5) / pin_count
            px = r.left() + frac * r.width()
            py = r.top() + frac * r.height()
            p.drawRect(QRectF(px - 1, r.top() - 5, 2, 6))
            p.drawRect(QRectF(px - 1, r.bottom() - 1, 2, 6))
            p.drawRect(QRectF(r.left() - 5, py - 1, 6, 2))
            p.drawRect(QRectF(r.right() - 1, py - 1, 6, 2))
        p.setPen(QPen(QColor(190, 190, 190)))
        f = QFont("Monospace", 7)
        f.setBold(True)
        p.setFont(f)
        p.drawText(r, Qt.AlignCenter, "STM32\nF107VCT6")

    def _draw_connectors(self, p):
        # USB Power (RED)
        r = self.usb_power_rect
        p.setBrush(QBrush(QColor(160, 20, 20)))
        p.setPen(QPen(QColor(200, 50, 50), 1.5))
        p.drawRoundedRect(r, 2, 2)
        inner = QRectF(r.left() + 5, r.top() + 8, r.width() - 10, r.height() - 16)
        p.setBrush(QBrush(QColor(190, 190, 190)))
        p.setPen(Qt.NoPen)
        p.drawRect(inner)
        # USB ST-Link (BLACK)
        r = self.usb_stlink_rect
        p.setBrush(QBrush(QColor(25, 25, 25)))
        p.setPen(QPen(QColor(70, 70, 70), 1.5))
        p.drawRoundedRect(r, 2, 2)
        inner = QRectF(r.left() + 5, r.top() + 8, r.width() - 10, r.height() - 16)
        p.setBrush(QBrush(QColor(170, 170, 170)))
        p.setPen(Qt.NoPen)
        p.drawRect(inner)
        # Barrel jack
        r = self.ext_power_rect
        p.setBrush(QBrush(QColor(30, 30, 30)))
        p.setPen(QPen(QColor(70, 70, 70), 1))
        p.drawRoundedRect(r, 2, 2)
        p.setBrush(QBrush(QColor(200, 180, 0)))
        p.drawEllipse(QPointF(r.center().x(), r.center().y()), 4, 4)
        # Ethernet
        r = self.ethernet_rect
        p.setBrush(QBrush(QColor(180, 180, 180)))
        p.setPen(QPen(QColor(120, 120, 120), 2))
        p.drawRoundedRect(r, 2, 2)
        p.setBrush(QBrush(QColor(20, 20, 20)))
        p.drawRect(QRectF(r.left() + 6, r.top() + 4, r.width() - 12, 20))
        p.setBrush(QBrush(QColor(0, 50, 0)))
        p.setPen(Qt.NoPen)
        p.drawEllipse(QPointF(r.left() + 10, r.bottom() - 8), 3, 3)
        p.setBrush(QBrush(QColor(50, 50, 0)))
        p.drawEllipse(QPointF(r.right() - 10, r.bottom() - 8), 3, 3)
        # JTAG
        r = self.jtag_rect
        p.setBrush(QBrush(QColor(20, 20, 20)))
        p.setPen(QPen(QColor(60, 60, 60), 1))
        p.drawRect(r)
        p.setBrush(QBrush(QColor(200, 180, 0)))
        p.setPen(Qt.NoPen)
        for row in range(2):
            for col in range(10):
                px = r.left() + 3 + col * 4.5
                py = r.top() + 4 + row * 10
                p.drawRect(QRectF(px, py, 2.5, 2.5))
        # UARTs
        for ur in [self.uart1_rect, self.uart2_rect]:
            p.setBrush(QBrush(QColor(20, 20, 20)))
            p.setPen(QPen(QColor(60, 60, 60), 1))
            p.drawRect(ur)
            p.setBrush(QBrush(QColor(200, 180, 0)))
            p.setPen(Qt.NoPen)
            for row in range(3):
                for col in range(2):
                    px = ur.left() + 4 + col * 10
                    py = ur.top() + 5 + row * 10
                    p.drawRect(QRectF(px, py, 4, 3))

    def _draw_port_headers(self, p):
        for name, r in self.port_headers.items():
            p.setBrush(QBrush(QColor(15, 15, 15)))
            p.setPen(QPen(QColor(50, 50, 50), 1))
            p.drawRect(r)
            p.setBrush(QBrush(QColor(200, 180, 0)))
            p.setPen(Qt.NoPen)
            for row in range(5):
                for col in range(2):
                    px = r.left() + 4 + col * 11
                    py = r.top() + 4 + row * 8.5
                    p.drawRect(QRectF(px, py, 5, 5))
            p.setPen(QPen(QColor(255, 255, 255, 160)))
            p.setFont(QFont("Monospace", 5))
            p.drawText(QRectF(r.left() - 4, r.top() - 12, r.width() + 8, 11),
                       Qt.AlignCenter, name)

    def _draw_smd_components(self, p):
        for r in self.smd_ics:
            p.setBrush(QBrush(QColor(20, 20, 20)))
            p.setPen(QPen(QColor(45, 45, 45), 0.8))
            p.drawRect(r)
            p.setBrush(QBrush(QColor(45, 45, 45)))
            p.setPen(Qt.NoPen)
            p.drawEllipse(QPointF(r.left() + 3, r.top() + 3), 1.5, 1.5)
        for r in self.smd_caps:
            p.setBrush(QBrush(QColor(40, 32, 28)))
            p.setPen(QPen(QColor(60, 55, 50), 0.5))
            p.drawRect(r)

    def _draw_crystal(self, p):
        r = self.crystal_rect
        p.setBrush(QBrush(QColor(190, 190, 190)))
        p.setPen(QPen(QColor(130, 130, 130), 1))
        p.drawRoundedRect(r, 2, 2)

    def _draw_leds(self, p):
        for i, r in enumerate(self.led_rects):
            cx, cy = r.center().x(), r.center().y()
            is_on = self.hw.P1[i]
            if is_on:
                glow = QRadialGradient(cx, cy, 14)
                glow.setColorAt(0.0, QColor(0, 255, 0, 90))
                glow.setColorAt(1.0, QColor(0, 255, 0, 0))
                p.setBrush(QBrush(glow))
                p.setPen(Qt.NoPen)
                p.drawEllipse(QPointF(cx, cy), 14, 14)
                grad = QRadialGradient(cx - 1, cy - 1, 8)
                grad.setColorAt(0.0, QColor(150, 255, 150))
                grad.setColorAt(0.5, QColor(0, 220, 0))
                grad.setColorAt(1.0, QColor(0, 160, 0))
            else:
                grad = QRadialGradient(cx - 1, cy - 1, 8)
                grad.setColorAt(0.0, QColor(20, 50, 20))
                grad.setColorAt(1.0, QColor(10, 30, 10))
            p.setBrush(QBrush(grad))
            p.setPen(QPen(QColor(60, 80, 60), 0.8))
            p.drawEllipse(QPointF(cx, cy), 6, 6)
        p.setPen(QPen(QColor(255, 255, 255, 130)))
        p.setFont(QFont("Monospace", 5))
        for i, r in enumerate(self.led_rects):
            p.drawText(QRectF(r.right() + 3, r.top(), 20, 14),
                       Qt.AlignVCenter | Qt.AlignLeft, f"L{i}")

    def _draw_potentiometer(self, p):
        cx = self.pot_center.x()
        cy = self.pot_center.y()
        radius = 22
        p.setBrush(QBrush(QColor(50, 90, 170)))
        p.setPen(QPen(QColor(70, 110, 190), 1.5))
        p.drawRoundedRect(self.pot_rect, 3, 3)
        grad = QRadialGradient(cx - 2, cy - 2, radius)
        grad.setColorAt(0.0, QColor(200, 200, 210))
        grad.setColorAt(0.4, QColor(160, 160, 170))
        grad.setColorAt(0.8, QColor(120, 120, 130))
        grad.setColorAt(1.0, QColor(90, 90, 100))
        p.setBrush(QBrush(grad))
        p.setPen(QPen(QColor(80, 80, 90), 1))
        p.drawEllipse(QPointF(cx, cy), radius - 4, radius - 4)
        angle_rad = math.radians(self.hw.pot_angle - 135)
        ix = cx + math.cos(angle_rad) * (radius - 8)
        iy = cy + math.sin(angle_rad) * (radius - 8)
        p.setPen(QPen(QColor(40, 40, 40), 2))
        p.drawLine(QPointF(cx, cy), QPointF(ix, iy))

    def _draw_buttons(self, p):
        reset_pressed = (self._pressed_button == 'reset')
        buttons = [
            (self.btn0_rect, "BTN0 (PA0)", self.hw.button0),
            (self.btn1_rect, "BTN1 (PC13)", self.hw.button1),
            (self.reset_rect, "RESET", reset_pressed),
        ]
        for r, label, pressed in buttons:
            if pressed:
                p.setBrush(QBrush(QColor(55, 55, 55)))
            else:
                p.setBrush(QBrush(QColor(25, 25, 25)))
            p.setPen(QPen(QColor(60, 60, 60), 1.2))
            p.drawRoundedRect(r, 3, 3)
            cap = r.adjusted(4, 4, -4, -4)
            cap_color = QColor(120, 120, 120) if pressed else QColor(75, 75, 75)
            p.setBrush(QBrush(cap_color))
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(cap, 2, 2)
            p.setPen(QPen(QColor(255, 255, 255, 150)))
            p.setFont(QFont("Monospace", 4))
            p.drawText(QRectF(r.left() - 10, r.top() - 14, r.width() + 20, 12),
                       Qt.AlignCenter, label)

    def _draw_joystick(self, p):
        r = self.joy_rect
        p.setBrush(QBrush(QColor(30, 30, 30)))
        p.setPen(QPen(QColor(55, 55, 55), 1.5))
        p.drawEllipse(r)
        dirs = [
            (self.joy_up_rect, self.hw.joy_up),
            (self.joy_down_rect, self.hw.joy_down),
            (self.joy_left_rect, self.hw.joy_left),
            (self.joy_right_rect, self.hw.joy_right),
            (self.joy_select_rect, self.hw.joy_select),
        ]
        for dr, pressed in dirs:
            if pressed:
                p.setBrush(QBrush(QColor(100, 100, 110, 120)))
                p.setPen(Qt.NoPen)
                p.drawEllipse(dr)
        cx, cy = r.center().x(), r.center().y()
        grad = QRadialGradient(cx - 1, cy - 1, 12)
        grad.setColorAt(0.0, QColor(80, 80, 85))
        grad.setColorAt(1.0, QColor(40, 40, 45))
        p.setBrush(QBrush(grad))
        p.setPen(QPen(QColor(65, 65, 70), 1))
        p.drawEllipse(QPointF(cx, cy), 10, 10)
        p.setPen(QPen(QColor(255, 255, 255, 120)))
        p.setFont(QFont("Monospace", 4))
        p.drawText(QRectF(r.left() - 10, r.bottom() + 3, r.width() + 20, 10),
                   Qt.AlignCenter, "JOY (PD11-15)")

    def _draw_sdcard(self, p):
        r = self.sdcard_rect
        p.setBrush(QBrush(QColor(45, 45, 50)))
        p.setPen(QPen(QColor(80, 80, 85), 1))
        p.drawRoundedRect(r, 2, 2)
        p.setBrush(QBrush(QColor(15, 15, 15)))
        p.drawRect(QRectF(r.left() + 4, r.top() + 2, r.width() - 8, 6))

    def _draw_vreg(self, p):
        r = self.vreg_rect
        p.setBrush(QBrush(QColor(20, 20, 20)))
        p.setPen(QPen(QColor(50, 50, 50), 1))
        p.drawRect(r)
        p.setBrush(QBrush(QColor(160, 160, 160)))
        p.drawRect(QRectF(r.left(), r.top() - 3, r.width(), 4))
        r = self.ecap_rect
        cx, cy = r.center().x(), r.center().y()
        rad = r.width() / 2
        grad = QRadialGradient(cx - 1, cy, rad)
        grad.setColorAt(0.0, QColor(30, 30, 30))
        grad.setColorAt(0.8, QColor(15, 15, 15))
        grad.setColorAt(1.0, QColor(50, 50, 50))
        p.setBrush(QBrush(grad))
        p.setPen(QPen(QColor(60, 60, 60), 1))
        p.drawEllipse(QPointF(cx, cy), rad, rad)

    def _draw_boot_switch(self, p):
        r = self.boot_switch_rect
        p.setBrush(QBrush(QColor(25, 25, 25)))
        p.setPen(QPen(QColor(55, 55, 55), 1))
        p.drawRoundedRect(r, 2, 2)
        p.setBrush(QBrush(QColor(150, 150, 150)))
        p.drawRect(QRectF(r.left() + 3, r.bottom() - 12, r.width() - 6, 8))
        p.setPen(QPen(QColor(255, 255, 255, 120)))
        p.setFont(QFont("Monospace", 4))
        p.drawText(QRectF(r.left() - 5, r.bottom() + 2, r.width() + 10, 10),
                   Qt.AlignCenter, "BOOT")

    def _draw_silkscreen(self, p):
        p.setFont(QFont("Monospace", 4))
        p.setPen(QPen(QColor(255, 255, 255, 120)))

    # --- Mouse interaction ---
    def _hit_rect(self, bx, by, rect):
        return rect.contains(QPointF(bx, by))

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        bx, by = self._widget_to_board(event.x(), event.y())

        if not self._screen_only:
            if self._hit_rect(bx, by, self.btn0_rect):
                self._pressed_button = 0
                self.button_pressed.emit(0)
                self.update()
                return
            if self._hit_rect(bx, by, self.btn1_rect):
                self._pressed_button = 1
                self.button_pressed.emit(1)
                self.update()
                return
            if self._hit_rect(bx, by, self.reset_rect):
                self._pressed_button = 'reset'
                self.reset_clicked.emit()
                self.update()
                return
            for dr, name in [(self.joy_up_rect, 'up'), (self.joy_down_rect, 'down'),
                             (self.joy_left_rect, 'left'), (self.joy_right_rect, 'right'),
                             (self.joy_select_rect, 'select')]:
                if self._hit_rect(bx, by, dr):
                    self._pressed_joy = name
                    self.joy_pressed.emit(name)
                    self.update()
                    return
            dx = bx - self.pot_center.x()
            dy = by - self.pot_center.y()
            if math.sqrt(dx*dx + dy*dy) <= 28:
                self._dragging_pot = True
                self._update_pot_angle(bx, by)
                return

        # TFT touch (works in both modes)
        if self.tft_screen_rect.contains(QPointF(bx, by)):
            self._pressing_tft = True
            tx = int((bx - self.tft_screen_rect.left()) / self.tft_screen_rect.width() * 320)
            ty = int((by - self.tft_screen_rect.top()) / self.tft_screen_rect.height() * 240)
            self.tft_touched.emit(max(0, min(319, tx)), max(0, min(239, ty)))

    def mouseMoveEvent(self, event):
        bx, by = self._widget_to_board(event.x(), event.y())
        if self._dragging_pot:
            self._update_pot_angle(bx, by)
        if self._pressing_tft and self.tft_screen_rect.contains(QPointF(bx, by)):
            tx = int((bx - self.tft_screen_rect.left()) / self.tft_screen_rect.width() * 320)
            ty = int((by - self.tft_screen_rect.top()) / self.tft_screen_rect.height() * 240)
            self.tft_touched.emit(max(0, min(319, tx)), max(0, min(239, ty)))

    def mouseReleaseEvent(self, event):
        if self._pressed_button is not None:
            if self._pressed_button in (0, 1):
                self.button_released.emit(self._pressed_button)
            self._pressed_button = None
            self.update()
        if self._pressed_joy is not None:
            self.joy_released.emit(self._pressed_joy)
            self._pressed_joy = None
            self.update()
        self._dragging_pot = False
        if self._pressing_tft:
            self._pressing_tft = False
            self.tft_released.emit()

    def _update_pot_angle(self, bx, by):
        dx = bx - self.pot_center.x()
        dy = by - self.pot_center.y()
        angle = math.degrees(math.atan2(dy, dx)) + 135
        if angle < 0:
            angle += 360
        if angle > 360:
            angle -= 360
        angle = max(0, min(270, angle))
        self.pot_changed.emit(angle)

    def keyPressEvent(self, event):
        k = event.key()
        if k == Qt.Key_Up: self.joy_pressed.emit('up')
        elif k == Qt.Key_Down: self.joy_pressed.emit('down')
        elif k == Qt.Key_Left: self.joy_pressed.emit('left')
        elif k == Qt.Key_Right: self.joy_pressed.emit('right')
        elif k == Qt.Key_Return: self.joy_pressed.emit('select')
        elif k == Qt.Key_Space: self.button_pressed.emit(0)
        elif k == Qt.Key_B: self.button_pressed.emit(1)

    def keyReleaseEvent(self, event):
        k = event.key()
        if k == Qt.Key_Up: self.joy_released.emit('up')
        elif k == Qt.Key_Down: self.joy_released.emit('down')
        elif k == Qt.Key_Left: self.joy_released.emit('left')
        elif k == Qt.Key_Right: self.joy_released.emit('right')
        elif k == Qt.Key_Return: self.joy_released.emit('select')
        elif k == Qt.Key_Space: self.button_released.emit(0)
        elif k == Qt.Key_B: self.button_released.emit(1)
