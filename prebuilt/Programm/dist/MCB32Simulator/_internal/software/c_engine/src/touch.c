/**
 * @file      touch.c
 * @project   MCB32 Simulator
 * @author    Nils Achermann
 * @date      2026-04-05
 * @license   Apache License 2.0
 * 
 * @brief     ADS7846 touch controller bindings.
 *
 * External input setters and raw touch values simulation.
 *
 * @dependencies
 * - ../include/stm32_periph.h
 */
#include "../include/stm32_periph.h"

EXPORT void stm32_set_touch(STM32_State *s, uint16_t x, uint16_t y, uint8_t pressed) {
    /* x,y are DISPLAY coordinates (x:0-319, y:0-239) from the GUI.
       The GUI applies rotate(90) CW to the 240x320 GRAM to get 320x240
       landscape display.  This rotation means:
         GRAM(col, row) → display(319-row, col)
       The firmware's calibration matrix outputs PORTRAIT coordinates
       (X: 0-239, Y: 0-319).  Mapping from display to portrait:
         portrait_x = display_y        (0-239)
         portrait_y = 319 - display_x  (0-319)
       This is a linear fallback when the cal matrix path is unavailable.
       Raw ADS7846 values are linearly mapped from portrait coords. */
    if (pressed) {
        uint16_t px = y;           /* portrait X = display Y (0-239) */
        uint16_t py = 319 - x;    /* portrait Y = 319 - display X (0-319) */
        s->touch.raw_x = (uint16_t)(((uint32_t)px * 4095) / 239);  /* ch5 → portrait X */
        s->touch.raw_y = (uint16_t)(((uint32_t)py * 4095) / 319);  /* ch1 → portrait Y */
    }
    /* On release: keep last valid coordinates (don't overwrite with bogus). */
    uint8_t was_pressed = s->touch.pressed;
    s->touch.pressed = pressed;
    /* Update PE3 (PEN#) in external input and check EXTI */
    uint16_t old_pe = s->gpio_ext_input[4];
    if (pressed)
        s->gpio_ext_input[4] &= ~(1 << 3);
    else
        s->gpio_ext_input[4] |= (1 << 3);

    /* EXTI edge detection for PE3 (line 3).
       Check if AFIO maps EXTI3 to port E and if EXTI3 is enabled. */
    uint16_t new_pe = s->gpio_ext_input[4];
    uint16_t changed = old_pe ^ new_pe;
    if (changed & (1 << 3)) {
        /* PE3 changed — check EXTI line 3 */
        int exti_port = (s->afio.EXTICR[0] >> 12) & 0xF; /* EXTICR1 bits [15:12] for line 3 */
        if (exti_port == 4) { /* Port E */
            int falling = (old_pe & (1 << 3)) && !(new_pe & (1 << 3));
            int rising  = !(old_pe & (1 << 3)) && (new_pe & (1 << 3));
            if ((falling && (s->exti.FTSR & (1 << 3))) ||
                (rising  && (s->exti.RTSR & (1 << 3)))) {
                s->exti.PR |= (1 << 3);  /* Set pending */
                if (s->exti.IMR & (1 << 3)) {
                    /* EXTI3 = IRQ 9 on STM32F107 */
                    s->nvic.ISPR[0] |= (1 << 9);
                }
            }
        }
    }
    (void)was_pressed;
}

EXPORT void stm32_set_touch_mode(STM32_State *s, int mode) {
    s->touch.touch_mode = mode;
}

/* Set raw ADS7846 values directly (bypassing coordinate conversion) */
EXPORT void stm32_set_touch_raw(STM32_State *s, uint16_t raw_x, uint16_t raw_y, uint8_t pressed) {
    if (pressed) {
        s->touch.raw_x = raw_x;
        s->touch.raw_y = raw_y;
    }
    uint16_t old_pe = s->gpio_ext_input[4];
    s->touch.pressed = pressed;
    if (pressed)
        s->gpio_ext_input[4] &= ~(1 << 3);
    else
        s->gpio_ext_input[4] |= (1 << 3);
    /* EXTI edge detection for PE3 */
    uint16_t new_pe = s->gpio_ext_input[4];
    uint16_t changed = old_pe ^ new_pe;
    if (changed & (1 << 3)) {
        int exti_port = (s->afio.EXTICR[0] >> 12) & 0xF;
        if (exti_port == 4) {
            int falling = (old_pe & (1 << 3)) && !(new_pe & (1 << 3));
            int rising  = !(old_pe & (1 << 3)) && (new_pe & (1 << 3));
            if ((falling && (s->exti.FTSR & (1 << 3))) ||
                (rising  && (s->exti.RTSR & (1 << 3)))) {
                s->exti.PR |= (1 << 3);
                if (s->exti.IMR & (1 << 3))
                    s->nvic.ISPR[0] |= (1 << 9);
            }
        }
    }
}
