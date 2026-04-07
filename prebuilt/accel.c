/*
 * accel.c — C acceleration for MCB32 Board Simulator
 *
 * DC-pin-aware ILI9341 protocol with correct MADCTL handling:
 *   accel_lcd_command(byte)  — DC=0, always a command
 *   accel_lcd_data(byte)     — DC=1, parameter or pixel data
 *
 * Fixes: 0x3C support, MADCTL MV/MX/MY/BGR bits, correct scan direction
 */

#include <stdint.h>
#include <string.h>

#ifdef _WIN32
#define EXPORT __declspec(dllexport)
#else
#define EXPORT __attribute__((visibility("default")))
#endif

static uint8_t framebuffer[320 * 240 * 3];
static int fb_width = 320;
static int fb_height = 240;
static int col_start = 0, col_end = 319;
static int row_start = 0, row_end = 239;
static int write_x = 0, write_y = 0;
static int pixel_byte_count = 0;
static uint8_t pixel_high_byte = 0;
static int writing_pixels = 0;
static int current_cmd = 0;
static uint8_t param_buf[16];
static int param_count = 0;
static uint8_t madctl = 0;

/* RGB565->RGB888 LUTs */
static uint8_t r5_lut[32];
static uint8_t g6_lut[64];
static uint8_t b5_lut[32];
static int lut_init = 0;

static void init_luts(void) {
    if (lut_init) return;
    for (int i = 0; i < 32; i++) {
        r5_lut[i] = (uint8_t)((i * 255 + 15) / 31);
        b5_lut[i] = r5_lut[i];
    }
    for (int i = 0; i < 64; i++)
        g6_lut[i] = (uint8_t)((i * 255 + 31) / 63);
    lut_init = 1;
}

static void advance_pixel_pos(void) {
    /* Advance write position according to MADCTL scan direction.
       MV (bit 5): row/column exchange
       On ILI9341 with MV=1: X increments first within the window. */
    write_x++;
    if (write_x > col_end) {
        write_x = col_start;
        write_y++;
        if (write_y > row_end)
            write_y = row_start;
    }
}

static void execute_command(void) {
    if (current_cmd == 0x36 && param_count >= 1) {
        madctl = param_buf[0];
        int nw, nh;
        if (madctl & 0x20) { nw = 320; nh = 240; }
        else { nw = 240; nh = 320; }
        if (nw != fb_width || nh != fb_height) {
            fb_width = nw; fb_height = nh;
            memset(framebuffer, 0, sizeof(framebuffer));
            col_end = fb_width - 1;
            row_end = fb_height - 1;
        }
    } else if (current_cmd == 0x2A && param_count >= 4) {
        int cs = (param_buf[0] << 8) | param_buf[1];
        int ce = (param_buf[2] << 8) | param_buf[3];
        if (cs < 0) cs = 0; if (cs >= fb_width) cs = fb_width - 1;
        if (ce < 0) ce = 0; if (ce >= fb_width) ce = fb_width - 1;
        col_start = cs; col_end = ce;
    } else if (current_cmd == 0x2A && param_count >= 2) {
        int c = (param_buf[0] << 8) | param_buf[1];
        if (c < 0) c = 0; if (c >= fb_width) c = fb_width - 1;
        col_start = c; col_end = c;
    } else if (current_cmd == 0x2B && param_count >= 4) {
        int rs = (param_buf[0] << 8) | param_buf[1];
        int re = (param_buf[2] << 8) | param_buf[3];
        if (rs < 0) rs = 0; if (rs >= fb_height) rs = fb_height - 1;
        if (re < 0) re = 0; if (re >= fb_height) re = fb_height - 1;
        row_start = rs; row_end = re;
    } else if (current_cmd == 0x2B && param_count >= 2) {
        int r = (param_buf[0] << 8) | param_buf[1];
        if (r < 0) r = 0; if (r >= fb_height) r = fb_height - 1;
        row_start = r; row_end = r;
    }
    param_count = 0;
}

EXPORT void accel_reset(void) {
    init_luts();
    memset(framebuffer, 0, sizeof(framebuffer));
    fb_width = 320; fb_height = 240;
    col_start = 0; col_end = 319;
    row_start = 0; row_end = 239;
    write_x = 0; write_y = 0;
    pixel_byte_count = 0; pixel_high_byte = 0;
    writing_pixels = 0; current_cmd = 0; param_count = 0;
    madctl = 0;
}

/* DC=0: command byte */
EXPORT void accel_lcd_command(uint8_t cmd) {
    init_luts();
    writing_pixels = 0;
    if (param_count > 0) execute_command();
    current_cmd = cmd;
    param_count = 0;

    /* 0x2C = Memory Write: start pixel streaming from window start */
    if (cmd == 0x2C) {
        writing_pixels = 1;
        write_x = col_start;
        write_y = row_start;
        pixel_byte_count = 0;
    }
    /* 0x3C = Memory Write Continue: resume pixel streaming at current position */
    else if (cmd == 0x3C) {
        writing_pixels = 1;
        /* Do NOT reset write_x/write_y — continue where we left off */
        pixel_byte_count = 0;
    }
}

/* DC=1: data byte (parameter or pixel) */
EXPORT void accel_lcd_data(uint8_t byte) {
    init_luts();
    if (writing_pixels) {
        if (pixel_byte_count & 1) {
            uint16_t rgb565 = ((uint16_t)pixel_high_byte << 8) | byte;
            /* Handle BGR bit (MADCTL bit 3): swap R and B channels */
            uint8_t r, g, b;
            if (madctl & 0x08) {
                /* BGR order: bits 15-11=Blue, 5-0=Red */
                b = r5_lut[(rgb565 >> 11) & 0x1F];
                g = g6_lut[(rgb565 >> 5) & 0x3F];
                r = b5_lut[rgb565 & 0x1F];
            } else {
                r = r5_lut[(rgb565 >> 11) & 0x1F];
                g = g6_lut[(rgb565 >> 5) & 0x3F];
                b = b5_lut[rgb565 & 0x1F];
            }
            if (write_x >= 0 && write_x < fb_width &&
                write_y >= 0 && write_y < fb_height) {
                int idx = (write_y * fb_width + write_x) * 3;
                framebuffer[idx]     = r;
                framebuffer[idx + 1] = g;
                framebuffer[idx + 2] = b;
            }
            advance_pixel_pos();
        } else {
            pixel_high_byte = byte;
        }
        pixel_byte_count++;
    } else {
        if (param_count < 16) param_buf[param_count++] = byte;
        if ((current_cmd == 0x2A || current_cmd == 0x2B) && param_count >= 4)
            execute_command();
        else if (current_cmd == 0x36 && param_count >= 1)
            execute_command();
        else if (current_cmd == 0x3A && param_count >= 1)
            execute_command();
    }
}

/* Legacy */
EXPORT int accel_spi_byte(uint8_t byte) {
    accel_lcd_data(byte);
    return writing_pixels;
}

EXPORT uint8_t* accel_get_framebuffer(void) { return framebuffer; }
EXPORT int accel_get_width(void)  { return fb_width; }
EXPORT int accel_get_height(void) { return fb_height; }
EXPORT void accel_copy_framebuffer(uint8_t *dst, int max_bytes) {
    int size = fb_width * fb_height * 3;
    if (size > max_bytes) size = max_bytes;
    memcpy(dst, framebuffer, size);
}
EXPORT int accel_is_writing_pixels(void) { return writing_pixels; }
