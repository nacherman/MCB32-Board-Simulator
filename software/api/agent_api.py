"""
@file      agent_api.py
@project   MCB32 Simulator
@author    Nils Achermann
@date      2026-04-05
@license   Apache License 2.0

@brief     Core AgentAPI class: TCP server, pipe mode, and command dispatcher.

All _cmd_* handler implementations live in commands.py.
This script sets up a TCP or Pipe-based server to listen for API commands and dispatch them appropriately.

@dependencies
- json, threading, socket, sys, time
- .commands
"""

import json
import threading
import socket
import sys
import time

from . import commands


class AgentAPI:
    """Agent control interface for the simulator."""

    def __init__(self, simulator=None, port=19341):
        self.sim = simulator
        self.port = port
        self._server_thread = None
        self._server_socket = None
        self._running = False
        self._pipe_mode = False

    def set_simulator(self, simulator):
        self.sim = simulator

    def start_tcp(self):
        """Start TCP server on localhost:port."""
        self._running = True
        self._server_thread = threading.Thread(target=self._tcp_server, daemon=True)
        self._server_thread.start()

    def start_pipe(self):
        """Start stdin/stdout pipe mode."""
        self._running = True
        self._pipe_mode = True
        self._pipe_thread = threading.Thread(target=self._pipe_loop, daemon=True)
        self._pipe_thread.start()

    def stop(self):
        self._running = False
        if self._server_socket:
            try: self._server_socket.close()
            except: pass

    def _tcp_server(self):
        self._server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            self._server_socket.bind(('127.0.0.1', self.port))
            self._server_socket.listen(5)
            self._server_socket.settimeout(1.0)
            if self.sim:
                self.sim._log(f"Agent API listening on localhost:{self.port}", "info", "System")
        except Exception as e:
            if self.sim:
                self.sim._log(f"Agent API bind failed: {e}", "error", "System")
            return

        while self._running:
            try:
                conn, addr = self._server_socket.accept()
                t = threading.Thread(target=self._handle_client, args=(conn,), daemon=True)
                t.start()
            except socket.timeout:
                continue
            except:
                break

    def _handle_client(self, conn):
        buf = b""
        conn.settimeout(30.0)
        try:
            while self._running:
                try:
                    data = conn.recv(4096)
                except socket.timeout:
                    continue
                if not data:
                    break
                buf += data
                while b'\n' in buf:
                    line, buf = buf.split(b'\n', 1)
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        req = json.loads(line.decode('utf-8'))
                        resp = self.handle_command(req)
                    except json.JSONDecodeError as e:
                        resp = {"error": f"Invalid JSON: {e}"}
                    except Exception as e:
                        resp = {"error": str(e)}
                    conn.sendall((json.dumps(resp) + '\n').encode('utf-8'))
        finally:
            conn.close()

    def _pipe_loop(self):
        """Read commands from stdin, write responses to stdout."""
        while self._running:
            try:
                line = sys.stdin.readline()
                if not line:
                    break
                line = line.strip()
                if not line:
                    continue
                req = json.loads(line)
                resp = self.handle_command(req)
                sys.stdout.write(json.dumps(resp) + '\n')
                sys.stdout.flush()
            except json.JSONDecodeError as e:
                sys.stdout.write(json.dumps({"error": f"Invalid JSON: {e}"}) + '\n')
                sys.stdout.flush()
            except Exception as e:
                sys.stdout.write(json.dumps({"error": str(e)}) + '\n')
                sys.stdout.flush()

    def handle_command(self, req):
        """Process a single command and return response dict."""
        cmd = req.get("cmd", "")
        sim = self.sim

        if cmd == "ping":
            return {"result": "pong", "time": time.time()}

        if not sim:
            return {"error": "Simulator not connected"}

        if cmd == "status":
            return commands.cmd_status(self)
        elif cmd == "touch":
            return commands.cmd_touch(self, req.get("x", 0), req.get("y", 0))
        elif cmd == "release":
            return commands.cmd_release(self)
        elif cmd == "screenshot":
            return commands.cmd_screenshot(self, raw=False)
        elif cmd == "screenshot_raw":
            return commands.cmd_screenshot(self, raw=True)
        elif cmd == "get_leds":
            return commands.cmd_get_leds(self)
        elif cmd == "set_p0":
            return commands.cmd_set_p0(self, req.get("value", 0))
        elif cmd == "press_button":
            return commands.cmd_button(self, req.get("id", 0), pressed=True)
        elif cmd == "release_button":
            return commands.cmd_button(self, req.get("id", 0), pressed=False)
        elif cmd == "press_joy":
            return commands.cmd_joy(self, req.get("dir", ""), pressed=True)
        elif cmd == "release_joy":
            return commands.cmd_joy(self, req.get("dir", ""), pressed=False)
        elif cmd == "set_pot":
            return commands.cmd_set_pot(self, req.get("value", 0))
        elif cmd == "start":
            return commands.cmd_start(self)
        elif cmd == "stop":
            return commands.cmd_stop(self)
        elif cmd == "reset":
            return commands.cmd_reset(self)
        elif cmd == "get_touch_debug":
            return commands.cmd_touch_debug(self)
        elif cmd == "get_speed_estimate":
            return commands.cmd_speed_estimate(self)
        elif cmd == "read_mem":
            return commands.cmd_read_mem(self, req.get("addr", 0), req.get("size", 4))
        elif cmd == "write_mem":
            return commands.cmd_write_mem(self, req.get("addr", 0), req.get("value", 0), req.get("size", 4))
        elif cmd == "debug_engine":
            return commands.cmd_debug_engine(self)
        elif cmd == "fb_analyze":
            return commands.cmd_fb_analyze(self, req.get("x0"), req.get("y0"), req.get("x1"), req.get("y1"))
        elif cmd == "build":
            return commands.cmd_build(self, req.get("project", ""))
        elif cmd == "load_elf":
            return commands.cmd_load_elf(self, req.get("path", ""))
        elif cmd == "lcd_debug":
            return commands.cmd_lcd_debug(self)
        else:
            return {"error": f"Unknown command: {cmd}"}
