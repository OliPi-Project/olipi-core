#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2025 OliPi Project

# screens/ST7789V_DRM.py

import time
import os
import subprocess
import ctypes
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from ..core_config import get_config

# --- Performance monitoring ---
PERF_DEBUG = True
_perf_count = 0
_perf_total = 0.0
_perf_resize = 0.0
_perf_convert = 0.0
_perf_write = 0.0

# --- Screen configuration ---
PHYSICAL_WIDTH = get_config("screen", "width", fallback=240, type=int)
PHYSICAL_HEIGHT = get_config("screen", "height", fallback=320, type=int)
DISPLAY_FORMAT = get_config("screen", "display_format", fallback="RGB", type=str).upper()
BGR = DISPLAY_FORMAT == "BGR"
INVERT = get_config("screen", "invert", fallback=False, type=bool)
DIAG_INCH = get_config("screen", "diag", fallback=2.0, type=float)
ROTATION = get_config("screen", "rotation", fallback=90, type=int)
if ROTATION not in (0, 90, 180, 270):
    raise ValueError(f"Invalid screen rotation: {ROTATION}")
if ROTATION in (90, 270):
    width = PHYSICAL_HEIGHT
    height = PHYSICAL_WIDTH
else:
    width = PHYSICAL_WIDTH
    height = PHYSICAL_HEIGHT

# --- C RGB888 -> RGB565 conversion ---
_rgb565_lib = ctypes.CDLL(str(Path(__file__).with_name("rgb565.so")))
_rgb565_c = _rgb565_lib.rgb888_to_rgb565
_rgb565_c.argtypes = [
    ctypes.POINTER(ctypes.c_uint8),
    ctypes.POINTER(ctypes.c_uint8),
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
]
_rgb565_c.restype = None

# --- Framebuffer information ---
FB_NAME = "panel-mipi-dbid"

def get_fb():
    for fb in os.listdir("/sys/class/graphics"):
        name_path = f"/sys/class/graphics/{fb}/name"
        if not os.path.exists(name_path):
            continue
        with open(name_path) as f:
            if f.read().strip() == FB_NAME:
                return f"/dev/{fb}"
    return None

FB_DEVICE = get_fb()

def get_fb_info(fb_dev):
    fb_name = os.path.basename(fb_dev)
    fb_path = f"/sys/class/graphics/{fb_name}"
    try:
        with open(f"{fb_path}/virtual_size") as f:
            fb_width, fb_height = map(
                int, f.read().strip().split(",")
            )
        with open(f"{fb_path}/stride") as f:
            fb_stride = int(f.read().strip())
        with open(f"{fb_path}/bits_per_pixel") as f:
            fb_bpp = int(f.read().strip())
    except (OSError, ValueError) as e:
        raise RuntimeError(
            f"Unable to read ST7789 framebuffer information "
            f"from {fb_path}: {e}"
        ) from e
    if fb_width <= 0 or fb_height <= 0:
        raise RuntimeError(
            f"Invalid ST7789 framebuffer size: "
            f"{fb_width}x{fb_height}"
        )
    if fb_bpp != 16:
        raise RuntimeError(
            f"Unsupported ST7789 framebuffer format: "
            f"{fb_bpp} bpp (RGB565/16 bpp required)"
        )
    if fb_stride < fb_width * 2:
        raise RuntimeError(
            f"Invalid ST7789 framebuffer stride: "
            f"{fb_stride} bytes for {fb_width}x{fb_height}"
        )
    return fb_width, fb_height, fb_stride, fb_bpp

if FB_DEVICE is None:
    raise RuntimeError(
        f"ST7789 framebuffer '{FB_NAME}' not found"
    )

FB_WIDTH, FB_HEIGHT, FB_STRIDE, FB_BPP = get_fb_info(FB_DEVICE)

FB_BLANK_PATH = (
    f"/sys/class/graphics/{os.path.basename(FB_DEVICE)}/blank"
)
BACKLIGHT_PATH = "/sys/class/backlight/backlight_gpio/bl_power"

# Create an in-memory PIL image and a draw handle (these are the logical drawing surface)
image = Image.new("RGB", (width, height))
draw = ImageDraw.Draw(image)

WRITE_BLOCK_ROWS = 32

# reusable buffers (module-level)
_rgb565_buf = None

def _ensure_rgb565_buf(w, h):
    """Ensure _rgb565_buf exists and is large enough for w*h*2 bytes."""
    global _rgb565_buf
    needed = w * h * 2
    if (_rgb565_buf is None) or (len(_rgb565_buf) < needed):
        # allocate as bytearray to allow fast memoryview slices and direct assignment
        _rgb565_buf = bytearray(needed)

def _convert_image_to_rgb565_into_buf(buf_img):
    w, h = buf_img.size
    size = w * h * 2
    _ensure_rgb565_buf(w, h)
    raw = buf_img.tobytes("raw", "RGB")
    src_ptr = ctypes.cast(
        ctypes.c_char_p(raw),
        ctypes.POINTER(ctypes.c_uint8)
    )
    dst_ptr = (ctypes.c_uint8 * size).from_buffer(_rgb565_buf)
    _rgb565_c(
        src_ptr,
        dst_ptr,
        w,
        h,
        ROTATION,
        int(INVERT),
        int(BGR)
    )
    return memoryview(_rgb565_buf)[:size]

def refresh(img: Image.Image = None):
    global _perf_count, _perf_total
    global _perf_resize, _perf_convert, _perf_write
    perf_start = time.perf_counter() if PERF_DEBUG else 0
    buf_img = img if img is not None else image
    # Dimensions after C rotation
    if ROTATION in (90, 270):
        w, h = buf_img.height, buf_img.width
    else:
        w, h = buf_img.size
    # Resize if necessary
    if w > FB_WIDTH or h > FB_HEIGHT:
        t = time.perf_counter() if PERF_DEBUG else 0
        scale = min(FB_WIDTH / w, FB_HEIGHT / h)
        new_w = max(1, int(buf_img.width * scale))
        new_h = max(1, int(buf_img.height * scale))
        buf_img = buf_img.resize(
            (new_w, new_h),
            Image.Resampling.NEAREST
        )
        if ROTATION in (90, 270):
            w, h = new_h, new_w
        else:
            w, h = new_w, new_h
        if PERF_DEBUG:
            _perf_resize += time.perf_counter() - t
    x_off = (FB_WIDTH - w) // 2
    y_off = (FB_HEIGHT - h) // 2
    if x_off == 0 and w == FB_WIDTH and FB_STRIDE == FB_WIDTH * 2:
        block_rows = WRITE_BLOCK_ROWS
    else:
        block_rows = 1
    # RGB565 conversion
    t = time.perf_counter() if PERF_DEBUG else 0
    rgb565_mv = _convert_image_to_rgb565_into_buf(buf_img)
    if PERF_DEBUG:
        _perf_convert += time.perf_counter() - t
    line_bytes = w * 2
    # Framebuffer write
    t = time.perf_counter() if PERF_DEBUG else 0
    try:
        fd = os.open(FB_DEVICE, os.O_WRONLY)
        try:
            start = 0
            for row in range(0, h, block_rows):
                block_rows_current = min(block_rows, h - row)
                block_bytes = block_rows_current * line_bytes
                fb_offset = (y_off + row) * FB_STRIDE + x_off * 2
                os.lseek(fd, fb_offset, os.SEEK_SET)
                mv = rgb565_mv[start:start + block_bytes]
                written = 0
                while written < len(mv):
                    wlen = os.write(fd, mv[written:])
                    if wlen == 0:
                        raise OSError("fb write returned 0")
                    written += wlen
                start += block_bytes
        finally:
            os.close(fd)
    except PermissionError:
        raise PermissionError(f"need root or write perm for {FB_DEVICE}")
    except OSError as e:
        print("refresh write error:", e)
    if PERF_DEBUG:
        _perf_write += time.perf_counter() - t
        _perf_count += 1
        _perf_total += time.perf_counter() - perf_start
        if _perf_count >= 100:
            n = _perf_count
            avg_total = _perf_total / n
            print(
                f"ST7789 PERF ({w}x{h}, FB {FB_WIDTH}x{FB_HEIGHT}) | "
                f"avg_total={avg_total * 1000:.2f} ms "
                f"resize={_perf_resize / n * 1000:.2f} ms "
                f"convert_c={_perf_convert / n * 1000:.2f} ms "
                f"write={_perf_write / n * 1000:.2f} ms "
                f"FPS={1 / avg_total:.1f}"
            )
            _perf_count = 0
            _perf_total = 0.0
            _perf_resize = 0.0
            _perf_convert = 0.0
            _perf_write = 0.0

def _write_sysfs(path, value):
    if not os.path.exists(path):
        print(f"ST7789: sysfs path not found: {path}")
        return
    try:
        result = subprocess.run(
            ["sudo", "tee", path],
            input=f"{value}\n".encode(),
            check=False,
            capture_output=True
        )
        if result.returncode != 0:
            print(
                f"ST7789: unable to write {value} to {path}: "
                f"{result.stderr.decode().strip()}"
            )
    except OSError as e:
        print(f"ST7789: sysfs write failed for {path}: {e}")

def clear_display():
    draw.rectangle((0, 0, width, height), fill=(0, 0, 0))
    refresh()

def poweroff_safe():
    clear_display()
    _write_sysfs(BACKLIGHT_PATH, 4)


def poweron_safe():
    _write_sysfs(FB_BLANK_PATH, 0)
    _write_sysfs(BACKLIGHT_PATH, 0)
    refresh()

# Wake up DRM framebuffer and backlight
_write_sysfs(FB_BLANK_PATH, 0)
_write_sysfs(BACKLIGHT_PATH, 0)
