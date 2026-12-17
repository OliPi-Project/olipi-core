#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2025 OliPi Project

SCREEN_METADATA = {
    'SSD1305 I2C             ':  {"resolution": "128x32", "width": 128, "height": 32, "type": "i2c", "id": "SSD1305", "color": "MONO"},
    'SSD1305 SPI             ':  {"resolution": "128x32", "width": 128, "height": 32, "type": "spi2c", "id": "SSD1305", "color": "MONO"},
    'SSD1306/09/15 I2C       ':  {"resolution": "128x64", "width": 128, "height": 64, "type": "i2c", "id": "SSD1306", "color": "MONO"},
    'SSD1306/09/15 SPI       ':  {"resolution": "128x64", "width": 128, "height": 64, "type": "spi2c", "id": "SSD1306", "color": "MONO"},
    'SSD1351 1.5" SPI        ':  {"resolution": "128x128", "width": 128, "height": 128, "type": "spi", "id": "SSD1351", "color": "BGR", "fbname": "ssd1351", "speed": "8000000", "txbuflen": "32768"},
    'ST7735 1.77" SPI        ':  {"resolution": "128x160", "width": 128, "height": 160, "type": "spi", "id": "ST7735R", "color": "RGB", "fbname": "st7735r", "speed": "14000000", "txbuflen": "40960"},
    'ST7789 1.9" SPI         ':  {"resolution": "170x320", "width": 170, "height": 320, "type": "spi", "id": "ST7789V", "color": "RGB", "fbname": "st7789v", "speed": "64000000", "txbuflen": "153600"},
    'ST7789 2"/2.4"/2.8" SPI ':  {"resolution": "240x320", "width": 240, "height": 320, "type": "spi", "id": "ST7789V", "color": "RGB", "fbname": "st7789v", "speed": "64000000", "txbuflen": "153600"},
    'HDMI Screens            ':  {"resolution": "Configurable", "width": 800, "height": 480,"type": "hdmi", "id": "HDMI", "color": "RGB"},
}

HDMI_RESOLUTIONS = {
    "480x320":    {"width": 480,   "height": 320},
    "800x480":    {"width": 800,   "height": 480},
    "1024x600":   {"width": 1024,  "height": 600},
    "1280x400":   {"width": 1280,  "height": 400},
    "1280x720":   {"width": 1280,  "height": 720},
    "1280x800":   {"width": 1280,  "height": 800},
}
