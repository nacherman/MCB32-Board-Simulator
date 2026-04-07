/**
 * @file      usart.c
 * @project   MCB32 Simulator
 * @author    Nils Achermann
 * @date      2026-04-05
 * @license   Apache License 2.0
 * 
 * @brief     USART 1-3 always-ready TX simulation.
 *
 * Simulates basic USART functionality for polling TX ready logic.
 *
 * @dependencies
 * - ../include/stm32_periph.h
 */
#include "../include/stm32_periph.h"

uint32_t usart_read(STM32_State *s, int idx, int offset) {
    USART_Regs *u = &s->usart[idx];
    switch (offset) {
        case 0x00: return u->SR | 0x00C0; /* TXE=1, TC=1 always (instant TX) */
        case 0x04: return u->DR;
        case 0x08: return u->BRR;
        case 0x0C: return u->CR1;
        case 0x10: return u->CR2;
        case 0x14: return u->CR3;
        default: return 0;
    }
}

void usart_write(STM32_State *s, int idx, int offset, uint32_t value) {
    USART_Regs *u = &s->usart[idx];
    switch (offset) {
        case 0x00: u->SR = value & 0xFFFF; break;
        case 0x04: u->DR = value & 0x01FF; break;
        case 0x08: u->BRR = value & 0xFFFF; break;
        case 0x0C: u->CR1 = value & 0xFFFF; break;
        case 0x10: u->CR2 = value & 0xFFFF; break;
        case 0x14: u->CR3 = value & 0xFFFF; break;
    }
}
