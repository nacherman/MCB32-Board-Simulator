"""
@file      port_monitor.py
@project   MCB32 Simulator
@author    Nils Achermann
@date      2026-04-05
@license   Apache License 2.0

@brief     Side panel showing real-time port states, buttons, joystick, ADC.

Displays P0/P1 bit fields, button states, joystick direction, and pot/ADC value.
Styled via set_scheme() to match the active color scheme.

@dependencies
- PyQt5 Base Modules
- .color_schemes
"""

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QGroupBox, QGridLayout
)
from PyQt5.QtCore import Qt

from .color_schemes import SCHEMES, DEFAULT_SCHEME


class PortMonitorWidget(QWidget):
    def __init__(self, hw_state, parent=None):
        super().__init__(parent)
        self.hw = hw_state
        self._scheme = None
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(8)
        layout.addWidget(self._make_port_group("P0 (Input - PC0..7)", 'p0'))
        layout.addWidget(self._make_port_group("P1 (Output - PE8..15)", 'p1'))

        btn_group = QGroupBox("Buttons & Joystick")
        self._btn_group = btn_group
        btn_layout = QGridLayout(btn_group)
        self.pa0_label = QLabel("BTN0 (PA0): 0")
        self.pc13_label = QLabel("BTN1 (PC13): 0")
        self.joy_label = QLabel("JOY: -----")
        self._info_labels = [self.pa0_label, self.pc13_label, self.joy_label]
        btn_layout.addWidget(self.pa0_label, 0, 0)
        btn_layout.addWidget(self.pc13_label, 0, 1)
        btn_layout.addWidget(self.joy_label, 1, 0, 1, 2)
        layout.addWidget(btn_group)

        self.adc_label = QLabel("ADC (POT): 0 (0x00) | 0.00V")
        layout.addWidget(self.adc_label)
        layout.addStretch()

    def set_scheme(self, scheme):
        """Apply color scheme."""
        self._scheme = scheme
        s = scheme
        groupbox_style = f"""
            QGroupBox {{
                color: {s['groupbox_title']};
                font-size: 13px;
                font-weight: bold;
                border: 1px solid {s['input_border']};
                border-radius: 4px;
                margin-top: 14px;
                padding-top: 14px;
            }}
            QGroupBox::title {{
                subcontrol-origin: margin;
                subcontrol-position: top left;
                left: 8px;
                padding: 0 4px;
                background: {s['panel_bg']};
            }}
        """
        for group in [self._p0_group, self._p1_group, self._btn_group]:
            group.setStyleSheet(groupbox_style)
        for lbl in self._info_labels:
            lbl.setStyleSheet(f"font-family:monospace;font-size:13px;color:{s['text_secondary']};")
        self.adc_label.setStyleSheet(
            f"font-family:monospace;font-size:13px;color:{s['accent']};")
        self.update_display()

    def _make_port_group(self, title, port_id):
        group = QGroupBox(title)
        setattr(self, f'_{port_id}_group', group)
        layout = QVBoxLayout(group)
        layout.setContentsMargins(6, 8, 6, 6)
        layout.setSpacing(2)

        bit_layout = QHBoxLayout()
        bit_layout.setSpacing(2)
        labels = []
        for i in range(7, -1, -1):
            lbl = QLabel("0")
            lbl.setAlignment(Qt.AlignCenter)
            lbl.setFixedSize(28, 22)
            bit_layout.addWidget(lbl)
            labels.append((i, lbl))
        layout.addLayout(bit_layout)

        num_layout = QHBoxLayout()
        num_layout.setSpacing(2)
        for i in range(7, -1, -1):
            n = QLabel(str(i))
            n.setAlignment(Qt.AlignCenter)
            n.setFixedWidth(28)
            num_layout.addWidget(n)
            setattr(self, f'_{port_id}_num_{i}', n)
        layout.addLayout(num_layout)

        hex_label = QLabel("0x00 (0)")
        layout.addWidget(hex_label)

        setattr(self, f'{port_id}_labels', labels)
        setattr(self, f'{port_id}_hex', hex_label)
        return group

    def update_display(self):
        s = self._scheme or SCHEMES[DEFAULT_SCHEME]

        # P0 display = OR of user-input (hw.P0) and sim readback (hw.P0_display)
        p0v = 0
        for bit_idx, lbl in self.p0_labels:
            val = self.hw.P0[bit_idx] | self.hw.P0_display[bit_idx]
            p0v |= (val << bit_idx)
            lbl.setText(str(val))
            if val:
                lbl.setStyleSheet(
                    f"background:{s['bit_active_bg']};border:1px solid {s['bit_active_border']};"
                    f"color:{s['bit_active_text']};font-family:monospace;font-size:12px;")
            else:
                lbl.setStyleSheet(
                    f"background:{s['bit_inactive_bg']};border:1px solid {s['bit_inactive_border']};"
                    f"color:{s['bit_inactive_text']};font-family:monospace;font-size:12px;")
        self.p0_hex.setText(f"0x{p0v:02X} ({p0v})")
        self.p0_hex.setStyleSheet(
            f"font-family:monospace;font-size:11px;color:{s['text_muted']};")

        p1v = self.hw.P1_byte
        for bit_idx, lbl in self.p1_labels:
            val = self.hw.P1[bit_idx]
            lbl.setText(str(val))
            if val:
                lbl.setStyleSheet(
                    f"background:{s['bit_active_bg']};border:1px solid {s['bit_active_border']};"
                    f"color:{s['bit_active_text']};font-family:monospace;font-size:12px;")
            else:
                lbl.setStyleSheet(
                    f"background:{s['bit_inactive_bg']};border:1px solid {s['bit_inactive_border']};"
                    f"color:{s['bit_inactive_text']};font-family:monospace;font-size:12px;")
        self.p1_hex.setText(f"0x{p1v:02X} ({p1v})")
        self.p1_hex.setStyleSheet(
            f"font-family:monospace;font-size:11px;color:{s['text_muted']};")

        self.pa0_label.setText(f"BTN0 (PA0): {self.hw.button0}")
        self.pc13_label.setText(f"BTN1 (PC13): {self.hw.button1}")

        dirs = []
        if self.hw.joy_up: dirs.append('U')
        if self.hw.joy_down: dirs.append('D')
        if self.hw.joy_left: dirs.append('L')
        if self.hw.joy_right: dirs.append('R')
        if self.hw.joy_select: dirs.append('S')
        self.joy_label.setText(f"JOY: {' '.join(dirs) if dirs else '-----'}")

        voltage = self.hw.pot_value / 255 * 3.3
        self.adc_label.setText(
            f"ADC (POT): {self.hw.pot_value} (0x{self.hw.pot_value:02X}) | {voltage:.2f}V")
