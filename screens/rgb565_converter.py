#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 OliPi Project

# screens/rgb565_converter.py

import ctypes
from pathlib import Path
from PIL import __version__ as PILLOW_VERSION

PILLOW_DIRECT_SUPPORTED = PILLOW_VERSION == "13.0.0"

if not PILLOW_DIRECT_SUPPORTED:
    print(
        f"RGB565: Pillow {PILLOW_VERSION}, "
        "direct conversion disabled (using fallback)"
    )

_lib_path = str(Path(__file__).with_name("rgb565.so"))

# Standard converter
_rgb565_lib = ctypes.CDLL(_lib_path)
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

# Direct Pillow converter
_rgb565_pillow_lib = ctypes.PyDLL(_lib_path)
_rgb565_pillow = _rgb565_pillow_lib.pillow_rgb_to_rgb565
_rgb565_pillow.argtypes = [
    ctypes.c_void_p,
    ctypes.POINTER(ctypes.c_uint8),
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
]
_rgb565_pillow.restype = ctypes.c_int

_PyCapsule_GetPointer = ctypes.pythonapi.PyCapsule_GetPointer
_PyCapsule_GetPointer.argtypes = [
    ctypes.py_object,
    ctypes.c_char_p,
]
_PyCapsule_GetPointer.restype = ctypes.c_void_p

_rgb565_buf = None


def _ensure_rgb565_buf(size):
    global _rgb565_buf

    if _rgb565_buf is None or len(_rgb565_buf) < size:
        _rgb565_buf = bytearray(size)


def convert_image_to_rgb565(img, rotation=0, invert=False, bgr=False):
    if rotation not in (0, 90, 180, 270):
        raise ValueError(f"Invalid rotation: {rotation}")

    if img.mode != "RGB":
        img = img.convert("RGB")

    w, h = img.size
    size = w * h * 2

    _ensure_rgb565_buf(size)

    dst_ptr = (ctypes.c_uint8 * size).from_buffer(_rgb565_buf)

    # Direct access to Pillow memory
    if PILLOW_DIRECT_SUPPORTED:
        try:
            capsule = img.im.ptr
            im_ptr = _PyCapsule_GetPointer(
                capsule,
                b"Pillow Imaging"
            )
        except (AttributeError, TypeError, ValueError, ctypes.ArgumentError):
            im_ptr = None

        if im_ptr:
            if _rgb565_pillow(
                im_ptr,
                dst_ptr,
                rotation,
                int(invert),
                int(bgr)
            ):
                return memoryview(_rgb565_buf)[:size]

    # Fallback: standard RGB888 conversion
    raw = img.tobytes("raw", "RGB")

    src_ptr = ctypes.cast(
        ctypes.c_char_p(raw),
        ctypes.POINTER(ctypes.c_uint8)
    )

    _rgb565_c(
        src_ptr,
        dst_ptr,
        w,
        h,
        rotation,
        int(invert),
        int(bgr)
    )

    return memoryview(_rgb565_buf)[:size]
