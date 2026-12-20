/*
 * SPDX-License-Identifier: GPL-3.0-or-later
 * Copyright 2026 OliPi Project
 *
 * RGB888/RGB to RGB565 optimized converter.
 * Includes direct Pillow image memory access.
 */

#include <stdint.h>
#include <Python.h>
#include "Imaging.h"

static inline void convert_pixel(
    const uint8_t *src,
    uint8_t *dst,
    int invert,
    int bgr
) {
    uint8_t r = src[0];
    uint8_t g = src[1];
    uint8_t b = src[2];

    // Swap RGB -> BGR
    if (bgr) {
        uint8_t tmp = r;
        r = b;
        b = tmp;
    }

    // Invert colors
    if (invert) {
        r = 255 - r;
        g = 255 - g;
        b = 255 - b;
    }

    uint16_t pixel =
    ((r & 0xF8) << 8) |
    ((g & 0xFC) << 3) |
    (b >> 3);

    dst[0] = pixel & 0xFF;
    dst[1] = pixel >> 8;
}

int pillow_rgb_to_rgb565(
    void *im_ptr,
    uint8_t *dst,
    int rotation,
    int invert,
    int bgr
) {
    Imaging im = (Imaging)im_ptr;

    if (!im || !dst ||
        im->mode != IMAGING_MODE_RGB ||
        im->pixelsize != 4 ||
        !im->image ||
        im->xsize <= 0 ||
        im->ysize <= 0) {
        return 0;
        }

        int width = im->xsize;
    int height = im->ysize;

    int out_width = (rotation == 90 || rotation == 270)
    ? height : width;

    if (rotation == 0) {
        for (int y = 0; y < height; y++) {
            const uint8_t *src = (const uint8_t *)im->image[y];

            for (int x = 0; x < width; x++) {
                convert_pixel(
                    src + x * 4,
                    dst + (y * width + x) * 2,
                              invert,
                              bgr
                );
            }
        }
        return 1;
    }

    if (rotation == 180) {
        for (int y = 0; y < height; y++) {
            const uint8_t *src = (const uint8_t *)im->image[y];

            for (int x = 0; x < width; x++) {
                int dst_index =
                (height * width - 1 - (y * width + x)) * 2;

                convert_pixel(
                    src + x * 4,
                    dst + dst_index,
                    invert,
                    bgr
                );
            }
        }
        return 1;
    }

    if (rotation == 90 || rotation == 270) {
        for (int y = 0; y < height; y++) {
            const uint8_t *src = (const uint8_t *)im->image[y];

            for (int x = 0; x < width; x++) {
                int dx, dy;

                if (rotation == 90) {
                    dx = height - 1 - y;
                    dy = x;
                } else {
                    dx = y;
                    dy = width - 1 - x;
                }

                int dst_index = (dy * out_width + dx) * 2;

                convert_pixel(
                    src + x * 4,
                    dst + dst_index,
                    invert,
                    bgr
                );
            }
        }
        return 1;
    }

    return 0;
}

void rgb888_to_rgb565(
    const uint8_t *src,
    uint8_t *dst,
    int width,
    int height,
    int rotation,
    int invert,
    int bgr
) {
    int out_width = (rotation == 90 || rotation == 270)
    ? height : width;

    if (rotation == 0) {
        int pixels = width * height;

        for (int i = 0; i < pixels; i++) {
            convert_pixel(
                src + i * 3,
                dst + i * 2,
                invert,
                bgr
            );
        }

        return;
    }

    // Rotation 180°
    if (rotation == 180) {
        for (int i = 0; i < width * height; i++) {
            int src_index = (width * height - 1 - i) * 3;

            convert_pixel(
                src + src_index,
                dst + i * 2,
                invert,
                bgr
            );
        }

        return;
    }

    // Rotation 90° and 270°
    if (rotation == 90 || rotation == 270) {
        const int TILE_SIZE = 64;

        for (int y0 = 0; y0 < height; y0 += TILE_SIZE) {
            for (int x0 = 0; x0 < width; x0 += TILE_SIZE) {

                int y_end = y0 + TILE_SIZE;
                int x_end = x0 + TILE_SIZE;

                if (y_end > height) y_end = height;
                if (x_end > width) x_end = width;

                for (int sy = y0; sy < y_end; sy++) {
                    for (int sx = x0; sx < x_end; sx++) {

                        int src_index = (sy * width + sx) * 3;
                        int dst_index;

                        if (rotation == 90) {
                            int dx = height - 1 - sy;
                            int dy = sx;
                            dst_index = (dy * out_width + dx) * 2;
                        } else {
                            int dx = sy;
                            int dy = width - 1 - sx;
                            dst_index = (dy * out_width + dx) * 2;
                        }

                        convert_pixel(
                            src + src_index,
                            dst + dst_index,
                            invert,
                            bgr
                        );
                    }
                }
            }
        }
    }
}
