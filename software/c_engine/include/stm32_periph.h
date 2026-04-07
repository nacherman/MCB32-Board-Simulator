/**
 * @file      stm32_periph.h
 * @project   MCB32 Simulator
 * @author    Nils Achermann
 * @date      2026-04-05
 * @license   Apache License 2.0
 * 
 * @brief     STM32F107VC Peripheral Engine Header.
 *
 * Shared types, register structs, address defines, and function prototypes
 * for the split peripheral engine modules.
 *
 * @dependencies
 * - stdint.h, string.h, stdlib.h
 */
#pragma once

#include <stdint.h>
#include <string.h>
#include <stdlib.h>

#ifdef _WIN32
#define EXPORT __declspec(dllexport)
#else
#define EXPORT __attribute__((visibility("default")))
#endif

/* ============================================================================
 * Register Structures (matching CMSIS stm32f10x.h layout exactly)
 * ============================================================================ */

/* GPIO — all 32-bit registers, 7 registers = 0x1C bytes */
typedef struct {
    uint32_t CRL;       /* 0x00 */
    uint32_t CRH;       /* 0x04 */
    uint32_t IDR;       /* 0x08 */
    uint32_t ODR;       /* 0x0C */
    uint32_t BSRR;      /* 0x10 */
    uint32_t BRR;       /* 0x14 */
    uint32_t LCKR;      /* 0x18 */
} GPIO_Regs;

/* SPI — 16-bit registers with 16-bit padding (total 0x24 bytes) */
typedef struct {
    uint16_t CR1;  uint16_t _r0;   /* 0x00 */
    uint16_t CR2;  uint16_t _r1;   /* 0x04 */
    uint16_t SR;   uint16_t _r2;   /* 0x08 */
    uint16_t DR;   uint16_t _r3;   /* 0x0C */
    uint16_t CRCPR; uint16_t _r4;  /* 0x10 */
    uint16_t RXCRCR; uint16_t _r5; /* 0x14 */
    uint16_t TXCRCR; uint16_t _r6; /* 0x18 */
    uint16_t I2SCFGR; uint16_t _r7; /* 0x1C */
    uint16_t I2SPR; uint16_t _r8;  /* 0x20 */
} SPI_Regs;

/* ADC — all 32-bit, 20 registers */
typedef struct {
    uint32_t SR;        /* 0x00 */
    uint32_t CR1;       /* 0x04 */
    uint32_t CR2;       /* 0x08 */
    uint32_t SMPR1;     /* 0x0C */
    uint32_t SMPR2;     /* 0x10 */
    uint32_t JOFR1;     /* 0x14 */
    uint32_t JOFR2;     /* 0x18 */
    uint32_t JOFR3;     /* 0x1C */
    uint32_t JOFR4;     /* 0x20 */
    uint32_t HTR;       /* 0x24 */
    uint32_t LTR;       /* 0x28 */
    uint32_t SQR1;      /* 0x2C */
    uint32_t SQR2;      /* 0x30 */
    uint32_t SQR3;      /* 0x34 */
    uint32_t JSQR;      /* 0x38 */
    uint32_t JDR1;      /* 0x3C */
    uint32_t JDR2;      /* 0x40 */
    uint32_t JDR3;      /* 0x44 */
    uint32_t JDR4;      /* 0x48 */
    uint32_t DR;        /* 0x4C */
} ADC_Regs;

/* TIM — 16-bit with padding */
typedef struct {
    uint16_t CR1;  uint16_t _r0;   /* 0x00 */
    uint16_t CR2;  uint16_t _r1;   /* 0x04 */
    uint16_t SMCR; uint16_t _r2;   /* 0x08 */
    uint16_t DIER; uint16_t _r3;   /* 0x0C */
    uint16_t SR;   uint16_t _r4;   /* 0x10 */
    uint16_t EGR;  uint16_t _r5;   /* 0x14 */
    uint16_t CCMR1; uint16_t _r6;  /* 0x18 */
    uint16_t CCMR2; uint16_t _r7;  /* 0x1C */
    uint16_t CCER; uint16_t _r8;   /* 0x20 */
    uint16_t CNT;  uint16_t _r9;   /* 0x24 */
    uint16_t PSC;  uint16_t _r10;  /* 0x28 */
    uint16_t ARR;  uint16_t _r11;  /* 0x2C */
    uint16_t RCR;  uint16_t _r12;  /* 0x30 */
    uint16_t CCR1; uint16_t _r13;  /* 0x34 */
    uint16_t CCR2; uint16_t _r14;  /* 0x38 */
    uint16_t CCR3; uint16_t _r15;  /* 0x3C */
    uint16_t CCR4; uint16_t _r16;  /* 0x40 */
    uint16_t BDTR; uint16_t _r17;  /* 0x44 */
    uint16_t DCR;  uint16_t _r18;  /* 0x48 */
    uint16_t DMAR; uint16_t _r19;  /* 0x4C */
} TIM_Regs;

/* USART — 16-bit with padding */
typedef struct {
    uint16_t SR;   uint16_t _r0;   /* 0x00 */
    uint16_t DR;   uint16_t _r1;   /* 0x04 */
    uint16_t BRR;  uint16_t _r2;   /* 0x08 */
    uint16_t CR1;  uint16_t _r3;   /* 0x0C */
    uint16_t CR2;  uint16_t _r4;   /* 0x10 */
    uint16_t CR3;  uint16_t _r5;   /* 0x14 */
    uint16_t GTPR; uint16_t _r6;   /* 0x18 */
} USART_Regs;

/* RCC */
typedef struct {
    uint32_t CR;        /* 0x00 */
    uint32_t CFGR;      /* 0x04 */
    uint32_t CIR;       /* 0x08 */
    uint32_t APB2RSTR;  /* 0x0C */
    uint32_t APB1RSTR;  /* 0x10 */
    uint32_t AHBENR;    /* 0x14 */
    uint32_t APB2ENR;   /* 0x18 */
    uint32_t APB1ENR;   /* 0x1C */
    uint32_t BDCR;      /* 0x20 */
    uint32_t CSR;       /* 0x24 */
    uint32_t AHBRSTR;   /* 0x28 */
    uint32_t CFGR2;     /* 0x2C */
} RCC_Regs;

/* EXTI */
typedef struct {
    uint32_t IMR;       /* 0x00 */
    uint32_t EMR;       /* 0x04 */
    uint32_t RTSR;      /* 0x08 */
    uint32_t FTSR;      /* 0x0C */
    uint32_t SWIER;     /* 0x10 */
    uint32_t PR;        /* 0x14 */
} EXTI_Regs;

/* AFIO */
typedef struct {
    uint32_t EVCR;      /* 0x00 */
    uint32_t MAPR;      /* 0x04 */
    uint32_t EXTICR[4]; /* 0x08-0x14 */
    uint32_t _reserved;
    uint32_t MAPR2;     /* 0x1C */
} AFIO_Regs;

/* SysTick */
typedef struct {
    uint32_t CTRL;      /* 0x00 */
    uint32_t LOAD;      /* 0x04 */
    uint32_t VAL;       /* 0x08 */
    uint32_t CALIB;     /* 0x0C */
} SysTick_Regs;

/* NVIC — simplified (8 ISER, 8 ICER, etc + 240 priority bytes) */
typedef struct {
    uint32_t ISER[8];   /* 0x000 */
    uint32_t ICER[8];   /* 0x080 */
    uint32_t ISPR[8];   /* 0x100 */
    uint32_t ICPR[8];   /* 0x180 */
    uint32_t IABR[8];   /* 0x200 */
    uint8_t  IP[240];   /* 0x300 */
} NVIC_Regs;

/* SCB */
typedef struct {
    uint32_t CPUID;     /* 0x00 */
    uint32_t ICSR;      /* 0x04 */
    uint32_t VTOR;      /* 0x08 */
    uint32_t AIRCR;     /* 0x0C */
    uint32_t SCR;       /* 0x10 */
    uint32_t CCR;       /* 0x14 */
    uint8_t  SHP[12];   /* 0x18 */
    uint32_t SHCSR;     /* 0x24 */
    uint32_t CFSR;      /* 0x28 */
    uint32_t HFSR;      /* 0x2C */
    uint32_t DFSR;      /* 0x30 */
    uint32_t MMFAR;     /* 0x34 */
    uint32_t BFAR;      /* 0x38 */
    uint32_t AFSR;      /* 0x3C */
} SCB_Regs;

/* ============================================================================
 * ILI9341 LCD State (from accel.c, integrated)
 * ============================================================================ */
typedef struct {
    uint8_t framebuffer[320 * 240 * 3];
    int width, height;
    int col_start, col_end, row_start, row_end;
    int write_x, write_y;
    int pixel_byte_count;
    uint8_t pixel_high_byte;
    int writing_pixels;
    int current_cmd;
    uint8_t param_buf[16];
    int param_count;
    uint8_t madctl;
    /* RGB565 LUTs */
    uint8_t r_lut[32], g_lut[64], b_lut[32];
    /* ILI9341 read-back FIFO (for RDDID, RDDST, etc.) */
    uint8_t read_fifo[8];
    int read_fifo_len;
    int read_fifo_pos;
    /* Dirty flag: set when framebuffer changes, cleared on copy */
    int dirty;
    /* Debug counters */
    uint32_t total_pixels_written;
    uint32_t total_commands;
    uint32_t total_data_bytes;
    uint32_t last_cmds[16];  /* Ring buffer of last 16 commands */
    int last_cmd_idx;
    uint32_t debug_green_p1_area;   /* Green pixels written to Out->P1 area */
    uint32_t debug_nonblack_p1_area; /* Any non-black pixels in Out->P1 area */
    /* RDDID debug counters */
    uint32_t rddid_cmd_count;       /* Times cmd 0x04 was received */
    uint32_t fifo_bytes_served;     /* Total FIFO bytes returned via SPI DR */
    uint32_t fifo_last_served[8];   /* Last 8 FIFO bytes served (ring) */
    int fifo_served_idx;
} LCD_State;

/* ============================================================================
 * ADS7846 Touch Controller State
 * ============================================================================ */
typedef struct {
    uint16_t raw_x, raw_y;
    uint8_t pressed;       /* PE3 PEN# active low */
    uint8_t sck_last;      /* PE7 last SCK state */
    uint8_t cs_last;       /* PE6 last CS state */
    uint8_t awaiting_start; /* ADS7846: ignore clocks until DIN=1 (start bit) */
    uint8_t bit_count;
    uint8_t cmd;
    uint16_t response;
    uint8_t response_bits;
    /* Debug counters */
    uint32_t rising_edges;
    uint32_t commands_decoded;
    uint32_t cs_asserts;
    uint16_t last_raw_x_sent;
    uint16_t last_raw_y_sent;
    uint8_t last_cmd_byte;
    uint8_t debug_bit_count;
    uint16_t last_odr_at_edge;
    /* Full command/response trace ring buffer */
    uint32_t cmd_trace[16]; /* [cmd_byte<<24 | channel<<20 | raw_response<<4 | 0] */
    int cmd_trace_idx;
    /* Touch coordinate mapping mode (0-3), settable via API */
    int touch_mode;
} Touch_State;

/* ============================================================================
 * I2C Peripheral State (minimal stub for STMPE811 probe)
 * ============================================================================ */
typedef struct {
    uint16_t CR1;       /* 0x00 */
    uint16_t CR2;       /* 0x04 */
    uint16_t OAR1;      /* 0x08 */
    uint16_t OAR2;      /* 0x0C */
    uint16_t DR;        /* 0x10 */
    uint16_t SR1;       /* 0x14 */
    uint16_t SR2;       /* 0x18 */
    uint16_t CCR;       /* 0x1C */
    uint16_t TRISE;     /* 0x20 */
} I2C_Regs;

/* ============================================================================
 * LCD 9-bit SPI State (GPIOC bit-bang DC detection)
 * ============================================================================ */
typedef struct {
    uint8_t sck_last;      /* PC10 */
    uint8_t cs_last;       /* PC8 */
    uint8_t pending_dc;    /* DC bit from manual clock pulse (9-bit SPI) */
    uint8_t dc_valid;      /* 1 if pending_dc was set via GPIO SCK pulse since last SPI3 DR write */
    /* Saved state across interrupt delivery — the ISR's SPI writes
       can consume dc_valid AND drain the active read FIFO, corrupting
       the interrupted code's LCD state.  On real hardware the DC bit
       is already on the wire and the FIFO is hardware-buffered before
       the interrupt fires; this save/restore matches that behavior. */
    uint8_t saved_pending_dc;
    uint8_t saved_dc_valid;
    /* Saved FIFO state (read-back response bytes from RDDID etc.) */
    uint8_t  saved_read_fifo[8];
    int      saved_read_fifo_len;
    int      saved_read_fifo_pos;
} LCD_SPI_State;

/* ============================================================================
 * Master Hardware State
 * ============================================================================ */
typedef struct {
    /* GPIO */
    GPIO_Regs gpio[5];          /* A=0, B=1, C=2, D=3, E=4 */
    uint16_t gpio_ext_input[5]; /* External input state per port */
    uint16_t gpio_ext_drive[5]; /* Bitmask: pins actively driven by external devices.
                                   Pull-ups do NOT apply to driven pins (ext_input
                                   is authoritative).  Undriven pins with pull-up
                                   config default HIGH. */

    /* SPI */
    SPI_Regs spi[3];            /* SPI1=0, SPI2=1, SPI3=2 */
    uint64_t spi_xfer_end[3];   /* Tick when transfer completes */

    /* ADC */
    ADC_Regs adc[2];            /* ADC1=0, ADC2=1 */
    uint16_t adc_values[16];    /* External analog input values */
    uint64_t adc_conv_end[2];

    /* Timers */
    TIM_Regs tim[4];            /* TIM2=0, TIM3=1, TIM4=2, TIM1=3 */
    uint64_t tim_base_tick[4];  /* Tick when counter was last synced */

    /* USART */
    USART_Regs usart[3];        /* USART1=0, USART2=1, USART3=2 */

    /* I2C */
    I2C_Regs i2c[2];            /* I2C1=0, I2C2=1 */

    /* RCC */
    RCC_Regs rcc;

    /* System */
    SysTick_Regs systick;
    uint64_t systick_last_reload;
    int systick_countflag;

    NVIC_Regs nvic;
    SCB_Regs scb;
    EXTI_Regs exti;
    AFIO_Regs afio;

    /* Clock tree (computed from RCC) */
    uint32_t sysclk, ahb_clk, apb1_clk, apb2_clk;

    /* Global tick counter */
    uint64_t ticks;

    /* LCD */
    LCD_State lcd;
    LCD_SPI_State lcd_spi;

    /* Touch */
    Touch_State touch;

    /* Debug counters */
    uint32_t spi3_dr_write_count;   /* Count of SPI3 DR writes reaching spi_write */
    uint32_t periph_write_count;    /* Count of all periph_write calls */

    /* SPI3 DC routing counters — reveal 9-bit vs PC9 classification */
    uint32_t spi3_dc0_cmd_count;    /* SPI3 writes routed as COMMAND (dc=0) via 9-bit or PC9 */
    uint32_t spi3_dc1_data_count;   /* SPI3 writes routed as DATA   (dc=1) via 9-bit or PC9 */
    uint32_t spi3_fallback_count;   /* SPI3 writes that used PC9 fallback (dc_valid was 0) */
    uint32_t spi3_fifo_count;       /* SPI3 writes consumed by read-back FIFO path */
    /* GPIO DC edge counters */
    uint32_t dc_edge_count;         /* PC10 rising edges captured with CS=0 */
    uint32_t dc_edge_cmd;           /* … of which DC=0 (command) */
    uint32_t dc_edge_data;          /* … of which DC=1 (data) */
    /* Per-command counters for ID read commands */
    uint32_t rdid1_cmd_count;       /* 0xDA RDID1 received */
    uint32_t rdid2_cmd_count;       /* 0xDB RDID2 received */
    uint32_t rdid3_cmd_count;       /* 0xDC RDID3 received */
    uint32_t rddst_cmd_count;       /* 0x09 RDDST received */

} STM32_State;

/* ============================================================================
 * Base Address Mapping
 * ============================================================================ */
#define PERIPH_BASE     0x40000000
#define APB1_BASE       0x40000000
#define APB2_BASE       0x40010000
#define AHB_BASE        0x40020000

#define TIM2_BASE_ADDR  0x40000000
#define TIM3_BASE_ADDR  0x40000400
#define TIM4_BASE_ADDR  0x40000800
#define SPI2_BASE_ADDR  0x40003800
#define SPI3_BASE_ADDR  0x40003C00
#define I2C1_BASE_ADDR  0x40005400
#define I2C2_BASE_ADDR  0x40005800
#define USART2_BASE_ADDR 0x40004400
#define USART3_BASE_ADDR 0x40004800

#define AFIO_BASE_ADDR  0x40010000
#define EXTI_BASE_ADDR  0x40010400
#define GPIOA_BASE_ADDR 0x40010800
#define GPIOB_BASE_ADDR 0x40010C00
#define GPIOC_BASE_ADDR 0x40011000
#define GPIOD_BASE_ADDR 0x40011400
#define GPIOE_BASE_ADDR 0x40011800
#define ADC1_BASE_ADDR  0x40012400
#define ADC2_BASE_ADDR  0x40012800
#define TIM1_BASE_ADDR  0x40012C00
#define SPI1_BASE_ADDR  0x40013000
#define USART1_BASE_ADDR 0x40013800

#define RCC_BASE_ADDR   0x40021000

#define PERIPH_BB_BASE  0x42000000
#define PERIPH_BB_END   0x43FFFFFF

#define SYSTICK_BASE    0xE000E010
#define NVIC_BASE       0xE000E100
#define SCB_BASE        0xE000ED00

/* ============================================================================
 * Exported Public API — forward declarations
 * ============================================================================ */
EXPORT STM32_State* stm32_create(void);
EXPORT void stm32_destroy(STM32_State *s);
EXPORT uint32_t stm32_read(STM32_State *s, uint32_t addr, int size);
EXPORT void stm32_write(STM32_State *s, uint32_t addr, uint32_t value, int size);
EXPORT void stm32_tick(STM32_State *s, uint32_t cycles);
EXPORT int stm32_systick_pending(STM32_State *s);
EXPORT void stm32_set_gpio_input(STM32_State *s, int port, uint16_t value);
EXPORT void stm32_set_touch(STM32_State *s, uint16_t x, uint16_t y, uint8_t pressed);
EXPORT void stm32_set_touch_mode(STM32_State *s, int mode);
EXPORT void stm32_set_touch_raw(STM32_State *s, uint16_t raw_x, uint16_t raw_y, uint8_t pressed);
EXPORT void stm32_set_adc_channel(STM32_State *s, int ch, uint16_t value);
EXPORT uint8_t* stm32_get_framebuffer(STM32_State *s);
EXPORT int stm32_get_fb_width(STM32_State *s);
EXPORT int stm32_get_fb_height(STM32_State *s);
EXPORT void stm32_copy_framebuffer(STM32_State *s, uint8_t *dst, int max_bytes);
EXPORT int stm32_lcd_dirty(STM32_State *s);
EXPORT void stm32_sync_periph_to_buffer(STM32_State *s, uint8_t *buf, int buf_size);
EXPORT uint64_t stm32_get_ticks(STM32_State *s);
EXPORT int stm32_count_nonblack_pixels(STM32_State *s);
EXPORT uint32_t stm32_get_pixel(STM32_State *s, int x, int y);
EXPORT uint32_t stm32_get_gpio_odr(STM32_State *s, int port);
EXPORT uint32_t stm32_get_lcd_debug(STM32_State *s, int field);
EXPORT int stm32_count_color_in_region(STM32_State *s,
                                        int x0, int y0, int x1, int y1,
                                        uint8_t r_min, uint8_t r_max,
                                        uint8_t g_min, uint8_t g_max,
                                        uint8_t b_min, uint8_t b_max);
EXPORT uint32_t stm32_bb_read(STM32_State *s, uint32_t bb_addr);
EXPORT void stm32_bb_write(STM32_State *s, uint32_t bb_addr, uint32_t value);
EXPORT uint32_t stm32_sys_read(STM32_State *s, uint32_t addr);
EXPORT void stm32_sys_write(STM32_State *s, uint32_t addr, uint32_t value);
EXPORT void stm32_poke_ram(STM32_State *s, uint32_t addr, uint32_t value, int size);
EXPORT void stm32_save_lcd_spi_state(STM32_State *s);
EXPORT void stm32_restore_lcd_spi_state(STM32_State *s);

/* ============================================================================
 * Internal function forward declarations (used across translation units)
 * ============================================================================ */
static inline int gpio_index(uint32_t base) {
    switch (base) {
        case GPIOA_BASE_ADDR: return 0;
        case GPIOB_BASE_ADDR: return 1;
        case GPIOC_BASE_ADDR: return 2;
        case GPIOD_BASE_ADDR: return 3;
        case GPIOE_BASE_ADDR: return 4;
        default: return -1;
    }
}

/* Per-module internal functions — defined in their respective .c files */
uint32_t gpio_read(STM32_State *s, int port, int offset);
void gpio_write(STM32_State *s, int port, int offset, uint32_t value);
uint32_t spi_read(STM32_State *s, int idx, int offset);
void spi_write(STM32_State *s, int idx, int offset, uint32_t value);
uint32_t adc_read(STM32_State *s, int idx, int offset);
void adc_write(STM32_State *s, int idx, int offset, uint32_t value);
void tim_update_cnt(STM32_State *s, int idx);
uint32_t tim_read(STM32_State *s, int idx, int offset);
void tim_write(STM32_State *s, int idx, int offset, uint32_t value);
uint32_t usart_read(STM32_State *s, int idx, int offset);
void usart_write(STM32_State *s, int idx, int offset, uint32_t value);
uint32_t rcc_read(STM32_State *s, int offset);
void rcc_write(STM32_State *s, int offset, uint32_t value);
uint32_t systick_read(STM32_State *s, int offset);
void systick_write(STM32_State *s, int offset, uint32_t value);
uint32_t nvic_read(STM32_State *s, int offset);
void nvic_write(STM32_State *s, int offset, uint32_t value);
uint32_t scb_read(STM32_State *s, int offset);
void scb_write(STM32_State *s, int offset, uint32_t value);
uint32_t exti_read(STM32_State *s, int offset);
void exti_write(STM32_State *s, int offset, uint32_t value);
uint32_t afio_read(STM32_State *s, int offset);
void afio_write(STM32_State *s, int offset, uint32_t value);
uint32_t i2c_read(STM32_State *s, int idx, int offset);
void i2c_write(STM32_State *s, int idx, int offset, uint32_t value);
void lcd_init_luts(LCD_State *lcd);
void lcd_command(LCD_State *lcd, uint8_t cmd);
void lcd_data(LCD_State *lcd, uint8_t byte);
uint16_t gpio_output_mask(GPIO_Regs *g);
