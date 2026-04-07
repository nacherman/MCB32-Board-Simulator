/**
 * @file      timer.c
 * @project   MCB32 Simulator
 * @author    Nils Achermann
 * @date      2026-04-05
 * @license   Apache License 2.0
 * 
 * @brief     Timers TIM1-4 simulation.
 *
 * Simulates timers TIM1-4 functionality with lazy counter updates.
 *
 * @dependencies
 * - ../include/stm32_periph.h
 */
#include "../include/stm32_periph.h"

void tim_update_cnt(STM32_State *s, int idx) {
    TIM_Regs *tim = &s->tim[idx];
    if (!(tim->CR1 & 0x01)) return; /* Not enabled */
    if (tim->ARR == 0) return;
    uint64_t elapsed = s->ticks - s->tim_base_tick[idx];
    uint32_t prescaled = (uint32_t)(elapsed / (tim->PSC + 1));
    uint16_t new_cnt = (uint16_t)(prescaled % (tim->ARR + 1));
    if (prescaled >= (tim->ARR + 1)) {
        tim->SR |= 0x0001; /* UIF */
        s->tim_base_tick[idx] = s->ticks; /* Reset base */
    }
    tim->CNT = new_cnt;
}

uint32_t tim_read(STM32_State *s, int idx, int offset) {
    TIM_Regs *tim = &s->tim[idx];
    if (offset == 0x24) { /* CNT */
        tim_update_cnt(s, idx);
        return tim->CNT;
    }
    if (offset == 0x10) { /* SR */
        tim_update_cnt(s, idx);
        return tim->SR;
    }
    /* Generic register read */
    return *(uint16_t*)((uint8_t*)tim + offset);
}

void tim_write(STM32_State *s, int idx, int offset, uint32_t value) {
    TIM_Regs *tim = &s->tim[idx];
    switch (offset) {
        case 0x00: /* CR1 */
            tim->CR1 = value & 0xFFFF;
            if (value & 0x01) s->tim_base_tick[idx] = s->ticks;
            break;
        case 0x0C: tim->DIER = value & 0xFFFF; break;
        case 0x10: tim->SR &= ~(value & 0xFFFF); break; /* Write 0 to clear */
        case 0x24: tim->CNT = value & 0xFFFF; s->tim_base_tick[idx] = s->ticks; break;
        case 0x28: tim->PSC = value & 0xFFFF; break;
        case 0x2C: tim->ARR = value & 0xFFFF; break;
        default: *(uint16_t*)((uint8_t*)tim + offset) = value & 0xFFFF; break;
    }
}
