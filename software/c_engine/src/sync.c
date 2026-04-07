/**
 * @file      sync.c
 * @project   MCB32 Simulator
 * @author    Nils Achermann
 * @date      2026-04-05
 * @license   Apache License 2.0
 * 
 * @brief     Sync peripheral state to Unicorn emulator memory.
 *
 * Responsible for memory synchronization between C structures and Unicorn space.
 *
 * @dependencies
 * - ../include/stm32_periph.h
 */
#include "../include/stm32_periph.h"

/* Sync peripheral state to Unicorn memory buffer.
   The caller provides a buffer of PERIPH_SIZE bytes that will be
   written to Unicorn memory at PERIPH_BASE. */
EXPORT void stm32_sync_periph_to_buffer(STM32_State *s, uint8_t *buf, int buf_size) {
    if (buf_size < 0x100000) return;

    /* Helper: write 32-bit value at peripheral offset */
    #define W32(addr, val) do { \
        int off = (addr) - PERIPH_BASE; \
        if (off >= 0 && off + 4 <= buf_size) \
            *(uint32_t*)(buf + off) = (val); \
    } while(0)
    #define W16(addr, val) do { \
        int off = (addr) - PERIPH_BASE; \
        if (off >= 0 && off + 2 <= buf_size) \
            *(uint16_t*)(buf + off) = (val); \
    } while(0)

    /* GPIO */
    for (int i = 0; i < 5; i++) {
        uint32_t base = GPIOA_BASE_ADDR + i * 0x400;
        W32(base + 0x00, s->gpio[i].CRL);
        W32(base + 0x04, s->gpio[i].CRH);
        W32(base + 0x08, gpio_read(s, i, 0x08)); /* IDR with mode-dependent logic */
        W32(base + 0x0C, s->gpio[i].ODR);
    }

    /* SPI */
    uint32_t spi_bases[] = {SPI1_BASE_ADDR, SPI2_BASE_ADDR, SPI3_BASE_ADDR};
    for (int i = 0; i < 3; i++) {
        uint32_t b = spi_bases[i];
        W16(b + 0x00, s->spi[i].CR1);
        W16(b + 0x04, s->spi[i].CR2);
        W16(b + 0x08, spi_read(s, i, 0x08)); /* SR with lazy timing */
        W16(b + 0x0C, s->spi[i].DR);
    }

    /* ADC */
    uint32_t adc_bases[] = {ADC1_BASE_ADDR, ADC2_BASE_ADDR};
    for (int i = 0; i < 2; i++) {
        uint32_t b = adc_bases[i];
        W32(b + 0x00, adc_read(s, i, 0x00)); /* SR with lazy EOC */
        W32(b + 0x4C, adc_read(s, i, 0x4C)); /* DR */
    }

    /* RCC */
    W32(RCC_BASE_ADDR + 0x00, s->rcc.CR);
    W32(RCC_BASE_ADDR + 0x04, s->rcc.CFGR);
    W32(RCC_BASE_ADDR + 0x18, s->rcc.APB2ENR);
    W32(RCC_BASE_ADDR + 0x1C, s->rcc.APB1ENR);

    /* Timers (UIF in SR) */
    uint32_t tim_bases[] = {TIM2_BASE_ADDR, TIM3_BASE_ADDR, TIM4_BASE_ADDR, TIM1_BASE_ADDR};
    for (int i = 0; i < 4; i++) {
        W16(tim_bases[i] + 0x10, s->tim[i].SR);
    }

    /* USART */
    uint32_t usart_bases[] = {USART1_BASE_ADDR, USART2_BASE_ADDR, USART3_BASE_ADDR};
    for (int i = 0; i < 3; i++)
        W16(usart_bases[i] + 0x00, usart_read(s, i, 0x00));

    #undef W32
    #undef W16
}
