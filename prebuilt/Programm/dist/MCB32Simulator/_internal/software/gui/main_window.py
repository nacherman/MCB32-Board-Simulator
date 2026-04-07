"""
@file      main_window.py
@project   MCB32 Simulator
@author    Nils Achermann
@date      2026-04-05
@license   Apache License 2.0

@brief     MCB32Simulator main window.

Setup and color scheme management. Assembles the board widget, port monitor,
console, and project panel. Inherits all actions/handlers from mixin classes.

@dependencies
- sys
- PyQt5 Base Modules
- .color_schemes, .settings_dialog, .debug_console
- .library_manager, .hardware_state, .board_widget, .port_monitor
- .sim_actions, .project_actions, .event_handlers
"""

import sys

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QSplitter, QTabWidget, QLabel, QTextEdit, QPushButton,
    QFileDialog, QGroupBox, QGridLayout, QSizePolicy,
    QTreeWidget, QTreeWidgetItem, QToolBar, QAction,
    QScrollArea, QMessageBox
)
from PyQt5.QtCore import Qt, QTimer, QRectF, QPointF, pyqtSignal
from PyQt5.QtGui import (
    QPainter, QColor, QPen, QBrush, QFont, QRadialGradient,
    QLinearGradient, QPainterPath, QImage, QPalette
)

from .color_schemes import SCHEMES, SCHEME_NAMES, DEFAULT_SCHEME
from .settings_dialog import SettingsDialog, load_config, save_config
from .debug_console import DebugConsole
from .library_manager import LibraryManager

from .hardware_state import HardwareState
from .board_widget import BoardWidget
from .port_monitor import PortMonitorWidget
from .sim_actions import SimActionsMixin
from .project_actions import ProjectActionsMixin
from .event_handlers import EventHandlersMixin


class MCB32Simulator(SimActionsMixin, ProjectActionsMixin, EventHandlersMixin, QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("MCB32 Board Simulator - STM32F107VC  |  Nils_Achermann")
        self.setMinimumSize(900, 800)
        self.resize(1100, 900)

        self.hw = HardwareState()
        self.config = load_config()
        self._current_scheme = SCHEMES.get(
            self.config.get('color_scheme', DEFAULT_SCHEME),
            SCHEMES[DEFAULT_SCHEME])
        self._project_path = None
        self._project_dir = None
        self._elf_path = None
        self._sim_engine = None
        self._sim_worker = None
        self._agent_api = None
        # Keep runtime behavior consistent between source and packaged builds.
        # Multiprocess mode remains available via explicit CLI flags.
        self._use_multiprocess = (
            '--multiprocess' in sys.argv or
            '-m' in sys.argv
        )

        self._setup_toolbar()
        self._setup_central()
        self._setup_statusbar()
        self._apply_color_scheme(self._current_scheme['name'])

        # Apply saved rotation
        rotation = self.config.get('board_rotation', 0)
        self.board.set_rotation(rotation)

        self.refresh_timer = QTimer()
        self.refresh_timer.timeout.connect(self._on_tick)
        self.refresh_timer.start(33)

        # Start Agent API
        self._start_agent_api()

        self._log("MCB32 Board Simulator initialized", "info")
        self._log("STM32F107VC | 72MHz | 256KB Flash | 64KB SRAM", "info")
        self._log("Board is powered on. All outputs OFF (like real hardware).", "info")
        self._log("Display is dark until code writes via SPI.", "info")
        self._log("Keys: Space=BTN0, B=BTN1, Arrows=joystick, Enter=select", "info")
        if self._use_multiprocess:
            self._log("Multiprocess mode enabled (--multiprocess)", "info")
        if self._agent_api:
            self._log("Agent API: localhost:19341 (JSON over TCP)", "info")

    def _setup_toolbar(self):
        toolbar = QToolBar("Main")
        toolbar.setMovable(False)
        self._toolbar = toolbar
        self.addToolBar(toolbar)

        title = QLabel("  MCB32 Simulator  ")
        title.setObjectName("toolbar_title")
        toolbar.addWidget(title)
        toolbar.addSeparator()

        self.act_load = QAction("Load Project", self)
        self.act_load.triggered.connect(self._load_project)
        toolbar.addAction(self.act_load)

        self.act_build = QAction("Build", self)
        self.act_build.triggered.connect(self._build_project)
        self.act_build.setEnabled(False)
        toolbar.addAction(self.act_build)

        self.act_run = QAction("Run", self)
        self.act_run.triggered.connect(self._toggle_run)
        self.act_run.setEnabled(False)
        toolbar.addAction(self.act_run)

        self.act_stop = QAction("Stop", self)
        self.act_stop.triggered.connect(self._stop_sim)
        self.act_stop.setEnabled(False)
        toolbar.addAction(self.act_stop)

        self.act_reset = QAction("Reset", self)
        self.act_reset.triggered.connect(self._reset_board)
        toolbar.addAction(self.act_reset)

        toolbar.addSeparator()

        # View toggle
        self.act_view_toggle = QAction("Screen Only", self)
        self.act_view_toggle.setCheckable(True)
        self.act_view_toggle.triggered.connect(self._toggle_view_mode)
        toolbar.addAction(self.act_view_toggle)

        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        toolbar.addWidget(spacer)

        self.status_label = QLabel("No project loaded")
        self.status_label.setObjectName("status_label")
        toolbar.addWidget(self.status_label)

        # Library manager button
        self.act_libs = QAction("Libraries", self)
        self.act_libs.triggered.connect(self._open_library_manager)
        toolbar.addAction(self.act_libs)

        # Settings button
        self.act_settings = QAction("Settings", self)
        self.act_settings.triggered.connect(self._open_settings)
        toolbar.addAction(self.act_settings)

    def _setup_central(self):
        central = QWidget()
        self.setCentralWidget(central)
        central.setObjectName("central_widget")

        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)

        splitter = QSplitter(Qt.Horizontal)
        self._splitter = splitter
        layout.addWidget(splitter)

        # Board widget
        self.board = BoardWidget(self.hw)
        self.board.button_pressed.connect(self._on_button_press)
        self.board.button_released.connect(self._on_button_release)
        self.board.joy_pressed.connect(self._on_joy_press)
        self.board.joy_released.connect(self._on_joy_release)
        self.board.pot_changed.connect(self._on_pot_change)
        self.board.tft_touched.connect(self._on_tft_touch)
        self.board.tft_released.connect(self._on_tft_release)
        self.board.reset_clicked.connect(self._reset_board)
        splitter.addWidget(self.board)

        # Side panel
        self.side_panel = QTabWidget()
        self.side_panel.setMaximumWidth(360)
        self.side_panel.setMinimumWidth(280)
        self.side_panel.setObjectName("side_panel")

        # Ports tab
        self.port_monitor = PortMonitorWidget(self.hw)
        ports_scroll = QScrollArea()
        ports_scroll.setWidget(self.port_monitor)
        ports_scroll.setWidgetResizable(True)
        ports_scroll.setObjectName("ports_scroll")
        self.side_panel.addTab(ports_scroll, "Ports")

        # Console tab (enhanced)
        self.console = DebugConsole()
        self.side_panel.addTab(self.console, "Console")

        # Project tab (with scroll area for proper layout)
        project_scroll = QScrollArea()
        project_scroll.setWidgetResizable(True)
        project_scroll.setObjectName("project_scroll")

        project_widget = QWidget()
        project_layout = QVBoxLayout(project_widget)
        project_layout.setContentsMargins(6, 6, 6, 6)
        project_layout.setSpacing(4)
        project_widget.setObjectName("project_widget")

        self.proj_name_label = QLabel("Project: None")
        self.proj_target_label = QLabel("Target: -")
        self.proj_device_label = QLabel("Device: STM32F107VC")
        self.proj_status_label = QLabel("Status: Idle")
        self._proj_labels = [self.proj_name_label, self.proj_target_label,
                             self.proj_device_label, self.proj_status_label]
        for lbl in self._proj_labels:
            lbl.setWordWrap(True)
            project_layout.addWidget(lbl)

        self._load_btn = QPushButton("Load .uvprojx File")
        self._load_btn.clicked.connect(self._load_project)
        project_layout.addWidget(self._load_btn)

        project_layout.addWidget(QLabel("Source Files:"))
        self.source_tree = QTreeWidget()
        self.source_tree.setHeaderLabels(["File", "Type"])
        self.source_tree.setObjectName("source_tree")
        self.source_tree.setMinimumHeight(150)
        self.source_tree.setAlternatingRowColors(True)
        self.source_tree.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.source_tree.header().setStretchLastSection(True)
        project_layout.addWidget(self.source_tree, 1)  # stretch factor 1

        project_scroll.setWidget(project_widget)
        self.side_panel.addTab(project_scroll, "Project")
        splitter.addWidget(self.side_panel)
        splitter.setSizes([750, 350])

    def _setup_statusbar(self):
        sb = self.statusBar()
        self._statusbar = sb
        sb.showMessage("Ready | Space=BTN0 | B=BTN1 | Arrows=Joy | Enter=Select")

    # --- Color Scheme Application ---
    def _apply_color_scheme(self, scheme_name):
        s = SCHEMES.get(scheme_name, SCHEMES[DEFAULT_SCHEME])
        self._current_scheme = s

        # Toolbar
        self._toolbar.setStyleSheet(f"""
            QToolBar {{ background: {s['toolbar_bg']}; border-bottom: 2px solid {s['toolbar_border']};
                       spacing: 8px; padding: 4px; }}
            QToolButton {{ background: {s['button_bg']}; color: {s['button_text']};
                          border: 1px solid {s['accent']}; padding: 6px 14px;
                          border-radius: 4px; font-size: 14px; }}
            QToolButton:hover {{ background: {s['button_hover_bg']}; color: {s['accent_hover_text']}; }}
            QToolButton:checked {{ background: {s['accent']}; color: {s['accent_hover_text']}; }}
            QToolButton:disabled {{ background: {s['window_bg']}; color: {s['text_dim']};
                                   border-color: {s['input_border']}; }}
        """)

        # Title label
        title = self._toolbar.findChild(QLabel, "toolbar_title")
        if title:
            title.setStyleSheet(
                f"color: {s['accent']}; font-size: 16px; font-weight: bold;")

        # Status label
        self.status_label.setStyleSheet(f"color: {s['text_muted']}; font-size: 13px;")

        # Central widget
        central = self.centralWidget()
        if central:
            central.setStyleSheet(f"QWidget#central_widget {{ background: {s['window_bg']}; }}")

        # Tab widget
        self.side_panel.setStyleSheet(f"""
            QTabWidget::pane {{ border: none; background: {s['panel_bg']}; }}
            QTabBar::tab {{ background: {s['tab_bg']}; color: {s['text_muted']};
                          padding: 8px 14px; border: none;
                          border-bottom: 2px solid transparent; font-size: 13px; }}
            QTabBar::tab:selected {{ color: {s['accent']}; border-bottom-color: {s['tab_selected_border']}; }}
            QTabBar::tab:hover {{ color: {s['text_primary']}; }}
        """)

        # Port monitor
        self.port_monitor.setStyleSheet(f"background: {s['panel_bg']};")
        self.port_monitor.set_scheme(s)

        # Ports scroll
        ports_scroll = self.side_panel.widget(0)
        if ports_scroll:
            ports_scroll.setStyleSheet(f"background: {s['panel_bg']}; border: none;")

        # Console
        self.console.set_scheme(s)

        # Project tab (widget(2) is the scroll area)
        project_scroll = self.side_panel.widget(2)
        if project_scroll:
            project_scroll.setStyleSheet(f"background: {s['panel_bg']}; border: none;")
        project_widget = project_scroll.widget() if project_scroll else None
        if project_widget:
            project_widget.setStyleSheet(
                f"background: {s['panel_bg']}; color: {s['text_secondary']};")
        for lbl in self._proj_labels:
            lbl.setStyleSheet(
                f"font-family:monospace;font-size:11px;color:{s['text_muted']};")
        self._load_btn.setStyleSheet(f"""
            QPushButton {{ background:{s['button_bg']}; color:{s['button_text']};
                         border:1px solid {s['accent']}; padding:8px;
                         border-radius:4px; font-size:12px; }}
            QPushButton:hover {{ background:{s['button_hover_bg']}; color:{s['accent_hover_text']}; }}
        """)
        self.source_tree.setStyleSheet(f"""
            QTreeWidget {{ background: {s['input_bg']}; border: 1px solid {s['input_border']};
                         color: {s['text_secondary']}; font-family: monospace; font-size: 13px; }}
            QHeaderView::section {{ background: {s['button_bg']}; color: {s['accent']};
                                   border: none; padding: 4px; font-size: 12px; }}
        """)

        # Statusbar
        self._statusbar.setStyleSheet(
            f"background: {s['statusbar_bg']}; color: {s['statusbar_text']}; font-size: 13px;")

        # Board background and PCB colors
        self.board.set_board_bg(s['board_bg'])
        self.board.set_pcb_colors(s)

        # QPalette
        palette = QPalette()
        palette.setColor(QPalette.Window, QColor(s['palette_window']))
        palette.setColor(QPalette.WindowText, QColor(s['palette_window_text']))
        palette.setColor(QPalette.Base, QColor(s['palette_base']))
        palette.setColor(QPalette.AlternateBase, QColor(s['palette_alt_base']))
        palette.setColor(QPalette.ToolTipBase, QColor(255, 255, 255))
        palette.setColor(QPalette.ToolTipText, QColor(255, 255, 255))
        palette.setColor(QPalette.Text, QColor(s['palette_text']))
        palette.setColor(QPalette.Button, QColor(s['palette_button']))
        palette.setColor(QPalette.ButtonText, QColor(s['palette_button_text']))
        palette.setColor(QPalette.Highlight, QColor(s['palette_highlight']))
        palette.setColor(QPalette.HighlightedText, QColor(s['palette_highlight_text']))
        QApplication.instance().setPalette(palette)

    # --- Settings ---
    def _open_library_manager(self):
        dlg = LibraryManager(self)
        dlg.libraries_changed.connect(
            lambda: self._log("External libraries updated", "info", "System"))
        dlg.exec_()

    def _open_settings(self):
        dlg = SettingsDialog(self.config, self)
        dlg.scheme_changed.connect(self._on_scheme_changed)
        dlg.rotation_changed.connect(self._on_rotation_changed)
        dlg.keil_path_changed.connect(self._on_keil_path_changed)
        dlg.exec_()

    # --- View Toggle ---
    def _log(self, msg, level="info", category="System"):
        self.console.log(msg, level, category)
        try:
            import os, tempfile
            log_path = os.path.join(tempfile.gettempdir(), 'mcb32_sim.log')
            with open(log_path, 'a', encoding='utf-8') as f:
                f.write(f"[{level}] [{category}] {msg}\n")
        except:
            pass

    def _toggle_view_mode(self, checked):
        self.board.set_screen_only(checked)
        self.act_view_toggle.setText("Board View" if checked else "Screen Only")
        mode = "Screen Only" if checked else "Board View"
        self._log(f"View mode: {mode}", "info")

    def closeEvent(self, event):
        """Clean up on window close."""
        if self._sim_engine:
            self._sim_engine.stop()
        if self._sim_worker:
            self._sim_worker.stop()
        if self._agent_api:
            self._agent_api.stop()
        super().closeEvent(event)
