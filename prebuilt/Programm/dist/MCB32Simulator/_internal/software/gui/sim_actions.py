"""
@file      sim_actions.py
@project   MCB32 Simulator
@author    Nils Achermann
@date      2026-04-05
@license   Apache License 2.0

@brief     Simulation lifecycle actions.

Mixin class providing all sim control methods for MCB32Simulator.
Covers: build, threaded/multiprocess start, stop, reset, agent API, auto-run.

@dependencies
- sys, os
"""

import sys
import os
from PyQt5.QtCore import Qt


class SimActionsMixin:
    """Mixin providing simulation lifecycle control methods."""

    def _toggle_run(self):
        if self.hw.running:
            self._stop_sim()
        else:
            self._start_sim()

    def _start_sim(self):
        self.hw.running = True
        self.hw.boot_led = True
        self.act_run.setText("Pause")
        self.act_stop.setEnabled(True)
        self.proj_status_label.setText("Status: Running")

        if self._elf_path:
            if self._use_multiprocess:
                self._start_sim_multiprocess()
            else:
                self._start_sim_threaded()
        else:
            self._log("Simulation started (UI-only mode, no firmware loaded)", "info", "System")

    def _start_sim_multiprocess(self):
        """Start simulation in a separate process (multiprocess mode)."""
        try:
            from engine.sim_worker import SimWorkerProcess
            self._sim_worker = SimWorkerProcess()
            self._sim_worker.start(self._elf_path)
            # Send initial input state
            self._sync_inputs_to_worker()
            self._log("Simulation started (multiprocess + C accel)", "info", "System")
        except Exception as e:
            self._log(f"Multiprocess start failed: {e}, falling back to threaded", "warn", "System")
            self._use_multiprocess = False
            self._start_sim_threaded()

    def _start_sim_threaded(self):
        """Start simulation in a thread (original mode)."""
        try:
            from PyQt5.QtGui import QImage, QColor
            black = QImage(320, 240, QImage.Format_RGB888)
            black.fill(QColor(0, 0, 0))
            self.hw.tft_image = black
            self.board.update()

            from engine.sim_engine import SimulationEngine
            self._sim_engine = SimulationEngine(self.hw, self)
            self._sim_engine.log_message.connect(
                self._on_sim_log_message, Qt.QueuedConnection)
            self._sim_engine.led_changed.connect(self._on_sim_led_changed)
            self._sim_engine.p0_changed.connect(self._on_sim_p0_changed)
            self._sim_engine.tft_updated.connect(self._on_sim_tft_updated)
            self._sim_engine.load_elf(self._elf_path)
            self._sim_engine.start()
            self._log("Simulation started (ARM emulation, threaded)", "info", "System")
        except ImportError as e:
            self._log(f"Simulation engine not available: {e}", "warn", "System")
            import traceback
            self._log(f"Traceback: {traceback.format_exc()}", "debug", "System")
            self._log("Simulation running in UI-only mode", "info", "System")
        except Exception as e:
            self._log(f"Simulation error: {e}", "error", "System")
            import traceback
            self._log(f"Traceback: {traceback.format_exc()}", "debug", "System")

    def _on_sim_log_message(self, msg, level, category):
        self._log(msg, level, category)

    def _sync_inputs_to_worker(self):
        """Send current input state to worker process."""
        if not self._sim_worker or not self._sim_worker.is_alive():
            return
        self._sim_worker.send_input({
            'button0': self.hw.button0,
            'button1': self.hw.button1,
            'joy_right': self.hw.joy_right,
            'joy_up': self.hw.joy_up,
            'joy_left': self.hw.joy_left,
            'joy_down': self.hw.joy_down,
            'joy_select': self.hw.joy_select,
            'pot_value': self.hw.pot_value,
            **{f'p0_{i}': self.hw.P0[i] for i in range(8)},
        })

    def _stop_sim(self):
        self.hw.running = False
        self.hw.boot_led = False
        self.act_run.setText("Run")
        self.act_stop.setEnabled(False)
        self.proj_status_label.setText("Status: Stopped")
        if self._sim_engine:
            self._sim_engine.stop()
            self._sim_engine = None
        if self._sim_worker:
            self._sim_worker.stop()
            self._sim_worker = None
        self._log("Simulation stopped", "warn", "System")

    def _reset_board(self):
        self._stop_sim()
        self.hw.reset()
        self.board.update()
        self.proj_status_label.setText("Status: Reset")
        self._log("Board reset - all outputs OFF", "warn", "System")

    def _build_project(self):
        """Build the loaded project using GCC ARM toolchain."""
        if not self._project_path:
            self._log("No project loaded", "error", "Build")
            return

        self.side_panel.setCurrentIndex(1)  # Switch to console
        self._log("=" * 50, "", "Build")
        self._log("Starting build process...", "info", "Build")

        try:
            from build.build_system import BuildSystem
            self._build_sys = BuildSystem(self._parsed_project, self)
            self._build_sys.build_output.connect(
                lambda msg, level: self._log(msg, level, "Build"))
            self._build_sys.build_finished.connect(self._on_build_finished)
            self._build_sys.start()
        except ImportError:
            self._log("Build system module not found. Creating placeholder...", "error", "Build")
            self._log("Install dependencies: pip install pyelftools", "warn", "Build")
        except Exception as e:
            self._log(f"Build error: {e}", "error", "Build")

    def _on_build_finished(self, success, elf_path):
        if success:
            self._elf_path = elf_path
            self.act_run.setEnabled(True)
            self.proj_status_label.setText("Status: Built (Ready)")
            self._log(f"Build successful: {elf_path}", "info", "Build")
            # Auto-start if triggered by API
            if getattr(self, '_auto_build_then_run', False):
                self._auto_build_then_run = False
                self._start_sim()
        else:
            self.proj_status_label.setText("Status: Build Failed")
            self._log("Build FAILED - check console output above", "error", "Build")
            self._auto_build_then_run = False

    def _start_agent_api(self):
        try:
            from api.agent_api import AgentAPI
            self._agent_api = AgentAPI(simulator=self)
            self._agent_api.start_tcp()
            if '--agent-pipe' in sys.argv:
                self._agent_api.start_pipe()
        except Exception as e:
            self._log(f"Agent API failed to start: {e}", "warn", "System")

    def auto_load_build_run(self, project_path):
        """Agent API entry point: load project, build, and start simulation."""
        import os
        if not os.path.exists(project_path):
            self._log(f"File not found: {project_path}", "error", "System")
            return False
        # Stop any running simulation first
        if self.hw.running:
            self._stop_sim()
        self._project_path = project_path
        self._project_dir = os.path.dirname(project_path)
        try:
            self._parse_uvprojx(project_path)
        except Exception as e:
            self._log(f"Parse error: {e}", "error", "System")
            return False
        # Set flag to auto-start after build
        self._auto_build_then_run = True
        self._build_project()
        return True
