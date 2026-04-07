/**
 * @file      lcd.c
 * @project   MCB32 Simulator
 * @author    Nils Achermann
 * @date      2026-04-05
 * @license   Apache License 2.0
 * 
 * @brief     ILI9341 LCD controller simulation.
 *
 * Simulates the state and command processing of the ILI9341 screen.
 *
 * @dependencies
 * - ../include/stm32_periph.h
 */
#include "../include/stm32_periph.h"

void lcd_init_luts(LCD_State *lcd) {
    for (int i = 0; i < 32; i++) {
        lcd->r_lut[i] = (uint8_t)((i * 255 + 15) / 31);
        lcd->b_lut[i] = lcd->r_lut[i];
    }
    for (int i = 0; i < 64; i++)
        lcd->g_lut[i] = (uint8_t)((i * 255 + 31) / 63);
}

static void lcd_execute_cmd(LCD_State *lcd) {
    int cmd = lcd->current_cmd;
    uint8_t *p = lcd->param_buf;
    int n = lcd->param_count;

    if (cmd == 0x36 && n >= 1) {
        lcd->madctl = p[0];
        int nw = (p[0] & 0x20) ? 320 : 240;
        int nh = (p[0] & 0x20) ? 240 : 320;
        if (nw != lcd->width || nh != lcd->height) {
            lcd->width = nw; lcd->height = nh;
            /* Do NOT clear framebuffer on MADCTL change!
               Real ILI9341 preserves all pixel data in GRAM when MADCTL
               changes — only the addressing/scan direction changes.
               The proprietary library switches between landscape (0x28)
               and portrait (0x48) every 25ms during the service cycle.
               Clearing the framebuffer here would wipe all content. */
            lcd->col_end = nw - 1; lcd->row_end = nh - 1;
        }
    } else if (cmd == 0x2A && n >= 4) {
        lcd->col_start = ((p[0] << 8) | p[1]);
        lcd->col_end = ((p[2] << 8) | p[3]);
        if (lcd->col_start >= lcd->width) lcd->col_start = lcd->width - 1;
        if (lcd->col_end >= lcd->width) lcd->col_end = lcd->width - 1;
    } else if (cmd == 0x2A && n >= 2) {
        int c = (p[0] << 8) | p[1];
        if (c >= lcd->width) c = lcd->width - 1;
        lcd->col_start = c;  /* only update start; col_end stays at previous value */
    } else if (cmd == 0x2B && n >= 4) {
        lcd->row_start = ((p[0] << 8) | p[1]);
        lcd->row_end = ((p[2] << 8) | p[3]);
        if (lcd->row_start >= lcd->height) lcd->row_start = lcd->height - 1;
        if (lcd->row_end >= lcd->height) lcd->row_end = lcd->height - 1;
    } else if (cmd == 0x2B && n >= 2) {
        int r = (p[0] << 8) | p[1];
        if (r >= lcd->height) r = lcd->height - 1;
        lcd->row_start = r;  /* only update start; row_end stays at previous value */
    }
    lcd->param_count = 0;
}

void lcd_command(LCD_State *lcd, uint8_t cmd) {
    lcd->writing_pixels = 0;
    if (lcd->param_count > 0) lcd_execute_cmd(lcd);
    lcd->current_cmd = cmd;
    lcd->param_count = 0;
    lcd->total_commands++;
    lcd->last_cmds[lcd->last_cmd_idx++ & 0xF] = cmd;

    /* ILI9341 read commands — populate response FIFO.
       IMPORTANT: Only reset FIFO for known read commands that populate it.
       For non-read commands (NOP, RAMWR, etc.), preserve any existing FIFO
       so that dummy reads during a read sequence with DC=0 don't destroy
       the response data. */
    switch (cmd) {
        case 0x04: /* RDDID — Read Display ID
                      ILI9341 returns: 1 dummy + 3 ID bytes over SPI.
                      Firmware writes command, then 4 dummies to clock out
                      the response.  FIFO must have 4 entries. */
            lcd->read_fifo[0] = 0x00;  /* dummy (1st clock after cmd) */
            lcd->read_fifo[1] = 0x00;  /* ID1 — manufacturer */
            lcd->read_fifo[2] = 0x93;  /* ID2 — driver version hi */
            lcd->read_fifo[3] = 0x41;  /* ID3 — driver version lo */
            lcd->read_fifo_len = 4;
            lcd->read_fifo_pos = 0;
            lcd->rddid_cmd_count++;
            break;
        case 0x09: /* RDDST — Read Display Status
                      ILI9341: 1 dummy + 4 status bytes = 5 FIFO entries.
                      Dummy is FIFO[0], status bytes are FIFO[1..4]. */
            lcd->read_fifo[0] = 0x00;  /* dummy */
            lcd->read_fifo[1] = 0x61;  /* status byte 1 (display ON, normal mode) */
            lcd->read_fifo[2] = 0x00;  /* status byte 2 */
            lcd->read_fifo[3] = 0x00;  /* status byte 3 */
            lcd->read_fifo[4] = 0x00;  /* status byte 4 */
            lcd->read_fifo_len = 5;
            lcd->read_fifo_pos = 0;
            break;
        case 0x0A: /* RDDPM — Read Display Power Mode (1 dummy + 1 param) */
            lcd->read_fifo[0] = 0x00;  /* dummy */
            lcd->read_fifo[1] = 0x08;  /* power mode */
            lcd->read_fifo_len = 2;
            lcd->read_fifo_pos = 0;
            break;
        case 0x0B: /* RDDMADCTL (1 dummy + 1 param) */
            lcd->read_fifo[0] = 0x00;
            lcd->read_fifo[1] = lcd->madctl;
            lcd->read_fifo_len = 2;
            lcd->read_fifo_pos = 0;
            break;
        case 0x0C: /* RDDCOLMOD — Read Pixel Format (1 dummy + 1 param) */
            lcd->read_fifo[0] = 0x00;
            lcd->read_fifo[1] = 0x05;  /* 16-bit/pixel */
            lcd->read_fifo_len = 2;
            lcd->read_fifo_pos = 0;
            break;
        case 0x0D: /* RDDIM (1 dummy + 1 param) */
            lcd->read_fifo[0] = 0x00;
            lcd->read_fifo[1] = 0x00;
            lcd->read_fifo_len = 2;
            lcd->read_fifo_pos = 0;
            break;
        case 0x0E: /* RDDSM (1 dummy + 1 param) */
            lcd->read_fifo[0] = 0x00;
            lcd->read_fifo[1] = 0x00;
            lcd->read_fifo_len = 2;
            lcd->read_fifo_pos = 0;
            break;
        case 0x0F: /* RDDSDR (1 dummy + 1 param) */
            lcd->read_fifo[0] = 0x00;
            lcd->read_fifo[1] = 0x00;
            lcd->read_fifo_len = 2;
            lcd->read_fifo_pos = 0;
            break;
        case 0xDA: /* RDID1 (1 dummy + 1 param) */
            lcd->read_fifo[0] = 0x00;
            lcd->read_fifo[1] = 0x00;  /* manufacturer ID */
            lcd->read_fifo_len = 2;
            lcd->read_fifo_pos = 0;
            break;
        case 0xDB: /* RDID2 (1 dummy + 1 param) */
            lcd->read_fifo[0] = 0x00;
            lcd->read_fifo[1] = 0x93;  /* driver version hi */
            lcd->read_fifo_len = 2;
            lcd->read_fifo_pos = 0;
            break;
        case 0xDC: /* RDID3 (1 dummy + 1 param) */
            lcd->read_fifo[0] = 0x00;
            lcd->read_fifo[1] = 0x41;  /* driver version lo */
            lcd->read_fifo_len = 2;
            lcd->read_fifo_pos = 0;
            break;
    }

    if (cmd == 0x2C) {
        lcd->writing_pixels = 1;
        lcd->write_x = lcd->col_start;
        lcd->write_y = lcd->row_start;
        lcd->pixel_byte_count = 0;
    } else if (cmd == 0x3C) {
        lcd->writing_pixels = 1;
        lcd->pixel_byte_count = 0;
    }
}

void lcd_data(LCD_State *lcd, uint8_t byte) {
    lcd->total_data_bytes++;
    if (lcd->writing_pixels) {
        if (lcd->pixel_byte_count & 1) {
            uint16_t rgb565 = ((uint16_t)lcd->pixel_high_byte << 8) | byte;
            /* Always interpret as standard RGB565.  The MADCTL BGR bit (0x08)
               tells the real ILI9341 that the *panel* uses BGR sub-pixel
               ordering — the controller internally compensates so firmware
               always sends standard RGB565 regardless.  The simulator has no
               physical panel, so no swap is needed. */
            uint8_t r = lcd->r_lut[(rgb565 >> 11) & 0x1F];
            uint8_t g = lcd->g_lut[(rgb565 >> 5) & 0x3F];
            uint8_t b = lcd->b_lut[rgb565 & 0x1F];
            int wx = lcd->write_x, wy = lcd->write_y;
            /* ILI9341 GRAM is ALWAYS 240 columns x 320 rows.
               MADCTL bits MY/MX/MV control how firmware addresses map
               to physical GRAM positions (per ILI9341 datasheet §8.12):
               - MV (bit 5): row/column exchange
               - MX (bit 6): column address mirror
               - MY (bit 7): row address mirror
               When MV=1, the roles of MX/MY swap because axes are exchanged. */
            /* ILI9341 GRAM is always 240 cols × 320 rows.
               MV (bit 5) exchanges row/column addressing.
               MX/MY affect scan direction (address counter), NOT physical
               GRAM storage position — the firmware addresses are already
               in the correct GRAM space.  Only MV matters for the
               coordinate swap. */
            int gram_col, gram_row;
            if (lcd->madctl & 0x20) {  /* MV=1: landscape */
                gram_col = wy;  /* landscape Y → GRAM column */
                gram_row = wx;  /* landscape X → GRAM row */
            } else {  /* MV=0: portrait */
                gram_col = wx;
                gram_row = wy;
            }
            if (gram_col >= 0 && gram_col < 240 && gram_row >= 0 && gram_row < 320) {
                int idx = (gram_row * 240 + gram_col) * 3;
                lcd->framebuffer[idx] = r;
                lcd->framebuffer[idx+1] = g;
                lcd->framebuffer[idx+2] = b;
                lcd->dirty = 1;
                lcd->total_pixels_written++;
                /* Debug: count green fills in Out->P1 area (portrait y<120) */
                if (wy < 120 && g > 200 && r < 50 && b < 50)
                    lcd->debug_green_p1_area++;
                /* Debug: count ANY non-black in Out->P1 area */
                if (wy < 120 && (r || g || b))
                    lcd->debug_nonblack_p1_area++;
            }
            wx++;
            if (wx > lcd->col_end) {
                wx = lcd->col_start;
                wy++;
                if (wy > lcd->row_end) wy = lcd->row_start;
            }
            lcd->write_x = wx; lcd->write_y = wy;
        } else {
            lcd->pixel_high_byte = byte;
        }
        lcd->pixel_byte_count++;
    } else {
        if (lcd->param_count < 16) lcd->param_buf[lcd->param_count++] = byte;
        if ((lcd->current_cmd == 0x2A || lcd->current_cmd == 0x2B) && lcd->param_count >= 4)
            lcd_execute_cmd(lcd);
        else if (lcd->current_cmd == 0x36 && lcd->param_count >= 1)
            lcd_execute_cmd(lcd);
        else if (lcd->current_cmd == 0x3A && lcd->param_count >= 1)
            lcd_execute_cmd(lcd);
    }
}
