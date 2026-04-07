/**
 * @file      i2c.c
 * @project   MCB32 Simulator
 * @author    Nils Achermann
 * @date      2026-04-05
 * @license   Apache License 2.0
 * 
 * @brief     I2C 1-2 peripheral stub.
 *
 * Provides enough behavior for firmware to detect "no STMPE811" quickly.
 * The STMPE811 touch controller sits at I2C1 address 0x82.  Since we
 * simulate touch via ADS7846 (SPI on GPIOE), we want the I2C probe to
 * fail with NACK so the library falls through to SPI mode.
 *
 * STM32 I2C register offsets:
 *   0x00 CR1   — control register 1
 *   0x04 CR2   — control register 2
 *   0x08 OAR1  — own address 1
 *   0x0C OAR2  — own address 2
 *   0x10 DR    — data register
 *   0x14 SR1   — status register 1
 *   0x18 SR2   — status register 2
 *   0x1C CCR   — clock control
 *   0x20 TRISE — rise time
 *
 * Key SR1 bits:
 *   bit 0  SB    — Start bit (set after START condition generated)
 *   bit 1  ADDR  — Address sent / matched
 *   bit 2  BTF   — Byte transfer finished
 *   bit 7  TxE   — Data register empty
 *   bit 10 AF    — Acknowledge failure (NACK from slave)
 *
 * @dependencies
 * - ../include/stm32_periph.h
 */
#include "../include/stm32_periph.h"

uint32_t i2c_read(STM32_State *s, int idx, int offset) {
    I2C_Regs *i = &s->i2c[idx];
    switch (offset) {
        case 0x00: return i->CR1;
        case 0x04: return i->CR2;
        case 0x08: return i->OAR1;
        case 0x0C: return i->OAR2;
        case 0x10: return i->DR;
        case 0x14: {
            /* SR1: After START, immediately report SB=1.
               After address write, report AF=1 (no slave ACK).
               This makes every I2C transaction fail fast. */
            uint16_t sr1 = i->SR1;
            /* Clear SB on read (per STM32 reference manual) */
            if (sr1 & 0x0001) i->SR1 &= ~0x0001;
            return sr1;
        }
        case 0x18: return i->SR2;
        case 0x1C: return i->CCR;
        case 0x20: return i->TRISE;
    }
    return 0;
}

void i2c_write(STM32_State *s, int idx, int offset, uint32_t value) {
    I2C_Regs *i = &s->i2c[idx];
    switch (offset) {
        case 0x00: /* CR1 */
            i->CR1 = value & 0xFFFF;
            if (value & 0x0100) {
                /* START condition requested — set SB in SR1 */
                i->SR1 |= 0x0001;  /* SB = 1 */
            }
            if (value & 0x0200) {
                /* STOP condition requested — clear busy */
                i->SR1 = 0;
                i->SR2 &= ~0x0002; /* BUSY = 0 */
            }
            if (value & 0x8000) {
                /* SWRST — software reset */
                i->SR1 = 0;
                i->SR2 = 0;
                i->CR1 &= ~0x8000;
            }
            break;
        case 0x04: i->CR2 = value & 0xFFFF; break;
        case 0x08: i->OAR1 = value & 0xFFFF; break;
        case 0x0C: i->OAR2 = value & 0xFFFF; break;
        case 0x10: /* DR write — slave address or data byte */
            i->DR = value & 0xFF;
            /* After writing address/data, simulate NACK:
               - Clear SB (start bit consumed by address write)
               - Set AF (acknowledge failure — no slave responded)
               - Set TxE (transmit buffer empty)
               This lets the firmware detect "no device at this address". */
            i->SR1 &= ~0x0001;  /* SB = 0 */
            i->SR1 |= 0x0480;   /* AF = 1, TxE = 1 */
            i->SR2 |= 0x0002;   /* BUSY = 1 (transfer in progress) */
            break;
        case 0x1C: i->CCR = value & 0xFFFF; break;
        case 0x20: i->TRISE = value & 0xFFFF; break;
    }
}
