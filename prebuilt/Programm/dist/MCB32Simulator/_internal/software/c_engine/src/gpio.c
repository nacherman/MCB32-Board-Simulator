/**
 * @file      gpio.c
 * @project   MCB32 Simulator
 * @author    Nils Achermann
 * @date      2026-04-05
 * @license   Apache License 2.0
 * 
 * @brief     GPIO A-E peripheral and SPI bit-bang detection.
 *
 * Implements GPIO A-E peripheral behavior + ADS7846/LCD SPI bit-bang detection.
 *
 * @dependencies
 * - ../include/stm32_periph.h
 */
#include "../include/stm32_periph.h"

uint16_t gpio_output_mask(GPIO_Regs *g) {
    uint16_t mask = 0;
    for (int i = 0; i < 8; i++) {
        if ((g->CRL >> (i*4)) & 0x3) mask |= (1 << i);
        if ((g->CRH >> (i*4)) & 0x3) mask |= (1 << (i+8));
    }
    return mask;
}

uint32_t gpio_read(STM32_State *s, int port, int offset) {
    GPIO_Regs *g = &s->gpio[port];
    switch (offset) {
        case 0x00: return g->CRL;
        case 0x04: return g->CRH;
        case 0x08: { /* IDR — mode-dependent, with pull-up/pull-down simulation.
            On real STM32: input pins with CNF=10 + ODR=1 have internal pull-UP
            (IDR reads 1 when pin is not externally driven).  CNF=10 + ODR=0 is
            pull-DOWN.  This is critical for GPIOC 0-7 (P0 inputs) which the
            proprietary library configures with pull-ups. */
            uint16_t omask = gpio_output_mask(g);
            uint16_t ext = s->gpio_ext_input[port];
            /* For each INPUT pin, check if pull-up is configured */
            for (int i = 0; i < 16; i++) {
                if (omask & (1 << i)) continue; /* output pin — skip */
                uint32_t cr = (i < 8) ? g->CRL : g->CRH;
                int shift = (i % 8) * 4;
                int mode = (cr >> shift) & 0x3;
                int cnf = (cr >> (shift + 2)) & 0x3;
                if (mode == 0 && cnf == 2) {
                    /* Input with pull-up/pull-down (CNF=10, MODE=00) */
                    if (g->ODR & (1 << i)) {
                        /* ODR=1 selects pull-UP: pin defaults HIGH.
                           But if an external device is actively driving
                           this pin (e.g. touch PEN#), ext_input is
                           authoritative — don't override it. */
                        if (!(s->gpio_ext_drive[port] & (1 << i)))
                            ext |= (1 << i);
                    }
                    /* ODR=0 selects pull-DOWN: ext_input stays as-is (default 0) */
                }
            }
            return (ext & ~omask) | (g->ODR & omask);
        }
        case 0x0C: return g->ODR;
        case 0x10: return 0; /* BSRR write-only */
        case 0x14: return 0; /* BRR write-only */
        case 0x18: return g->LCKR;
    }
    return 0;
}

void gpio_write(STM32_State *s, int port, int offset, uint32_t value) {
    GPIO_Regs *g = &s->gpio[port];
    /* Save ODR before this write for touch MOSI sampling.
       On real hardware, MOSI is latched by the ADS7846 at the rising SCK edge.
       The firmware may clear MOSI in the same ODR write that sets SCK HIGH
       (it's safe because the slave already latched the data). We must sample
       MOSI from the state BEFORE the rising edge. */
    uint16_t odr_before = g->ODR;
    switch (offset) {
        case 0x00: g->CRL = value; break;
        case 0x04: g->CRH = value; break;
        case 0x0C: g->ODR = value & 0xFFFF; break;
        case 0x10: /* BSRR */
            g->ODR = (g->ODR | (value & 0xFFFF)) & ~((value >> 16) & 0xFFFF);
            break;
        case 0x14: /* BRR */
            g->ODR &= ~(value & 0xFFFF);
            break;
        case 0x18: g->LCKR = value; break;
    }

    /* Touch controller on GPIOE: ADS7846 bit-bang SPI model.
       Per ADS7846 datasheet: DIN latched on rising DCLK, DOUT shifts on falling.
       The proprietary library sends a dummy clock with DIN=LOW before the
       Start bit. The ADS7846 ignores all clocks until it sees DIN=HIGH (Start).
       Our model: detect CS edges FIRST (so skip_first is set before the
       simultaneous rising edge), then process clock edges. */
    if (port == 4) { /* GPIOE */
        Touch_State *t = &s->touch;
        uint8_t sck = (g->ODR >> 7) & 1;  /* PE7 = SCK */
        uint8_t cs  = (g->ODR >> 6) & 1;  /* PE6 = CS# */

        /* Detect CS edges BEFORE clock processing. */
        if (cs == 0 && t->cs_last == 1) {
            /* CS just asserted — reset state, wait for start bit */
            t->cs_asserts++;
            t->bit_count = 0;
            t->cmd = 0;
            t->response_bits = 0;
            t->awaiting_start = 1;
        }
        if (cs == 1 && t->cs_last == 0) {
            /* CS just released — reset everything */
            t->bit_count = 0;
            t->cmd = 0;
            t->response_bits = 0;
            t->awaiting_start = 0;
        }
        t->cs_last = cs;

        /* ADS7846 SPI timing (per datasheet):
           - DOUT (MISO) shifts on FALLING DCLK edge
           - DIN  (MOSI) latched on RISING DCLK edge
           - Host samples DOUT on RISING edge (data was set on prev falling)
           Split the logic: output MISO on falling, read MOSI on rising. */

        /* SCK FALLING edge: shift out next MISO response bit */
        if (cs == 0 && sck == 0 && t->sck_last == 1) {
            if (t->response_bits > 0) {
                uint8_t bit = (t->response >> (t->response_bits - 1)) & 1;
                if (bit)
                    s->gpio_ext_input[4] |= (1 << 4);
                else
                    s->gpio_ext_input[4] &= ~(1 << 4);
                t->response_bits--;
            } else {
                s->gpio_ext_input[4] &= ~(1 << 4);
            }
        }

        /* SCK RISING edge: latch MOSI input bit, process commands */
        if (cs == 0 && sck == 1 && t->sck_last == 0) {
            t->rising_edges++;
            t->last_odr_at_edge = odr_before;

            /* Read MOSI (use odr_before for correct timing — MOSI was set
               before this GPIO write that raises SCK) */
            uint8_t mosi = (odr_before >> 5) & 1;

            /* ADS7846 start-bit detection: per datasheet, the controller
               ignores all clocks while DIN=0 after CS assertion.  Only when
               DIN=1 (the Start bit) does it begin latching the control byte.
               This correctly handles firmware that sends 0, 1, or N dummy
               clocks with DIN=0 before the command. */
            if (t->awaiting_start) {
                if (!mosi) {
                    /* DIN=0 before start bit — ignore this clock */
                    t->sck_last = sck;
                    goto touch_sck_done;
                }
                /* DIN=1 — this IS the start bit. Begin latching. */
                t->awaiting_start = 0;
                t->bit_count = 0;
                t->cmd = 0;
            }

            t->cmd = (t->cmd << 1) | mosi;
            t->bit_count++;
            t->debug_bit_count = t->bit_count;

            /* After 8 bits we have a complete control byte */
            if (t->bit_count == 8) {
                uint8_t cmd = t->cmd & 0xFF;
                t->last_cmd_byte = cmd;
                /* cmd must have start bit (bit 7) set — guaranteed by our
                   start-bit detection above, but check anyway */
                if (cmd & 0x80) {
                    int ch = (cmd >> 4) & 0x07;
                    if (ch == 1) { t->response = t->raw_y; t->last_raw_y_sent = t->raw_y; }
                    else if (ch == 5) { t->response = t->raw_x; t->last_raw_x_sent = t->raw_x; }
                    else t->response = 0;
                    t->response_bits = 13;
                    t->commands_decoded++;
                    t->cmd_trace[t->cmd_trace_idx & 15] =
                        ((uint32_t)cmd << 24) | ((uint32_t)ch << 20) |
                        ((uint32_t)(t->response & 0xFFF) << 4);
                    t->cmd_trace_idx++;
                }
                /* Reset for next command (ADS7846 re-enters start-bit
                   detection after each control byte) */
                t->awaiting_start = 1;
                t->bit_count = 0;
                t->cmd = 0;
            }
        }
        touch_sck_done:
        t->sck_last = sck;
    }

    /* LCD 9-bit SPI on GPIOC: detect manual DC clock pulse */
    if (port == 2) { /* GPIOC */
        LCD_SPI_State *ls = &s->lcd_spi;
        uint8_t sck = (g->ODR >> 10) & 1; /* PC10 = SCK */
        uint8_t cs  = (g->ODR >> 8) & 1;  /* PC8 = CS# */

        if (sck == 1 && ls->sck_last == 0 && cs == 0) {
            /* Rising edge: capture MOSI (PC12) as DC indicator.
               Use odr_before in case firmware clears MOSI in same write as SCK.
               This is the "9-bit SPI" protocol used by the proprietary library. */
            ls->pending_dc = (odr_before >> 12) & 1;
            ls->dc_valid = 1;
            s->dc_edge_count++;
            if (ls->pending_dc) s->dc_edge_data++;
            else                s->dc_edge_cmd++;
        }
        ls->sck_last = sck;
        ls->cs_last = cs;
    }
}
