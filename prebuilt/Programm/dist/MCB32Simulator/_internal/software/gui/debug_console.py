"""
@file      debug_console.py
@project   MCB32 Simulator
@author    Nils Achermann
@date      2026-04-05
@license   Apache License 2.0

@brief     Debug Console Widget for MCB32 Board Simulator.

Enhanced console with category filters, color-coded levels, search, and export.

@dependencies
- PyQt5 Base Modules
"""

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTextEdit, QCheckBox,
    QPushButton, QLineEdit, QLabel, QFileDialog, QFrame, QGridLayout
)
from PyQt5.QtCore import Qt, pyqtSignal, pyqtSlot


CATEGORIES = ['GPIO', 'SPI', 'ADC', 'Timer', 'Memory', 'Build', 'System']


class DebugConsole(QWidget):
    """Enhanced console with filtering, search, and export."""
    append_requested = pyqtSignal(str, str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._scheme = None
        self._messages = []
        self._filters = {cat: True for cat in CATEGORIES}
        self._search_text = ""
        self._auto_scroll = True
        self._setup_ui()
        self.append_requested.connect(self._append_from_signal, Qt.QueuedConnection)

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(4)

        # Top bar: search + buttons
        top_bar = QHBoxLayout()
        top_bar.setSpacing(4)

        self._search_input = QLineEdit()
        self._search_input.setPlaceholderText("Search...")
        self._search_input.setFixedHeight(24)
        self._search_input.textChanged.connect(self._on_search_changed)
        top_bar.addWidget(self._search_input)

        clear_btn = QPushButton("Clear")
        clear_btn.setFixedSize(50, 24)
        clear_btn.clicked.connect(self.clear)
        top_bar.addWidget(clear_btn)

        export_btn = QPushButton("Export")
        export_btn.setFixedSize(50, 24)
        export_btn.clicked.connect(self._export_log)
        top_bar.addWidget(export_btn)

        layout.addLayout(top_bar)

        # Filter row: label + checkboxes in a grid (2 rows if needed)
        filter_frame = QFrame()
        filter_frame.setFrameShape(QFrame.StyledPanel)
        filter_frame.setObjectName("filter_frame")
        filter_grid = QGridLayout(filter_frame)
        filter_grid.setContentsMargins(6, 4, 6, 4)
        filter_grid.setSpacing(6)

        lbl = QLabel("Filter:")
        lbl.setStyleSheet("font-size: 12px; font-weight: bold;")
        filter_grid.addWidget(lbl, 0, 0)

        self._filter_checks = {}
        col = 1
        row = 0
        for cat in CATEGORIES:
            cb = QCheckBox(cat)
            cb.setChecked(True)
            cb.setStyleSheet("font-size: 12px;")
            cb.stateChanged.connect(lambda state, c=cat: self._on_filter_changed(c, state))
            filter_grid.addWidget(cb, row, col)
            self._filter_checks[cat] = cb
            col += 1
            if col > 4:  # Wrap to next row after 4 checkboxes
                col = 1
                row += 1

        layout.addWidget(filter_frame)

        # Console text area
        self._console = QTextEdit()
        self._console.setReadOnly(True)
        layout.addWidget(self._console)

    def set_scheme(self, scheme):
        self._scheme = scheme
        s = scheme
        self._console.setStyleSheet(f"""
            QTextEdit {{ background: {s['console_bg']}; border: 1px solid {s['console_border']};
                        color: {s['console_text']}; font-family: monospace; font-size: 13px;
                        padding: 4px; }}
        """)
        self._search_input.setStyleSheet(f"""
            QLineEdit {{ background: {s['input_bg']}; border: 1px solid {s['input_border']};
                        color: {s['input_text']}; font-size: 12px; padding: 2px 6px;
                        border-radius: 3px; }}
        """)
        filter_frame = self.findChild(QFrame, "filter_frame")
        if filter_frame:
            filter_frame.setStyleSheet(f"""
                QFrame#filter_frame {{ background: {s['input_bg']}; border: 1px solid {s['input_border']};
                                       border-radius: 3px; }}
            """)
        for cb in self._filter_checks.values():
            cb.setStyleSheet(f"font-size: 12px; color: {s['text_secondary']};")
        self.setStyleSheet(f"""
            QLabel {{ color: {s['text_muted']}; font-size: 12px; }}
            QPushButton {{ background: {s['button_bg']}; color: {s['button_text']};
                          border: 1px solid {s['button_border']}; border-radius: 3px;
                          font-size: 12px; }}
            QPushButton:hover {{ background: {s['button_hover_bg']}; color: {s['button_hover_text']}; }}
        """)

    def log(self, msg, level="", category="System"):
        self.append_requested.emit(msg, level, category)

    @pyqtSlot(str, str, str)
    def _append_from_signal(self, msg, level, category):
        self._messages.append((msg, level, category))
        if self._should_show(msg, category):
            self._append_html(msg, level, category)

    def _get_color(self, level):
        if self._scheme:
            color_map = {
                "info": self._scheme['log_info'],
                "error": self._scheme['log_error'],
                "warn": self._scheme['log_warn'],
                "debug": self._scheme.get('text_muted', '#888'),
                "": self._scheme['log_default'],
            }
        else:
            color_map = {"info": "#4cc9f0", "error": "#ff4444", "warn": "#ffff00", "": "#00ff00"}
        return color_map.get(level, color_map.get("", "#00ff00"))

    def _append_html(self, msg, level, category):
        color = self._get_color(level)
        prefix = f"[{category}] " if category and category != "System" else ""
        self._console.append(
            f'<span style="color:{color}">{prefix}{msg}</span>')
        if self._auto_scroll:
            sb = self._console.verticalScrollBar()
            sb.setValue(sb.maximum())

    def _should_show(self, msg, category):
        if not self._filters.get(category, True):
            return False
        if self._search_text and self._search_text.lower() not in msg.lower():
            return False
        return True

    def _refresh_display(self):
        self._console.clear()
        for msg, level, category in self._messages:
            if self._should_show(msg, category):
                self._append_html(msg, level, category)

    def _on_filter_changed(self, category, state):
        self._filters[category] = bool(state)
        self._refresh_display()

    def _on_search_changed(self, text):
        self._search_text = text
        self._refresh_display()

    def clear(self):
        self._messages.clear()
        self._console.clear()

    def _export_log(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Export Console Log", "console_log.txt",
            "Text Files (*.txt);;All Files (*)")
        if path:
            with open(path, 'w') as f:
                for msg, level, category in self._messages:
                    f.write(f"[{category}] {msg}\n")
