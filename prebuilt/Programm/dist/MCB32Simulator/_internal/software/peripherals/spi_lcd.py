"""
@file      spi_lcd.py
@project   MCB32 Simulator
@author    Nils Achermann
@date      2026-04-05
@license   Apache License 2.0

@brief     SPI3 Peripheral and ILI9341 LCD Controller Models.

These two classes are tightly coupled: SPIPeripheral intercepts SPI3_DR writes
and routes bytes to ILI9341Model. The ARMCC library uses a 9-bit SPI protocol
where the 9th (DC) bit is bit-banged via GPIOC before each 8-bit SPI transfer.
DC=0 means command byte; DC=1 means parameter or RGB565 pixel data.

@dependencies
- PyQt5.QtGui
- .memory_map
"""

from PyQt5.QtGui import QImage
from .memory_map import SPI_CR1, SPI_CR2, SPI_SR, SPI_DR


# =============================================================================
# SPI Peripheral Model
# =============================================================================
class SPIPeripheral:
    """SPI3 model - intercepts LCD data transfers."""

    def __init__(self, logger=None):
        self.logger = logger
        self.CR1 = 0
        self.CR2 = 0
        self.SR = 0x0002  # TXE=1 (transmit buffer empty)
        self.DR = 0
        self.CRCPR = 0x0007
        self.on_data_write = None  # Callback when DR is written

    def read(self, offset, size=4):
        if offset == SPI_CR1:
            return self.CR1
        elif offset == SPI_CR2:
            return self.CR2
        elif offset == SPI_SR:
            return self.SR | 0x0002  # Always report TXE=1
        elif offset == SPI_DR:
            return self.DR
        return 0

    def write(self, offset, value, size=4):
        if offset == SPI_CR1:
            self.CR1 = value & 0xFFFF
        elif offset == SPI_CR2:
            self.CR2 = value & 0xFFFF
        elif offset == SPI_DR:
            self.DR = value & 0xFFFF
            if self.on_data_write:
                self.on_data_write(value & 0xFFFF)
        elif offset == 0x10:  # CRCPR
            self.CRCPR = value


# =============================================================================
# ILI9341 LCD Controller Model
# =============================================================================
class ILI9341Model:
    """ILI9341 LCD controller — DC-pin-aware protocol.

    The real hardware uses the DC (Data/Command) pin (PC9) to distinguish
    command bytes from data bytes.  This is the ONLY reliable way to parse
    the SPI stream — the old stream-based byte-counting parser was wrong.

    Two entry points used by sim_engine:
        receive_command(byte)   — DC=0: always a command byte
        receive_data_byte(byte) — DC=1: parameter or pixel data
    """

    def __init__(self, logger=None):
        self.logger = logger
        self.width = 320
        self.height = 240
        self.framebuffer = bytearray(self.width * self.height * 3)
        self._madctl = 0
        self._current_cmd = 0
        self._param_buf = []
        self._col_start = 0
        self._col_end = self.width - 1
        self._row_start = 0
        self._row_end = self.height - 1
        self._write_x = 0
        self._write_y = 0
        self._pixel_byte_count = 0
        self._pixel_high_byte = 0
        self._writing_pixels = False
        self.on_frame_update = None

    # -----------------------------------------------------------------
    # DC-pin-aware entry points (used by sim_engine)
    # -----------------------------------------------------------------
    def receive_command(self, cmd):
        """DC=0 → this byte is an ILI9341 command."""
        # If we were in pixel-write mode, end it
        self._writing_pixels = False
        # Execute any pending command with collected params
        if self._param_buf:
            self._execute_command()
        # Set new command
        self._current_cmd = cmd
        self._param_buf = []
        # DIAGNOSTIC: Log command
        if self.logger and cmd in [0x2C, 0x2A, 0x2B, 0x36]:
            self.logger(f"[LCD-CMD] 0x{cmd:02X}")
        # 0x2C = Memory Write → subsequent data bytes are pixels
        if cmd == 0x2C:
            self._writing_pixels = True
            self._write_x = self._col_start
            self._write_y = self._row_start
            self._pixel_byte_count = 0

    def receive_data_byte(self, byte):
        """DC=1 → this byte is data (parameter or pixel)."""
        if self._writing_pixels:
            self._write_pixel_byte(byte)
        else:
            self._param_buf.append(byte)
            # Process parameters immediately when we have enough for
            # known commands (allows incremental CASET/PASET handling)
            self._try_execute()

    # -----------------------------------------------------------------
    # Internal
    # -----------------------------------------------------------------
    def _try_execute(self):
        """Try to execute current command with collected params so far."""
        cmd = self._current_cmd
        p = self._param_buf
        if cmd == 0x2A and len(p) >= 4:      # Column Address Set
            self._execute_command()
        elif cmd == 0x2B and len(p) >= 4:     # Page Address Set
            self._execute_command()
        elif cmd == 0x36 and len(p) >= 1:     # MADCTL
            self._execute_command()
        elif cmd == 0x3A and len(p) >= 1:     # Pixel Format
            self._execute_command()

    def _execute_command(self):
        """Execute current command with collected parameters."""
        cmd = self._current_cmd
        p = self._param_buf
        self._param_buf = []

        if cmd == 0x36 and len(p) >= 1:  # MADCTL
            self._madctl = p[0]
            if p[0] & 0x20:  # MV set = landscape
                new_w, new_h = 320, 240
            else:
                new_w, new_h = 240, 320
            if new_w != self.width or new_h != self.height:
                self.width = new_w
                self.height = new_h
                self.framebuffer = bytearray(self.width * self.height * 3)
                self._col_end = self.width - 1
                self._row_end = self.height - 1

        elif cmd == 0x2A and len(p) >= 4:  # Column Address Set
            self._col_start = max(0, min((p[0] << 8) | p[1], self.width - 1))
            self._col_end = max(0, min((p[2] << 8) | p[3], self.width - 1))
        elif cmd == 0x2A and len(p) >= 2:
            col = max(0, min((p[0] << 8) | p[1], self.width - 1))
            self._col_start = col
            self._col_end = col

        elif cmd == 0x2B and len(p) >= 4:  # Page Address Set
            self._row_start = max(0, min((p[0] << 8) | p[1], self.height - 1))
            self._row_end = max(0, min((p[2] << 8) | p[3], self.height - 1))
        elif cmd == 0x2B and len(p) >= 2:
            row = max(0, min((p[0] << 8) | p[1], self.height - 1))
            self._row_start = row
            self._row_end = row

    def _write_pixel_byte(self, byte):
        """Handle RGB565 pixel data (2 bytes per pixel)."""
        if self._pixel_byte_count & 1:
            rgb565 = (self._pixel_high_byte << 8) | byte
            r = ((rgb565 >> 11) & 0x1F) * 255 // 31
            g = ((rgb565 >> 5) & 0x3F) * 255 // 63
            b = (rgb565 & 0x1F) * 255 // 31
            wx, wy = self._write_x, self._write_y
            if 0 <= wx < self.width and 0 <= wy < self.height:
                idx = (wy * self.width + wx) * 3
                self.framebuffer[idx] = r
                self.framebuffer[idx + 1] = g
                self.framebuffer[idx + 2] = b
                # DIAGNOSTIC: Log first few pixels
                if self.logger and self._pixel_byte_count < 20:
                    self.logger(f"[LCD-PIX] ({wx},{wy}) RGB=({r},{g},{b})")
            wx += 1
            if wx > self._col_end:
                wx = self._col_start
                wy += 1
                if wy > self._row_end:
                    wy = self._row_start
            self._write_x = wx
            self._write_y = wy
        else:
            self._pixel_high_byte = byte
        self._pixel_byte_count += 1

    # Legacy / compatibility
    def receive_stream_byte(self, byte):
        self.receive_data_byte(byte)

    def receive_byte(self, byte):
        self.receive_data_byte(byte)

    def set_command_mode(self, is_command):
        pass

    def _process_command(self, cmd):
        pass

    def _process_data(self, data):
        pass

    def get_qimage(self):
        data = bytes(self.framebuffer)
        w, h = self.width, self.height
        img = QImage(data, w, h, w * 3, QImage.Format_RGB888).copy()
        if w == 240 and h == 320:
            from PyQt5.QtGui import QTransform
            img = img.transformed(QTransform().rotate(90))
        return img

    def notify_frame(self):
        if self.on_frame_update:
            self.on_frame_update(self.get_qimage())
