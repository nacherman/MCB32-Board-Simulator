/**
 * @file      system.c
 * @project   MCB32 Simulator
 * @author    Nils Achermann
 * @date      2026-04-05
 * @license   Apache License 2.0
 * 
 * @brief     Core system peripherals and bit-band resolver.
 *
 * Simulates RCC, SysTick, NVIC, SCB, EXTI, AFIO, and the bit-band resolver.
 *
 * @dependencies
 * - ../include/stm32_periph.h
 */
#include "../include/stm32_periph.h"

/* ============================================================================
 * RCC Implementation
 * ============================================================================ */

uint32_t rcc_read(STM32_State *s, int offset) {
    uint32_t *regs = (uint32_t*)&s->rcc;
    if (offset / 4 < sizeof(RCC_Regs) / 4)
        return regs[offset / 4];
    return 0;
}

void rcc_write(STM32_State *s, int offset, uint32_t value) {
    RCC_Regs *r = &s->rcc;
    switch (offset) {
        case 0x00: /* CR */
            r->CR = value;
            /* Instantly set ready flags for enabled oscillators */
            if (value & 0x00000001) r->CR |= 0x00000002; /* HSIRDY */
            if (value & 0x00010000) r->CR |= 0x00020000; /* HSERDY */
            if (value & 0x01000000) r->CR |= 0x02000000; /* PLLRDY */
            if (value & 0x04000000) r->CR |= 0x08000000; /* PLL2RDY */
            if (value & 0x10000000) r->CR |= 0x20000000; /* PLL3RDY */
            break;
        case 0x04: /* CFGR */
            r->CFGR = value;
            /* Mirror SW to SWS (clock switch status = requested source) */
            r->CFGR = (r->CFGR & ~0x0C) | ((value & 0x03) << 2);
            break;
        default: {
            uint32_t *regs = (uint32_t*)r;
            if (offset / 4 < sizeof(RCC_Regs) / 4)
                regs[offset / 4] = value;
        }
    }
}

/* ============================================================================
 * SysTick Implementation
 * ============================================================================ */

uint32_t systick_read(STM32_State *s, int offset) {
    SysTick_Regs *st = &s->systick;
    switch (offset) {
        case 0x00: { /* CTRL */
            uint32_t val = st->CTRL;
            if (s->systick_countflag) {
                val |= (1 << 16);
                s->systick_countflag = 0; /* Clear on read */
            }
            return val;
        }
        case 0x04: return st->LOAD & 0x00FFFFFF;
        case 0x08: return st->VAL & 0x00FFFFFF;
        case 0x0C: return 0x00009C40; /* CALIB: 10ms @ 72MHz/8 */
    }
    return 0;
}

void systick_write(STM32_State *s, int offset, uint32_t value) {
    SysTick_Regs *st = &s->systick;
    switch (offset) {
        case 0x00: st->CTRL = value & 0x00010007; break;
        case 0x04: st->LOAD = value & 0x00FFFFFF; break;
        case 0x08: st->VAL = 0; s->systick_countflag = 0; break;
    }
}

/* ============================================================================
 * NVIC Implementation
 * ============================================================================ */

uint32_t nvic_read(STM32_State *s, int offset) {
    NVIC_Regs *n = &s->nvic;
    if (offset >= 0x000 && offset < 0x020) return n->ISER[(offset - 0x000) / 4];
    if (offset >= 0x080 && offset < 0x0A0) return n->ICER[(offset - 0x080) / 4];
    if (offset >= 0x100 && offset < 0x120) return n->ISPR[(offset - 0x100) / 4];
    if (offset >= 0x180 && offset < 0x1A0) return n->ICPR[(offset - 0x180) / 4];
    if (offset >= 0x200 && offset < 0x220) return n->IABR[(offset - 0x200) / 4];
    if (offset >= 0x300 && offset < 0x3F0) return n->IP[offset - 0x300];
    return 0;
}

void nvic_write(STM32_State *s, int offset, uint32_t value) {
    NVIC_Regs *n = &s->nvic;
    if (offset >= 0x000 && offset < 0x020) {
        n->ISER[(offset - 0x000) / 4] |= value; /* Write-1-to-set */
    } else if (offset >= 0x080 && offset < 0x0A0) {
        int idx = (offset - 0x080) / 4;
        n->ISER[idx] &= ~value; /* Write-1-to-clear */
    } else if (offset >= 0x100 && offset < 0x120) {
        n->ISPR[(offset - 0x100) / 4] |= value;
    } else if (offset >= 0x180 && offset < 0x1A0) {
        int idx = (offset - 0x180) / 4;
        n->ISPR[idx] &= ~value;
    } else if (offset >= 0x300 && offset < 0x3F0) {
        n->IP[offset - 0x300] = value & 0xFF;
    }
}

/* ============================================================================
 * SCB Implementation
 * ============================================================================ */

uint32_t scb_read(STM32_State *s, int offset) {
    SCB_Regs *sc = &s->scb;
    switch (offset) {
        case 0x00: return sc->CPUID;
        case 0x04: return sc->ICSR;
        case 0x08: return sc->VTOR;
        case 0x0C: return sc->AIRCR;
        case 0x10: return sc->SCR;
        case 0x14: return sc->CCR;
        default: {
            uint32_t *regs = (uint32_t*)sc;
            if (offset / 4 < sizeof(SCB_Regs) / 4)
                return regs[offset / 4];
        }
    }
    return 0;
}

void scb_write(STM32_State *s, int offset, uint32_t value) {
    SCB_Regs *sc = &s->scb;
    switch (offset) {
        case 0x04: sc->ICSR = value; break;
        case 0x08: sc->VTOR = value; break;
        case 0x0C: sc->AIRCR = value; break;
        case 0x10: sc->SCR = value; break;
        case 0x14: sc->CCR = value; break;
        default: {
            uint32_t *regs = (uint32_t*)sc;
            if (offset / 4 < sizeof(SCB_Regs) / 4)
                regs[offset / 4] = value;
        }
    }
}

/* ============================================================================
 * EXTI / AFIO Implementation
 * ============================================================================ */

uint32_t exti_read(STM32_State *s, int offset) {
    uint32_t *regs = (uint32_t*)&s->exti;
    if (offset / 4 < sizeof(EXTI_Regs) / 4)
        return regs[offset / 4];
    return 0;
}

void exti_write(STM32_State *s, int offset, uint32_t value) {
    uint32_t *regs = (uint32_t*)&s->exti;
    if (offset == 0x14) /* PR: write-1-to-clear */
        s->exti.PR &= ~value;
    else if (offset / 4 < sizeof(EXTI_Regs) / 4)
        regs[offset / 4] = value;
}

uint32_t afio_read(STM32_State *s, int offset) {
    uint32_t *regs = (uint32_t*)&s->afio;
    if (offset / 4 < sizeof(AFIO_Regs) / 4)
        return regs[offset / 4];
    return 0;
}

void afio_write(STM32_State *s, int offset, uint32_t value) {
    uint32_t *regs = (uint32_t*)&s->afio;
    if (offset / 4 < sizeof(AFIO_Regs) / 4)
        regs[offset / 4] = value;
}

/* ============================================================================
 * Bit-Band Implementation
 * ============================================================================ */

static void bb_resolve(uint32_t bb_addr, uint32_t *target_addr, int *bit) {
    uint32_t byte_offset = (bb_addr - PERIPH_BB_BASE) / 32;
    *bit = ((bb_addr - PERIPH_BB_BASE) % 32) / 4;
    *target_addr = PERIPH_BASE + byte_offset;
}

/* Forward declarations for periph_read/write defined in core.c */
uint32_t periph_read(STM32_State *s, uint32_t addr, int size);
void periph_write(STM32_State *s, uint32_t addr, uint32_t value, int size);

EXPORT uint32_t stm32_bb_read(STM32_State *s, uint32_t bb_addr) {
    uint32_t target; int bit;
    bb_resolve(bb_addr, &target, &bit);
    /* Adjust bit for byte-within-word */
    int word_addr = target & ~3;
    int actual_bit = bit + (target & 3) * 8;
    uint32_t reg_val = periph_read(s, word_addr, 4);
    return (reg_val >> actual_bit) & 1;
}

EXPORT void stm32_bb_write(STM32_State *s, uint32_t bb_addr, uint32_t value) {
    uint32_t target; int bit;
    bb_resolve(bb_addr, &target, &bit);
    int word_addr = target & ~3;
    int actual_bit = bit + (target & 3) * 8;
    uint32_t reg_val = periph_read(s, word_addr, 4);
    if (value & 1)
        reg_val |= (1 << actual_bit);
    else
        reg_val &= ~(1 << actual_bit);
    periph_write(s, word_addr, reg_val, 4);
}
