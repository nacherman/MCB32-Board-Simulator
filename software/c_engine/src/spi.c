/**
 * @file      spi.c
 * @project   MCB32 Simulator
 * @author    Nils Achermann
 * @date      2026-04-05
 * @license   Apache License 2.0
 * 
 * @brief     SPI 1-3 peripheral simulation.
 *
 * Simulated SPI behavior where SPI3 specifically routes to the ILI9341 LCD model.
 *
 * @dependencies
 * - ../include/stm32_periph.h
 */
#include "../include/stm32_periph.h"

/* Save/restore LCD SPI DC state across interrupt delivery.
   On real hardware, the 9-bit DC pulse is physically clocked out
   before SysTick fires, so the interrupt can't corrupt it.  In our
   simulation the dc_valid/pending_dc are software state that the
   ISR's own SPI writes consume/overwrite.  Save before delivering
   SysTick, restore when the ISR returns (EXC_RETURN). */
EXPORT void stm32_save_lcd_spi_state(STM32_State *s) {
    s->lcd_spi.saved_dc_valid   = s->lcd_spi.dc_valid;
    s->lcd_spi.saved_pending_dc = s->lcd_spi.pending_dc;
    /* Save and clear the read-back FIFO so the ISR's own SPI writes
       don't drain bytes belonging to the interrupted code's read
       sequence (e.g. RDDID response bytes that were queued but not
       yet consumed when SysTick fired). */
    s->lcd_spi.saved_read_fifo_pos = s->lcd.read_fifo_pos;
    s->lcd_spi.saved_read_fifo_len = s->lcd.read_fifo_len;
    memcpy(s->lcd_spi.saved_read_fifo, s->lcd.read_fifo, 8);
    s->lcd.read_fifo_len = 0;  /* ISR sees an empty FIFO */
    s->lcd.read_fifo_pos = 0;
}
EXPORT void stm32_restore_lcd_spi_state(STM32_State *s) {
    s->lcd_spi.dc_valid   = s->lcd_spi.saved_dc_valid;
    s->lcd_spi.pending_dc = s->lcd_spi.saved_pending_dc;
    /* Restore the read FIFO so the main code can still consume any
       response bytes that were pending when the ISR fired. */
    s->lcd.read_fifo_pos = s->lcd_spi.saved_read_fifo_pos;
    s->lcd.read_fifo_len = s->lcd_spi.saved_read_fifo_len;
    memcpy(s->lcd.read_fifo, s->lcd_spi.saved_read_fifo, 8);
}

uint32_t spi_read(STM32_State *s, int idx, int offset) {
    SPI_Regs *spi = &s->spi[idx];
    /* SPI transfers complete within a few clock cycles on real hardware.
       Since our tick counter only advances between batches, just immediately
       mark any pending transfer as complete when SR is read. This matches
       real hardware behavior where the polling loop sees TXE=1 after a
       few iterations (the transfer completed during the loop iterations).
       CRITICAL: RXNE must also be set — firmware polls RXNE to know when
       received data is available in DR (e.g. RDDID read-back).  Without
       RXNE the library's LCD ID check fails, LCD init is marked incomplete,
       and SetTouchP0 never runs → P0 buttons disabled. */
    if (offset == 0x08) { /* SR read */
        spi->SR |= 0x0003;   /* TXE = 1, RXNE = 1 (transfer complete) */
        spi->SR &= ~0x0080;  /* BSY = 0 (not busy) */
    }
    switch (offset) {
        case 0x00: return spi->CR1;
        case 0x04: return spi->CR2;
        case 0x08: return spi->SR;
        case 0x0C: {
            /* Reading DR clears RXNE — received data has been consumed.
               This matches real STM32 SPI behavior. */
            spi->SR &= ~0x0001;  /* RXNE = 0 */
            return spi->DR;
        }
        case 0x10: return spi->CRCPR;
        default: return 0;
    }
}

void spi_write(STM32_State *s, int idx, int offset, uint32_t value) {
    SPI_Regs *spi = &s->spi[idx];
    switch (offset) {
        case 0x00: spi->CR1 = value & 0xFFFF; break;
        case 0x04: spi->CR2 = value & 0xFFFF; break;
        case 0x0C: { /* DR write — initiate transfer */
            if (idx == 2) s->spi3_dr_write_count++;
            spi->DR = value & 0xFFFF;
            spi->SR &= ~0x0002; /* Clear TXE */
            spi->SR |= 0x0080;  /* Set BSY */
            /* Calculate transfer end time */
            int br = (spi->CR1 >> 3) & 0x7;
            uint32_t divider = 2u << br;
            uint32_t bits = (spi->CR1 & 0x0800) ? 16 : 8;
            s->spi_xfer_end[idx] = s->ticks + divider * bits;
            /* Route SPI3 data to LCD.
               Two DC detection methods (matching real hardware options):
               1) 9-bit SPI: proprietary lib bit-bangs DC on PC12 + SCK pulse on PC10
                  → lcd_spi.dc_valid is set, use lcd_spi.pending_dc
               2) Separate DC pin: PC9 (GPIO output) set before SPI transfer
                  → standard approach per ET-STM32F schematic
               Priority: use GPIO pulse if available, else fall back to PC9 state. */
            if (idx == 2) {
                uint8_t byte = value & 0xFF;
                /* If LCD has pending read response, this write is just clocking data.
                   Do NOT pass it to lcd_command/data to avoid resetting writing_pixels. */
                if (s->lcd.read_fifo_pos < s->lcd.read_fifo_len) {
                    uint8_t fb = s->lcd.read_fifo[s->lcd.read_fifo_pos++];
                    spi->DR = fb;
                    s->lcd.fifo_last_served[s->lcd.fifo_served_idx & 7] = fb;
                    s->lcd.fifo_served_idx++;
                    s->lcd.fifo_bytes_served++;
                    s->spi3_fifo_count++;
                } else {
                    int dc;
                    if (s->lcd_spi.dc_valid) {
                        dc = s->lcd_spi.pending_dc;
                        s->lcd_spi.dc_valid = 0;  /* Consumed */
                    } else {
                        /* Read PC9 (GPIOC ODR bit 9) directly */
                        dc = (s->gpio[2].ODR >> 9) & 1;
                        s->spi3_fallback_count++;
                    }
                    if (dc) {
                        lcd_data(&s->lcd, byte);
                        s->spi3_dc1_data_count++;
                    } else {
                        lcd_command(&s->lcd, byte);
                        s->spi3_dc0_cmd_count++;
                        /* Per-command counters for read-ID commands */
                        if (byte == 0x09) s->rddst_cmd_count++;
                        if (byte == 0xDA) s->rdid1_cmd_count++;
                        if (byte == 0xDB) s->rdid2_cmd_count++;
                        if (byte == 0xDC) s->rdid3_cmd_count++;
                    }
                }
            }
            break;
        }
        case 0x10: spi->CRCPR = value & 0xFFFF; break;
    }
}
