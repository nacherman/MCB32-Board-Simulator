"""
@file      library_manager.py
@project   MCB32 Simulator
@author    Nils Achermann
@date      2026-04-05
@license   Apache License 2.0

@brief     Library Manager for MCB32 Board Simulator.

UI for importing and managing libraries. Pre-built board support
libraries are shown alongside user-added external libraries.
All libraries stored in external_libs/ and configured in external_libs.json.

@dependencies
- os, shutil, json
- PyQt5 Base Modules
"""

import os
import shutil
import json
from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QListWidget, QListWidgetItem, QFileDialog, QGroupBox,
    QTextEdit, QMessageBox, QScrollArea, QWidget, QSplitter
)
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QColor, QFont

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
EXTERNAL_LIBS_DIR = os.path.join(BASE_DIR, "external_libs")
EXTERNAL_LIBS_CONFIG = os.path.join(BASE_DIR, "external_libs.json")
BOARD_SUPPORT_DIR = os.path.join(BASE_DIR, "board_support")
REIMPL_DIR = os.path.join(BASE_DIR, "touchp0p1_reimpl")

# Pre-built libraries that ship with the simulator
PREBUILT_LIBRARIES = [
    {
        'name': 'TouchP0P1 (Board Library)',
        'path': os.path.join(BOARD_SUPPORT_DIR, "lib"),
        'builtin': True,
        'description': 'MCB32 touch display & GPIO library (GCC reimplementation)',
    },
    {
        'name': 'STM32F10x CMSIS Device',
        'path': os.path.join(REIMPL_DIR, "cmsis"),
        'builtin': True,
        'description': 'Complete CMSIS headers: stm32f10x.h, core_cm3.h, etc.',
    },
    {
        'name': 'MCB32 Board Support',
        'path': os.path.join(BOARD_SUPPORT_DIR, "device"),
        'builtin': True,
        'description': 'system_stm32f10x.c, RTE_Device.h, RTE_Components.h',
    },
    {
        'name': 'GCC Startup & Linker',
        'path': REIMPL_DIR,
        'builtin': True,
        'description': 'GCC startup assembly, linker script, GPIO compat layer',
    },
]


def load_external_libs():
    if os.path.isfile(EXTERNAL_LIBS_CONFIG):
        try:
            with open(EXTERNAL_LIBS_CONFIG, 'r') as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError):
            pass
    return {"libraries": []}


def save_external_libs(config):
    with open(EXTERNAL_LIBS_CONFIG, 'w') as f:
        json.dump(config, f, indent=2)


class LibraryManager(QDialog):
    """Dialog for managing installed and external libraries."""

    libraries_changed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Library Manager")
        self.setMinimumSize(680, 560)
        self.config = load_external_libs()
        self._setup_ui()
        self._refresh_list()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(8)

        # Description
        desc = QLabel(
            "All installed libraries are shown below. Pre-built board support "
            "libraries are always available. Add external libraries for files "
            "not included in the Keil project.")
        desc.setWordWrap(True)
        desc.setStyleSheet("color: #888; font-size: 11px; margin-bottom: 4px;")
        layout.addWidget(desc)

        # Splitter: library list on top, details on bottom
        splitter = QSplitter(Qt.Vertical)

        # Library list
        list_widget = QWidget()
        list_layout = QVBoxLayout(list_widget)
        list_layout.setContentsMargins(0, 0, 0, 0)

        self._lib_list = QListWidget()
        self._lib_list.setStyleSheet(
            "font-family: monospace; font-size: 11px; "
            "QListWidget::item { padding: 4px 6px; }")
        self._lib_list.currentRowChanged.connect(self._on_selection_changed)
        list_layout.addWidget(self._lib_list)

        # Buttons row
        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)
        self._btn_add_folder = QPushButton("Add Library Folder...")
        self._btn_add_folder.clicked.connect(self._add_library_folder)
        btn_row.addWidget(self._btn_add_folder)

        self._btn_add_files = QPushButton("Add Files...")
        self._btn_add_files.clicked.connect(self._add_library_files)
        btn_row.addWidget(self._btn_add_files)

        self._btn_remove = QPushButton("Remove")
        self._btn_remove.clicked.connect(self._remove_library)
        self._btn_remove.setEnabled(False)
        btn_row.addWidget(self._btn_remove)

        btn_row.addStretch()
        list_layout.addLayout(btn_row)
        splitter.addWidget(list_widget)

        # Library details
        details_widget = QWidget()
        details_layout = QVBoxLayout(details_widget)
        details_layout.setContentsMargins(0, 0, 0, 0)

        self._detail_name = QLabel("Select a library to see details")
        self._detail_name.setStyleSheet("font-weight: bold; font-size: 12px;")
        details_layout.addWidget(self._detail_name)

        self._detail_files = QTextEdit()
        self._detail_files.setReadOnly(True)
        self._detail_files.setStyleSheet("font-family: monospace; font-size: 10px;")
        details_layout.addWidget(self._detail_files)

        splitter.addWidget(details_widget)
        splitter.setSizes([300, 200])
        layout.addWidget(splitter)

        # Close button
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn)

    def _refresh_list(self):
        self._lib_list.clear()
        self._all_libs = []

        # Add pre-built libraries first
        for lib in PREBUILT_LIBRARIES:
            path = lib['path']
            file_count = 0
            if os.path.isdir(path):
                file_count = len([f for f in os.listdir(path)
                                  if f.endswith(('.c', '.h', '.s', '.S', '.lib', '.ld'))])
            item = QListWidgetItem(f"[Built-in]  {lib['name']}  ({file_count} files)")
            item.setData(Qt.UserRole, lib)
            item.setForeground(QColor("#4cc9f0"))
            self._lib_list.addItem(item)
            self._all_libs.append(lib)

        # Add user-installed libraries
        for lib in self.config.get('libraries', []):
            name = lib.get('name', 'Unknown')
            path = lib.get('path', '')
            file_count = 0
            if os.path.isdir(path):
                file_count = len([f for f in os.listdir(path)
                                  if f.endswith(('.c', '.h', '.s', '.S'))])
            item = QListWidgetItem(f"[External]  {name}  ({file_count} files)")
            item.setData(Qt.UserRole, lib)
            item.setForeground(QColor("#88cc88"))
            self._lib_list.addItem(item)
            self._all_libs.append(lib)

    def _on_selection_changed(self, row):
        is_external = row >= len(PREBUILT_LIBRARIES)
        self._btn_remove.setEnabled(is_external and row >= 0)

        if row < 0 or row >= len(self._all_libs):
            self._detail_name.setText("Select a library to see details")
            self._detail_files.clear()
            return

        lib = self._all_libs[row]
        name = lib.get('name', 'Unknown')
        path = lib.get('path', '')
        desc = lib.get('description', '')

        self._detail_name.setText(name)
        files_text = ""
        if desc:
            files_text += f"{desc}\n\n"
        files_text += f"Path: {path}\n\nFiles:\n"
        if os.path.isdir(path):
            for f in sorted(os.listdir(path)):
                fp = os.path.join(path, f)
                if os.path.isfile(fp):
                    size = os.path.getsize(fp)
                    files_text += f"  {f}  ({size:,} bytes)\n"
                elif os.path.isdir(fp):
                    files_text += f"  {f}/  (directory)\n"
        else:
            files_text += "  (directory not found)\n"
        self._detail_files.setText(files_text)

    def _add_library_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Select Library Folder")
        if not folder:
            return
        name = os.path.basename(folder)
        dest = os.path.join(EXTERNAL_LIBS_DIR, name)
        os.makedirs(EXTERNAL_LIBS_DIR, exist_ok=True)
        if os.path.exists(dest):
            reply = QMessageBox.question(
                self, "Overwrite?",
                f"Library '{name}' already exists. Overwrite?",
                QMessageBox.Yes | QMessageBox.No)
            if reply != QMessageBox.Yes:
                return
            shutil.rmtree(dest)
        shutil.copytree(folder, dest)
        lib_entry = {'name': name, 'path': dest, 'source': folder}
        self.config.setdefault('libraries', []).append(lib_entry)
        save_external_libs(self.config)
        self._refresh_list()
        self.libraries_changed.emit()

    def _add_library_files(self):
        files, _ = QFileDialog.getOpenFileNames(
            self, "Select Library Files", "",
            "C/H Files (*.c *.h);;All Files (*)")
        if not files:
            return
        from PyQt5.QtWidgets import QInputDialog
        name, ok = QInputDialog.getText(self, "Library Name", "Enter a name for this library:")
        if not ok or not name:
            return
        dest = os.path.join(EXTERNAL_LIBS_DIR, name)
        os.makedirs(dest, exist_ok=True)
        for f in files:
            shutil.copy2(f, dest)
        lib_entry = {'name': name, 'path': dest}
        self.config.setdefault('libraries', []).append(lib_entry)
        save_external_libs(self.config)
        self._refresh_list()
        self.libraries_changed.emit()

    def _remove_library(self):
        row = self._lib_list.currentRow()
        if row < len(PREBUILT_LIBRARIES) or row < 0:
            return
        ext_idx = row - len(PREBUILT_LIBRARIES)
        libs = self.config.get('libraries', [])
        if ext_idx >= len(libs):
            return
        lib = libs[ext_idx]
        name = lib.get('name', 'Unknown')
        reply = QMessageBox.question(
            self, "Remove Library?",
            f"Remove library '{name}' and delete its files?",
            QMessageBox.Yes | QMessageBox.No)
        if reply != QMessageBox.Yes:
            return
        path = lib.get('path', '')
        if os.path.isdir(path) and path.startswith(EXTERNAL_LIBS_DIR):
            shutil.rmtree(path)
        self.config['libraries'] = [l for i, l in enumerate(libs) if i != ext_idx]
        save_external_libs(self.config)
        self._refresh_list()
        self.libraries_changed.emit()
