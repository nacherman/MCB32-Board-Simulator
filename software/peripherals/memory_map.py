"""
@file      memory_map.py
@project   MCB32 Simulator
@author    Nils Achermann
@date      2026-04-05
@license   Apache License 2.0

@brief     STM32F107VC Memory Map Constants.

All base addresses and register offsets for the MCB32 board peripherals.
Import this module for address arithmetic throughout the peripheral models.

@dependencies
- None
"""

# =============================================================================
# STM32F107VC Memory Map Constants
# =============================================================================
FLASH_BASE = 0x08000000
FLASH_SIZE = 0x00040000  # 256 KB
RAM_BASE = 0x20000000
RAM_SIZE = 0x00010000    # 64 KB

# Peripheral base addresses
PERIPH_BASE = 0x40000000
APB1_BASE = PERIPH_BASE
APB2_BASE = PERIPH_BASE + 0x00010000
AHB_BASE = PERIPH_BASE + 0x00020000

# GPIO
GPIOA_BASE = 0x40010800
GPIOB_BASE = 0x40010C00
GPIOC_BASE = 0x40011000
GPIOD_BASE = 0x40011400
GPIOE_BASE = 0x40011800

# Other peripherals
RCC_BASE = 0x40021000
SPI3_BASE = 0x40003C00
ADC1_BASE = 0x40012400
TIM2_BASE = 0x40000000
TIM3_BASE = 0x40000400
TIM4_BASE = 0x40000800
USART1_BASE = 0x40013800
USART2_BASE = 0x40004400
AFIO_BASE = 0x40010000
EXTI_BASE = 0x40010400

# System
SYSTICK_BASE = 0xE000E010
NVIC_BASE = 0xE000E100
SCB_BASE = 0xE000ED00

# Bit-band
PERIPH_BB_BASE = 0x42000000
PERIPH_BB_END = 0x43FFFFFF

# GPIO register offsets
GPIO_CRL = 0x00
GPIO_CRH = 0x04
GPIO_IDR = 0x08
GPIO_ODR = 0x0C
GPIO_BSRR = 0x10
GPIO_BRR = 0x14
GPIO_LCKR = 0x18

# SPI register offsets
SPI_CR1 = 0x00
SPI_CR2 = 0x04
SPI_SR = 0x08
SPI_DR = 0x0C

# RCC register offsets
RCC_CR = 0x00
RCC_CFGR = 0x04
RCC_APB2ENR = 0x18
RCC_APB1ENR = 0x1C
