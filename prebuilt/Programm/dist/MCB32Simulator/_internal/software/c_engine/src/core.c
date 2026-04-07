/**
 * @file      core.c
 * @project   MCB32 Simulator
 * @author    Nils Achermann
 * @date      2026-04-05
 * @license   Apache License 2.0
 * 
 * @brief     Core STM32 peripheral router and lifecycle management.
 *
 * Handles MMIO routing, state lifecycle (create/destroy), and the public API.
 *
 * @dependencies
 * - ../include/stm32_periph.h
 */
#include "../include/stm32_periph.h"

/* ============================================================================
 * Master MMIO Router
 * ============================================================================ */

uint32_t periph_read(STM32_State *s, uint32_t addr, int size) {
    uint32_t base = addr & 0xFFFFFC00;
    int offset = addr & 0x3FF;

    /* GPIO */
    int gi = gpio_index(base);
    if (gi >= 0) return gpio_read(s, gi, offset);

    /* SPI */
    if (base == SPI1_BASE_ADDR) return spi_read(s, 0, offset);
    if (base == SPI2_BASE_ADDR) return spi_read(s, 1, offset);
    if (base == SPI3_BASE_ADDR) return spi_read(s, 2, offset);

    /* ADC */
    if (base == ADC1_BASE_ADDR) return adc_read(s, 0, offset);
    if (base == ADC2_BASE_ADDR) return adc_read(s, 1, offset);

    /* Timers */
    if (base == TIM2_BASE_ADDR) return tim_read(s, 0, offset);
    if (base == TIM3_BASE_ADDR) return tim_read(s, 1, offset);
    if (base == TIM4_BASE_ADDR) return tim_read(s, 2, offset);
    if (base == TIM1_BASE_ADDR) return tim_read(s, 3, offset);

    /* USART */
    if (base == USART1_BASE_ADDR) return usart_read(s, 0, offset);
    if (base == USART2_BASE_ADDR) return usart_read(s, 1, offset);
    if (base == USART3_BASE_ADDR) return usart_read(s, 2, offset);

    /* I2C */
    if (base == I2C1_BASE_ADDR) return i2c_read(s, 0, offset);
    if (base == I2C2_BASE_ADDR) return i2c_read(s, 1, offset);

    /* RCC */
    if (base == RCC_BASE_ADDR) return rcc_read(s, offset);

    /* AFIO / EXTI */
    if (base == AFIO_BASE_ADDR) return afio_read(s, offset);
    if (base == EXTI_BASE_ADDR) return exti_read(s, offset);

    return 0;
}

void periph_write(STM32_State *s, uint32_t addr, uint32_t value, int size) {
    s->periph_write_count++;
    uint32_t base = addr & 0xFFFFFC00;
    int offset = addr & 0x3FF;

    int gi = gpio_index(base);
    if (gi >= 0) { gpio_write(s, gi, offset, value); return; }

    if (base == SPI1_BASE_ADDR) { spi_write(s, 0, offset, value); return; }
    if (base == SPI2_BASE_ADDR) { spi_write(s, 1, offset, value); return; }
    if (base == SPI3_BASE_ADDR) { spi_write(s, 2, offset, value); return; }

    if (base == ADC1_BASE_ADDR) { adc_write(s, 0, offset, value); return; }
    if (base == ADC2_BASE_ADDR) { adc_write(s, 1, offset, value); return; }

    if (base == TIM2_BASE_ADDR) { tim_write(s, 0, offset, value); return; }
    if (base == TIM3_BASE_ADDR) { tim_write(s, 1, offset, value); return; }
    if (base == TIM4_BASE_ADDR) { tim_write(s, 2, offset, value); return; }
    if (base == TIM1_BASE_ADDR) { tim_write(s, 3, offset, value); return; }

    if (base == USART1_BASE_ADDR) { usart_write(s, 0, offset, value); return; }
    if (base == USART2_BASE_ADDR) { usart_write(s, 1, offset, value); return; }
    if (base == USART3_BASE_ADDR) { usart_write(s, 2, offset, value); return; }

    if (base == I2C1_BASE_ADDR) { i2c_write(s, 0, offset, value); return; }
    if (base == I2C2_BASE_ADDR) { i2c_write(s, 1, offset, value); return; }

    if (base == RCC_BASE_ADDR) { rcc_write(s, offset, value); return; }
    if (base == AFIO_BASE_ADDR) { afio_write(s, offset, value); return; }
    if (base == EXTI_BASE_ADDR) { exti_write(s, offset, value); return; }
}

/* ============================================================================
 * System Region (0xE0000000) Router
 * ============================================================================ */

EXPORT uint32_t stm32_sys_read(STM32_State *s, uint32_t addr) {
    if (addr >= SYSTICK_BASE && addr < SYSTICK_BASE + 0x10)
        return systick_read(s, addr - SYSTICK_BASE);
    if (addr >= NVIC_BASE && addr < NVIC_BASE + 0x400)
        return nvic_read(s, addr - NVIC_BASE);
    if (addr >= SCB_BASE && addr < SCB_BASE + 0x40)
        return scb_read(s, addr - SCB_BASE);
    return 0;
}

EXPORT void stm32_sys_write(STM32_State *s, uint32_t addr, uint32_t value) {
    if (addr >= SYSTICK_BASE && addr < SYSTICK_BASE + 0x10)
        systick_write(s, addr - SYSTICK_BASE, value);
    else if (addr >= NVIC_BASE && addr < NVIC_BASE + 0x400)
        nvic_write(s, addr - NVIC_BASE, value);
    else if (addr >= SCB_BASE && addr < SCB_BASE + 0x40)
        scb_write(s, addr - SCB_BASE, value);
}

/* ============================================================================
 * Public API
 * ============================================================================ */

EXPORT STM32_State* stm32_create(void) {
    STM32_State *s = (STM32_State*)calloc(1, sizeof(STM32_State));
    if (!s) return NULL;

    /* Reset values */
    for (int i = 0; i < 5; i++) {
        s->gpio[i].CRL = 0x44444444;
        s->gpio[i].CRH = 0x44444444;
    }
    s->rcc.CR = 0x00000083;      /* HSI on + ready */
    s->rcc.CSR = 0x0C000000;
    s->scb.CPUID = 0x411FC231;   /* Cortex-M3 r1p1 */
    s->scb.AIRCR = 0xFA050000;
    s->scb.CCR = 0x00000200;

    /* SPI: TXE=1 at reset */
    for (int i = 0; i < 3; i++) s->spi[i].SR = 0x0002;

    /* LCD */
    s->lcd.width = 320; s->lcd.height = 240;
    s->lcd.col_end = 319; s->lcd.row_end = 239;
    lcd_init_luts(&s->lcd);

    /* Touch: PE3 = PEN# high (not touched), PE4 = MISO.
       Mark both as externally driven so GPIO pull-ups don't override them. */
    s->gpio_ext_input[4] = (1 << 3);
    s->gpio_ext_drive[4] = (1 << 3) | (1 << 4);

    return s;
}

EXPORT void stm32_destroy(STM32_State *s) {
    if (s) free(s);
}

/* Main MMIO handlers (called from Unicorn hooks) */
EXPORT uint32_t stm32_read(STM32_State *s, uint32_t addr, int size) {
    if (addr >= PERIPH_BB_BASE && addr <= PERIPH_BB_END)
        return stm32_bb_read(s, addr);
    return periph_read(s, addr, size);
}

EXPORT void stm32_write(STM32_State *s, uint32_t addr, uint32_t value, int size) {
    if (addr >= PERIPH_BB_BASE && addr <= PERIPH_BB_END) {
        stm32_bb_write(s, addr, value);
        return;
    }
    periph_write(s, addr, value, size);
}

/* Advance simulation time */
EXPORT void stm32_tick(STM32_State *s, uint32_t cycles) {
    s->ticks += cycles;
}

/* Write a value to a specific RAM address (for external control) */
EXPORT void stm32_poke_ram(STM32_State *s, uint32_t addr, uint32_t value, int size) {
    /* This is for the simulation host to set RAM values that the
       proprietary library would set on real hardware but can't in
       simulation due to incomplete peripheral models (e.g., LCD
       controller ID read-back failing). */
    (void)s; (void)addr; (void)value; (void)size;
    /* Actual poke is done via Unicorn mem_write from Python */
}

/* Check if SysTick interrupt should fire */
EXPORT int stm32_systick_pending(STM32_State *s) {
    SysTick_Regs *st = &s->systick;
    if (!(st->CTRL & 0x01)) return 0; /* Not enabled */
    if (st->LOAD == 0) return 0;
    uint64_t elapsed = s->ticks - s->systick_last_reload;
    if (elapsed >= st->LOAD) {
        s->systick_last_reload = s->ticks;
        s->systick_countflag = 1;
        if (st->CTRL & 0x02) return 1; /* TICKINT enabled */
    }
    return 0;
}

/* External input setters.
   Also update ext_drive so the pull-up simulation in gpio_read
   doesn't override actively driven pins.  Bits that are SET in
   value are actively driven HIGH by the external device (switch/sim).
   Bits that are CLEAR are driven LOW (the simulator explicitly sets 0).

   GPIOC exception: PC0-PC7 are P0 inputs configured as input-with-pull-up
   on the MCB32 board.  On real hardware no external device drives these pins
   LOW (there are no physical P0 buttons — P0 state is managed purely in
   firmware via TouchP0[i]).  Driving them LOW in the sim prevents the
   pull-up simulation from giving IDR=1, which in turn makes P0_x=0 always
   (because P0_x = TouchP0[x] AND IDR_bit_x).  Fix: don't mark bits 0-7 as
   driven for GPIOC so gpio_read() can apply the pull-up (IDR bit = 1 when
   ODR=1 and not externally driven). */
EXPORT void stm32_set_gpio_input(STM32_State *s, int port, uint16_t value) {
    if (port >= 0 && port < 5) {
        s->gpio_ext_input[port] = value;
        if (port == 2) {
            /* GPIOC: only drive bits 8-15 (PC8=LCD CS, PC13=BTN1, etc.).
               Leave bits 0-7 (PC0-PC7 = P0) un-driven so pull-up gives IDR=1. */
            s->gpio_ext_drive[port] = value & 0xFF00;
        } else {
            s->gpio_ext_drive[port] = 0xFFFF;
        }
    }
}

EXPORT void stm32_set_adc_channel(STM32_State *s, int ch, uint16_t value) {
    if (ch >= 0 && ch < 16) s->adc_values[ch] = value;
}

/* LCD framebuffer access */
EXPORT uint8_t* stm32_get_framebuffer(STM32_State *s) { return s->lcd.framebuffer; }
/* Always return fixed GRAM dimensions (240x320) regardless of MADCTL.
   The GUI handles rotation for display. */
EXPORT int stm32_get_fb_width(STM32_State *s) { (void)s; return 240; }
EXPORT int stm32_get_fb_height(STM32_State *s) { (void)s; return 320; }
EXPORT void stm32_copy_framebuffer(STM32_State *s, uint8_t *dst, int max_bytes) {
    int size = 240 * 320 * 3;
    if (size > max_bytes) size = max_bytes;
    memcpy(dst, s->lcd.framebuffer, size);
    s->lcd.dirty = 0;
}
EXPORT int stm32_lcd_dirty(STM32_State *s) { return s->lcd.dirty; }

/* Total ticks getter */
EXPORT uint64_t stm32_get_ticks(STM32_State *s) { return s->ticks; }
