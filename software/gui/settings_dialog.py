"""
@file      settings_dialog.py
@project   MCB32 Simulator
@author    Nils Achermann
@date      2026-04-05
@license   Apache License 2.0

@brief     Settings Dialog for MCB32 Board Simulator.

Color scheme picker, board rotation, and configuration persistence.

@dependencies
- json, os
- PyQt5 Base Modules
- .color_schemes
"""

import json
import os
import sys

from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QGridLayout,
    QPushButton, QGroupBox, QComboBox, QFrame, QWidget,
    QLineEdit, QFileDialog
)
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QColor, QPainter, QFont

from .color_schemes import SCHEMES, SCHEME_NAMES, DEFAULT_SCHEME

# Import centralized config manager
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config_manager import load_config, save_config, get_config_file_path, CONFIG_FILE


class SchemePreviewWidget(QFrame):
    """Small color swatch previewing a scheme's main colors."""
    clicked = pyqtSignal(str)

    def __init__(self, scheme_name, parent=None):
        super().__init__(parent)
        self.scheme_name = scheme_name
        self.scheme = SCHEMES[scheme_name]
        self.selected = False
        self.setFixedSize(120, 80)
        self.setCursor(Qt.PointingHandCursor)

    def set_selected(self, selected):
        self.selected = selected
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        s = self.scheme

        # Border
        if self.selected:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(s['accent']))
            p.drawRoundedRect(0, 0, 120, 80, 6, 6)
            inner = 3
        else:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor('#555555'))
            p.drawRoundedRect(0, 0, 120, 80, 6, 6)
            inner = 1

        # Background swatch
        p.setBrush(QColor(s['window_bg']))
        p.drawRoundedRect(inner, inner, 120 - 2*inner, 80 - 2*inner, 4, 4)

        # Toolbar strip
        p.setBrush(QColor(s['toolbar_bg']))
        p.drawRect(inner + 2, inner + 2, 116 - 2*inner, 14)

        # Panel area
        p.setBrush(QColor(s['panel_bg']))
        p.drawRect(80, 20, 36, 36)

        # Accent dot
        p.setBrush(QColor(s['accent']))
        p.drawEllipse(20, 28, 12, 12)

        # Console area
        p.setBrush(QColor(s['console_bg']))
        p.drawRect(inner + 2, 58, 116 - 2*inner, 18)

        # Text
        p.setPen(QColor(s['text_primary']))
        p.setFont(QFont("Arial", 7))
        p.drawText(36, 37, s['name'])

        p.end()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit(self.scheme_name)


class SettingsDialog(QDialog):
    """Settings dialog with color scheme picker and board rotation."""

    scheme_changed = pyqtSignal(str)
    rotation_changed = pyqtSignal(int)
    keil_path_changed = pyqtSignal(str)

    def __init__(self, current_config, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.setMinimumSize(520, 520)
        self.config = dict(current_config)
        self._selected_scheme = self.config.get('color_scheme', DEFAULT_SCHEME)
        self._selected_rotation = self.config.get('board_rotation', 0)
        self._selected_keil_path = self.config.get('keil_path', '')
        self._setup_ui()
        self._apply_dialog_style()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        # --- Color Scheme Section ---
        scheme_group = QGroupBox("Color Scheme")
        scheme_layout = QGridLayout(scheme_group)
        scheme_layout.setSpacing(8)

        self._preview_widgets = {}
        row, col = 0, 0
        for name in SCHEME_NAMES:
            pw = SchemePreviewWidget(name)
            pw.clicked.connect(self._on_scheme_clicked)
            pw.set_selected(name == self._selected_scheme)
            scheme_layout.addWidget(pw, row, col)
            self._preview_widgets[name] = pw
            col += 1
            if col >= 4:
                col = 0
                row += 1

        layout.addWidget(scheme_group)

        # --- Board Rotation Section ---
        rot_group = QGroupBox("Board Rotation")
        rot_layout = QHBoxLayout(rot_group)
        rot_layout.addWidget(QLabel("Rotation:"))
        self.rot_combo = QComboBox()
        self.rot_combo.addItems(["0 (Default)", "90", "180", "270"])
        rot_map = {0: 0, 90: 1, 180: 2, 270: 3}
        self.rot_combo.setCurrentIndex(rot_map.get(self._selected_rotation, 0))
        self.rot_combo.currentIndexChanged.connect(self._on_rotation_changed)
        rot_layout.addWidget(self.rot_combo)
        rot_layout.addStretch()
        layout.addWidget(rot_group)

        # --- Keil Installation Path Section ---
        keil_group = QGroupBox("Keil MDK Installation")
        keil_layout = QVBoxLayout(keil_group)
        
        help_label = QLabel("Custom Keil installation path (leave empty to use auto-detection):")
        help_label.setWordWrap(True)
        keil_layout.addWidget(help_label)
        
        path_layout = QHBoxLayout()
        self.keil_path_edit = QLineEdit()
        self.keil_path_edit.setText(self._selected_keil_path)
        self.keil_path_edit.setPlaceholderText("e.g., C:\\Keil_v5 or C:\\Program Files\\Keil_v5")
        self.keil_path_edit.textChanged.connect(self._on_keil_path_changed)
        path_layout.addWidget(self.keil_path_edit)
        
        browse_btn = QPushButton("Browse...")
        browse_btn.clicked.connect(self._browse_keil_path)
        browse_btn.setFixedWidth(100)
        path_layout.addWidget(browse_btn)
        
        keil_layout.addLayout(path_layout)
        layout.addWidget(keil_group)

        # --- About Section ---
        about_group = QGroupBox("About")
        about_layout = QVBoxLayout(about_group)
        about_layout.setSpacing(4)

        dev_label = QLabel("developed by Nils Achermann")
        dev_label.setAlignment(Qt.AlignCenter)
        font = QFont()
        font.setPointSize(11)
        font.setBold(True)
        dev_label.setFont(font)
        about_layout.addWidget(dev_label)

        fuel_label = QLabel("fueled by mate")
        fuel_label.setAlignment(Qt.AlignCenter)
        fuel_label.setFont(QFont("Arial", 9))
        about_layout.addWidget(fuel_label)

        layout.addWidget(about_group)

        # --- Buttons ---
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()

        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(cancel_btn)

        apply_btn = QPushButton("Apply")
        apply_btn.clicked.connect(self._on_apply)
        btn_layout.addWidget(apply_btn)

        layout.addLayout(btn_layout)

    def _apply_dialog_style(self):
        s = SCHEMES.get(self._selected_scheme, SCHEMES[DEFAULT_SCHEME])
        self.setStyleSheet(f"""
            QDialog {{ background: {s['window_bg']}; color: {s['text_primary']}; }}
            QGroupBox {{ color: {s['groupbox_title']}; font-size: 12px; font-weight: bold;
                         border: 1px solid {s['input_border']}; border-radius: 4px;
                         margin-top: 8px; padding-top: 16px; }}
            QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0 4px; }}
            QLabel {{ color: {s['text_primary']}; font-size: 11px; }}
            QComboBox {{ background: {s['input_bg']}; color: {s['input_text']};
                        border: 1px solid {s['input_border']}; padding: 4px 8px;
                        border-radius: 3px; font-size: 11px; }}
            QComboBox::drop-down {{ border: none; }}
            QComboBox QAbstractItemView {{ background: {s['input_bg']}; color: {s['input_text']};
                                          selection-background-color: {s['accent']}; }}
            QLineEdit {{ background: {s['input_bg']}; color: {s['input_text']};
                        border: 1px solid {s['input_border']}; padding: 4px 8px;
                        border-radius: 3px; font-size: 11px; }}
            QPushButton {{ background: {s['button_bg']}; color: {s['button_text']};
                          border: 1px solid {s['button_border']}; padding: 6px 18px;
                          border-radius: 4px; font-size: 11px; }}
            QPushButton:hover {{ background: {s['button_hover_bg']}; color: {s['button_hover_text']}; }}
        """)

    def _on_scheme_clicked(self, name):
        self._selected_scheme = name
        for sname, pw in self._preview_widgets.items():
            pw.set_selected(sname == name)
        self._apply_dialog_style()

    def _on_rotation_changed(self, index):
        rot_values = [0, 90, 180, 270]
        self._selected_rotation = rot_values[index]

    def _on_keil_path_changed(self, text):
        self._selected_keil_path = text.strip()

    def _browse_keil_path(self):
        directory = QFileDialog.getExistingDirectory(
            self,
            "Select Keil MDK Installation Directory",
            self._selected_keil_path or "C:\\",
            QFileDialog.ShowDirsOnly | QFileDialog.DontResolveSymlinks
        )
        if directory:
            self.keil_path_edit.setText(directory)
            self._selected_keil_path = directory

    def _on_apply(self):
        self.config['color_scheme'] = self._selected_scheme
        self.config['board_rotation'] = self._selected_rotation
        self.config['keil_path'] = self._selected_keil_path
        save_config(self.config)
        self.scheme_changed.emit(self._selected_scheme)
        self.rotation_changed.emit(self._selected_rotation)
        self.keil_path_changed.emit(self._selected_keil_path)
        self.accept()

    def get_config(self):
        return self.config
