/**
 * @file      adc.c
 * @project   MCB32 Simulator
 * @author    Nils Achermann
 * @date      2026-04-05
 * @license   Apache License 2.0
 * 
 * @brief     ADC 1-2 peripheral simulation.
 *
 * Simulates ADC 1-2 peripheral behavior with lazy EOC timing.
 *
 * @dependencies
 * - ../include/stm32_periph.h
 */
#include "../include/stm32_periph.h"

uint32_t adc_read(STM32_State *s, int idx, int offset) {
    ADC_Regs *adc = &s->adc[idx];
    /* Lazy: check conversion complete */
    if (s->ticks >= s->adc_conv_end[idx]) {
        adc->SR |= 0x02; /* EOC */
    }
    switch (offset) {
        case 0x00: return adc->SR;
        case 0x04: return adc->CR1;
        case 0x08: return adc->CR2;
        case 0x0C: return adc->SMPR1;
        case 0x10: return adc->SMPR2;
        case 0x2C: return adc->SQR1;
        case 0x30: return adc->SQR2;
        case 0x34: return adc->SQR3;
        case 0x4C: { /* DR */
            adc->SR &= ~0x02; /* Clear EOC on read */
            int ch = adc->SQR3 & 0x1F;
            if (ch < 16) return s->adc_values[ch];
            return 0;
        }
        default: return ((uint32_t*)adc)[offset/4];
    }
}

void adc_write(STM32_State *s, int idx, int offset, uint32_t value) {
    ADC_Regs *adc = &s->adc[idx];
    switch (offset) {
        case 0x00: adc->SR = adc->SR & ~(value & 0x1F); break; /* Write 0 to clear flags */
        case 0x04: adc->CR1 = value; break;
        case 0x08:
            adc->CR2 = value;
            if (value & 0x01) { /* ADON */
                /* Start conversion — set completion time */
                s->adc_conv_end[idx] = s->ticks + 200; /* ~200 cycles for conversion */
            }
            if (value & 0x00400000) { /* SWSTART */
                s->adc_conv_end[idx] = s->ticks + 200;
                adc->SR &= ~0x02; /* Clear EOC */
            }
            break;
        case 0x2C: adc->SQR1 = value; break;
        case 0x34: adc->SQR3 = value; break;
        default: ((uint32_t*)adc)[offset/4] = value; break;
    }
}
