/**
 * @file      debug.c
 * @project   MCB32 Simulator
 * @author    Nils Achermann
 * @date      2026-04-05
 * @license   Apache License 2.0
 * 
 * @brief     Diagnostic and debug query functions.
 *
 * Contains functions for querying simulator state, LCD diagnostics,
 * frame buffer statistics, and memory extraction.
 *
 * @dependencies
 * - ../include/stm32_periph.h
 */
#include "../include/stm32_periph.h"

/* Count pixels that are NOT pure black (0,0,0) — tells us if fills were drawn */
EXPORT int stm32_count_nonblack_pixels(STM32_State *s) {
    int count = 0;
    /* Physical GRAM is always 240 cols × 320 rows = 76800 pixels regardless
       of MADCTL orientation.  Scan the whole buffer. */
    uint8_t *fb = s->lcd.framebuffer;
    for (int i = 0; i < 240 * 320; i++) {
        if (fb[i*3] || fb[i*3+1] || fb[i*3+2])
            count++;
    }
    return count;
}

/* Get RGB888 packed pixel at physical GRAM coordinates (col=0-239, row=0-319).
   The physical GRAM is always stored as fb[(row*240+col)*3] regardless of MADCTL.
   Returns 0xFF000000 for out-of-bounds. */
EXPORT uint32_t stm32_get_pixel(STM32_State *s, int col, int row) {
    if (col < 0 || col >= 240 || row < 0 || row >= 320)
        return 0xFF000000;
    int idx = (row * 240 + col) * 3;
    return ((uint32_t)s->lcd.framebuffer[idx]   << 16) |
           ((uint32_t)s->lcd.framebuffer[idx+1] <<  8) |
            (uint32_t)s->lcd.framebuffer[idx+2];
}

/* Get GPIO ODR from C engine for any port (0=A … 4=E) */
EXPORT uint32_t stm32_get_gpio_odr(STM32_State *s, int port) {
    if (port < 0 || port >= 5) return 0;
    return s->gpio[port].ODR;
}

/* LCD debug state */
EXPORT uint32_t stm32_get_lcd_debug(STM32_State *s, int field) {
    switch (field) {
        case 0: return s->lcd.madctl;
        case 1: return s->lcd.width;
        case 2: return s->lcd.height;
        case 3: return s->lcd.current_cmd;
        case 4: return s->lcd.writing_pixels;
        case 5: return s->lcd_spi.pending_dc;
        case 6: return s->lcd.col_start;
        case 7: return s->lcd.col_end;
        case 8: return s->lcd.row_start;
        case 9: return s->lcd.row_end;
        case 10: return s->lcd.read_fifo_pos;
        case 11: return s->lcd.read_fifo_len;
        case 12: return s->lcd.total_pixels_written;
        case 13: return s->lcd.total_commands;
        case 14: return s->lcd.total_data_bytes;
        case 15: {  /* Last 16 commands as packed 4 bytes */
            int i = s->lcd.last_cmd_idx;
            return (s->lcd.last_cmds[(i-1) & 0xF] << 24) |
                   (s->lcd.last_cmds[(i-2) & 0xF] << 16) |
                   (s->lcd.last_cmds[(i-3) & 0xF] << 8) |
                    s->lcd.last_cmds[(i-4) & 0xF];
        }
        /* LCD P1 area debug */
        case 57: return s->lcd.debug_green_p1_area;
        case 58: return s->lcd.debug_nonblack_p1_area;
        /* SPI3 / periph debug counters */
        case 50: return s->spi3_dr_write_count;
        case 51: return s->periph_write_count;
        case 52: return s->spi[2].CR1;  /* SPI3 CR1 */
        case 53: return s->spi[2].SR;   /* SPI3 SR */
        case 54: return s->lcd_spi.dc_valid;
        case 55: return s->gpio[2].ODR; /* GPIOC ODR */
        case 56: return s->lcd_spi.pending_dc;
        /* Touch debug fields */
        case 16: return s->touch.rising_edges;
        case 17: return s->touch.commands_decoded;
        case 18: return s->touch.cs_asserts;
        case 19: return (s->touch.last_raw_x_sent << 16) | s->touch.last_raw_y_sent;
        case 20: return s->touch.pressed;
        case 21: return (s->touch.raw_x << 16) | s->touch.raw_y;
        case 22: return (s->touch.last_cmd_byte << 16) | s->touch.debug_bit_count;
        case 23: return s->touch.last_odr_at_edge;
        case 24: return s->touch.cmd_trace_idx; /* number of traced commands */
        /* Command trace: field 25-40 = cmd_trace[0]-cmd_trace[15] */
        case 25: case 26: case 27: case 28: case 29: case 30: case 31: case 32:
        case 33: case 34: case 35: case 36: case 37: case 38: case 39: case 40:
            return s->touch.cmd_trace[field - 25];
        /* RDDID / FIFO debug */
        case 60: return s->lcd.rddid_cmd_count;
        case 61: return s->lcd.fifo_bytes_served;
        case 62: return s->lcd.fifo_served_idx;
        /* Last 8 FIFO bytes served: fields 63-70 */
        case 63: case 64: case 65: case 66: case 67: case 68: case 69: case 70:
            return s->lcd.fifo_last_served[field - 63];
        /* SPI3 DC routing counters: fields 71-77 */
        case 71: return s->spi3_dc0_cmd_count;    /* SPI3→cmd (dc=0) */
        case 72: return s->spi3_dc1_data_count;   /* SPI3→data (dc=1) */
        case 73: return s->spi3_fallback_count;   /* PC9 fallback (dc_valid=0) */
        case 74: return s->spi3_fifo_count;       /* FIFO-path writes */
        /* GPIO DC edge counters: fields 75-77 */
        case 75: return s->dc_edge_count;         /* total PC10 rising edges w/ CS=0 */
        case 76: return s->dc_edge_cmd;           /* edges with DC=0 (command) */
        case 77: return s->dc_edge_data;          /* edges with DC=1 (data) */
        /* Per-ID-command counters: fields 78-81 */
        case 78: return s->rdid1_cmd_count;       /* 0xDA RDID1 */
        case 79: return s->rdid2_cmd_count;       /* 0xDB RDID2 */
        case 80: return s->rdid3_cmd_count;       /* 0xDC RDID3 */
        case 81: return s->rddst_cmd_count;       /* 0x09 RDDST */
        default: return 0xDEADBEEF;
    }
}

/* Scan a rectangular region and return the count of pixels matching an RGB888 mask.
   Useful to check: "how many green pixels are in the LED box area?" */
/* Count pixels matching a color range in a physical GRAM region.
   col0/col1 are GRAM column indices (0-239), row0/row1 are row indices (0-319).
   Coordinates are always physical GRAM regardless of MADCTL orientation. */
EXPORT int stm32_count_color_in_region(STM32_State *s,
                                        int col0, int row0, int col1, int row1,
                                        uint8_t r_min, uint8_t r_max,
                                        uint8_t g_min, uint8_t g_max,
                                        uint8_t b_min, uint8_t b_max) {
    int count = 0;
    for (int row = row0; row <= row1 && row < 320; row++) {
        for (int col = col0; col <= col1 && col < 240; col++) {
            if (col < 0 || row < 0) continue;
            int idx = (row * 240 + col) * 3;
            uint8_t r = s->lcd.framebuffer[idx];
            uint8_t g = s->lcd.framebuffer[idx+1];
            uint8_t b = s->lcd.framebuffer[idx+2];
            if (r >= r_min && r <= r_max &&
                g >= g_min && g <= g_max &&
                b >= b_min && b <= b_max)
                count++;
        }
    }
    return count;
}
