#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 OliPi Project

# screens/HDMI.py

import time
import os
import subprocess
import mmap
import ctypes
import fcntl
import atexit
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from .rgb565_converter import convert_image_to_rgb565
from ..core_config import get_config

# --- Performance monitoring ---
PERF_DEBUG = True
_perf_count = 0
_perf_total = 0.0
_perf_resize = 0.0
_perf_convert = 0.0
_perf_write = 0.0
_perf_vsync = 0.0

# --- HDMI framebuffer ---
FB_NAME = "vc4drmfb"

def get_hdmi_fb():
    graphics_path = "/sys/class/graphics"
    for fb in os.listdir(graphics_path):
        fb_path = os.path.join(graphics_path, fb)
        if not os.path.isfile(os.path.join(fb_path, "name")):
            continue
        try:
            with open(os.path.join(fb_path, "name")) as f:
                name = f.read().strip()
        except OSError:
            continue
        if name == FB_NAME:
            fb_device = f"/dev/{fb}"
            if not os.path.exists(fb_device):
                continue
            return fb_device
    return None

def get_fb_info(fb_dev):
    fb_name = os.path.basename(fb_dev)
    fb_path = f"/sys/class/graphics/{fb_name}"
    try:
        with open(f"{fb_path}/virtual_size") as f:
            fb_width, fb_height = map(int, f.read().strip().split(","))
        with open(f"{fb_path}/stride") as f:
            fb_stride = int(f.read().strip())
        with open(f"{fb_path}/bits_per_pixel") as f:
            fb_bpp = int(f.read().strip())
    except (OSError, ValueError) as e:
        raise RuntimeError(
            f"Unable to read HDMI framebuffer information "
            f"from {fb_path}: {e}"
        ) from e
    if fb_width <= 0 or fb_height <= 0:
        raise RuntimeError(
            f"Invalid HDMI framebuffer size: "
            f"{fb_width}x{fb_height}"
        )
    if fb_stride < fb_width * (fb_bpp // 8):
        raise RuntimeError(
            f"Invalid HDMI framebuffer stride: "
            f"{fb_stride} bytes for {fb_width}x{fb_height}, "
            f"{fb_bpp} bpp"
        )
    return fb_width, fb_height, fb_stride, fb_bpp

FB_DEVICE = get_hdmi_fb()

if FB_DEVICE is None:
    raise RuntimeError(f"HDMI framebuffer '{FB_NAME}' not found")

FB_WIDTH, FB_HEIGHT, FB_STRIDE, FB_BPP = get_fb_info(FB_DEVICE)

if FB_BPP != 16:
    raise RuntimeError(f"Unsupported HDMI framebuffer format: {FB_BPP} bpp (RGB565/16 bpp required)")

BACKLIGHT_PATH = f"/sys/class/backlight/{FB_NAME}/bl_power"

# --- Screen configuration ---
HDMI_MODE = get_config("screen", "hdmi_mode", fallback="fullscreen", type=str).lower()
overlay_w = FB_WIDTH // 2
overlay_h = FB_HEIGHT // 2
if HDMI_MODE not in ("fullscreen", "overlay"):
    raise ValueError(f"Invalid HDMI mode: {HDMI_MODE}")
UI_WIDTH = get_config("screen", "width", fallback=800, type=int) if HDMI_MODE == "fullscreen" else get_config("screen", "overlay_width", fallback=overlay_w, type=int)
UI_HEIGHT = get_config("screen", "height", fallback=400, type=int) if HDMI_MODE == "fullscreen" else get_config("screen", "overlay_height", fallback=overlay_h, type=int)
DISPLAY_FORMAT = get_config("screen", "display_format", fallback="RGB", type=str).upper()
BGR = DISPLAY_FORMAT == "BGR"
INVERT = get_config("screen", "invert", fallback=False, type=bool)
DIAG_INCH = get_config("screen", "diag", fallback=17.5, type=float)
ROTATION = get_config("screen", "rotation", fallback=0, type=int)
if ROTATION not in (0, 90, 180, 270):
    raise ValueError(f"Invalid screen rotation: {ROTATION}")
if ROTATION in (90, 270):
    width, height = UI_HEIGHT, UI_WIDTH
else:
    width, height = UI_WIDTH, UI_HEIGHT

print(f"HDMI mode: {HDMI_MODE} | UI: {width}x{height}")


# --- HDMI terminal ---
TTY_DEVICE = "/dev/tty1"
_tty_fd = None

def _get_tty_fd():
    global _tty_fd
    if _tty_fd is None:
        try:
            _tty_fd = os.open(
                TTY_DEVICE,
                os.O_RDWR | os.O_NOCTTY
            )
        except OSError as e:
            print(f"HDMI: unable to open {TTY_DEVICE}: {e}")
            return None
    return _tty_fd

def redraw_terminal():
    """Force Linux to redraw the current virtual terminal."""
    try:
        active = Path("/sys/class/tty/tty0/active").read_text().strip()
        if not active.startswith("tty"):
            return False

        active_vt = int(active[3:])
        temporary_vt = 2 if active_vt != 2 else 3

        subprocess.run(
            ["sudo", "chvt", str(temporary_vt)],
            check=True
        )
        subprocess.run(
            ["sudo", "chvt", str(active_vt)],
            check=True
        )

        return True

    except (OSError, subprocess.CalledProcessError, ValueError) as e:
        print(f"HDMI: terminal redraw failed: {e}")
        return False

def _tty_write(data):
    fd = _get_tty_fd()
    if fd is None:
        return
    try:
        os.write(fd, data)
    except OSError as e:
        print(f"HDMI: terminal write failed: {e}")

def prepare_terminal():
    if HDMI_MODE == "fullscreen":
        _tty_write(b"\033[?25l")  # Hide cursor
    else:
        _tty_write(b"\033[?25h")  # Show cursor
        redraw_terminal()

def restore_terminal():
    _tty_write(b"\033[?25h")  # Show cursor


atexit.register(restore_terminal)

# --- DRM VBlank synchronization ---
DRM_IOCTL_WAIT_VBLANK = 0xC010643A
DRM_IOCTL_MODE_GETRESOURCES = 0xC04064A0
DRM_IOCTL_MODE_GETCONNECTOR = 0xC05064A7
DRM_IOCTL_MODE_GETENCODER = 0xC01464A6

DRM_VBLANK_RELATIVE = 0x01

_drm_fd = None
_vblank_disabled = False

class DRMResources(ctypes.Structure):
    _fields_ = [
        ("fb_id_ptr", ctypes.c_uint64),
        ("crtc_id_ptr", ctypes.c_uint64),
        ("connector_id_ptr", ctypes.c_uint64),
        ("encoder_id_ptr", ctypes.c_uint64),
        ("count_fbs", ctypes.c_uint32),
        ("count_crtcs", ctypes.c_uint32),
        ("count_connectors", ctypes.c_uint32),
        ("count_encoders", ctypes.c_uint32),
        ("min_width", ctypes.c_uint32),
        ("max_width", ctypes.c_uint32),
        ("min_height", ctypes.c_uint32),
        ("max_height", ctypes.c_uint32),
    ]

class DRMConnector(ctypes.Structure):
    _fields_ = [
        ("encoders_ptr", ctypes.c_uint64),
        ("modes_ptr", ctypes.c_uint64),
        ("props_ptr", ctypes.c_uint64),
        ("prop_values_ptr", ctypes.c_uint64),
        ("count_modes", ctypes.c_uint32),
        ("count_props", ctypes.c_uint32),
        ("count_encoders", ctypes.c_uint32),
        ("encoder_id", ctypes.c_uint32),
        ("connector_id", ctypes.c_uint32),
        ("connector_type", ctypes.c_uint32),
        ("connector_type_id", ctypes.c_uint32),
        ("connection", ctypes.c_uint32),
        ("mm_width", ctypes.c_uint32),
        ("mm_height", ctypes.c_uint32),
        ("subpixel", ctypes.c_uint32),
        ("pad", ctypes.c_uint32),
    ]

class DRMEncoder(ctypes.Structure):
    _fields_ = [
        ("encoder_id", ctypes.c_uint32),
        ("encoder_type", ctypes.c_uint32),
        ("crtc_id", ctypes.c_uint32),
        ("possible_crtcs", ctypes.c_uint32),
        ("possible_clones", ctypes.c_uint32),
    ]

class VBlankRequest(ctypes.Structure):
    _fields_ = [
        ("type", ctypes.c_uint),
        ("sequence", ctypes.c_uint),
        ("signal", ctypes.c_ulong),
    ]

class VBlankReply(ctypes.Structure):
    _fields_ = [
        ("type", ctypes.c_uint),
        ("sequence", ctypes.c_uint),
        ("tval_sec", ctypes.c_long),
        ("tval_usec", ctypes.c_long),
    ]

class VBlank(ctypes.Union):
    _fields_ = [
        ("request", VBlankRequest),
        ("reply", VBlankReply),
    ]

def _get_drm_resources(fd):
    r = DRMResources()
    # retrieve the number of elements.
    fcntl.ioctl(fd, DRM_IOCTL_MODE_GETRESOURCES, r, True)
    fb_ids = (ctypes.c_uint32 * max(1, r.count_fbs))()
    crtc_ids = (ctypes.c_uint32 * max(1, r.count_crtcs))()
    connector_ids = (
        ctypes.c_uint32 * max(1, r.count_connectors)
    )()
    encoder_ids = (
        ctypes.c_uint32 * max(1, r.count_encoders)
    )()
    # Retrieve the ID.
    r.fb_id_ptr = ctypes.addressof(fb_ids)
    r.crtc_id_ptr = ctypes.addressof(crtc_ids)
    r.connector_id_ptr = ctypes.addressof(connector_ids)
    r.encoder_id_ptr = ctypes.addressof(encoder_ids)
    fcntl.ioctl(fd, DRM_IOCTL_MODE_GETRESOURCES, r, True)
    return (
        list(crtc_ids)[:r.count_crtcs],
        list(connector_ids)[:r.count_connectors],
    )

def _get_drm_connector(fd, connector_id):
    c = DRMConnector()
    c.connector_id = connector_id
    # Retrieve the required sizes.
    try:
        fcntl.ioctl(fd, DRM_IOCTL_MODE_GETCONNECTOR, c, True)
    except OSError as e:
        if e.errno != 28:  # ENOSPC
            raise
    encoders = (
        ctypes.c_uint32 * max(1, c.count_encoders)
    )()
    # drm_mode_modeinfo takes up 88 bytes.
    modes = ctypes.create_string_buffer(
        max(1, c.count_modes) * 88
    )
    props = (
        ctypes.c_uint32 * max(1, c.count_props)
    )()
    values = (
        ctypes.c_uint64 * max(1, c.count_props)
    )()
    c.encoders_ptr = ctypes.addressof(encoders)
    c.modes_ptr = ctypes.addressof(modes)
    c.props_ptr = ctypes.addressof(props)
    c.prop_values_ptr = ctypes.addressof(values)
    fcntl.ioctl(fd, DRM_IOCTL_MODE_GETCONNECTOR, c, True)
    return c

def _get_drm_encoder(fd, encoder_id):
    e = DRMEncoder()
    e.encoder_id = encoder_id
    fcntl.ioctl(fd, DRM_IOCTL_MODE_GETENCODER, e, True)
    return e

def detect_drm_crtc():
    # Find the DRM card associated with the HDMI framebuffer.
    fb_name = os.path.basename(FB_DEVICE)
    fb_sysfs = (
        Path("/sys/class/graphics") / fb_name / "device"
    ).resolve()
    drm_card = None
    for card in sorted(Path("/sys/class/drm").glob("card[0-9]*")):
        if not card.name[4:].isdigit():
            continue
        card_device = (card / "device").resolve()
        if card_device == fb_sysfs:
            drm_card = card
            break
    if drm_card is None:
        print("HDMI DRM: no matching DRM card found")
        return None, None
    drm_device = f"/dev/dri/{drm_card.name}"
    if not os.path.exists(drm_device):
        print(f"HDMI DRM: device not found: {drm_device}")
        return None, None
    print(f"HDMI DRM card: {drm_device}")
    try:
        fd = os.open(drm_device, os.O_RDWR)
    except OSError as e:
        print(f"HDMI DRM: unable to open {drm_device}: {e}")
        return None, None
    try:
        crtc_ids, connector_ids = _get_drm_resources(fd)
        # Inspect only the HDMI connectors on this card.
        active_crtcs = set()
        for connector_path in sorted(
            Path("/sys/class/drm").glob(
                f"{drm_card.name}-HDMI-A-*"
            )
        ):
            try:
                connector_id = int(
                    (connector_path / "connector_id").read_text().strip()
                )
            except (OSError, ValueError):
                continue
            if connector_id not in connector_ids:
                continue
            try:
                connector = _get_drm_connector(fd, connector_id)
                # Connector connected and encoder actually active.
                if connector.connection != 1 or not connector.encoder_id:
                    continue
                encoder = _get_drm_encoder(
                    fd, connector.encoder_id
                )
                if not encoder.crtc_id:
                    continue
                if encoder.crtc_id not in crtc_ids:
                    continue
                crtc_index = crtc_ids.index(encoder.crtc_id)
                print(
                    f"HDMI {connector_path.name}: "
                    f"connector={connector_id}, "
                    f"encoder={connector.encoder_id}, "
                    f"CRTC={encoder.crtc_id}, "
                    f"index={crtc_index}"
                )
                active_crtcs.add(crtc_index)
            except OSError as e:
                print(
                    f"HDMI DRM: connector {connector_id} "
                    f"query failed: {e}"
                )
        # No active HDMI.
        if not active_crtcs:
            print("HDMI DRM: no active HDMI connector")
            return None, None
        # Multiple HDMI outputs on different CRTCs: Do not choose arbitrarily.
        if len(active_crtcs) > 1:
            print(
                "HDMI DRM: multiple active CRTCs, "
                "VBlank synchronization disabled"
            )
            return None, None
        crtc_index = active_crtcs.pop()
        return drm_device, crtc_index
    except OSError as e:
        print(f"HDMI DRM: detection failed: {e}")
        return None, None
    finally:
        os.close(fd)

DRM_DEVICE, HDMI_CRTC_INDEX = detect_drm_crtc()

if DRM_DEVICE is None:
    print("HDMI VBlank synchronization unavailable")

def wait_vblank():
    global _drm_fd, _vblank_disabled
    if _vblank_disabled or HDMI_CRTC_INDEX is None:
        return
    if _drm_fd is None:
        try:
            _drm_fd = os.open(DRM_DEVICE, os.O_RDWR)
        except OSError as e:
            print(f"HDMI VBlank: unable to open DRM device: {e}")
            _vblank_disabled = True
            return
    vbl = VBlank()
    vbl.request.type = (
        DRM_VBLANK_RELATIVE | (HDMI_CRTC_INDEX << 1)
    )
    vbl.request.sequence = 1
    try:
        fcntl.ioctl(
            _drm_fd,
            DRM_IOCTL_WAIT_VBLANK,
            vbl,
            True
        )
    except OSError as e:
        print(f"HDMI VBlank: synchronization failed: {e}")

        os.close(_drm_fd)
        _drm_fd = None
        _vblank_disabled = True

# --- Logical image ---
image = Image.new("RGB", (width, height))
draw = ImageDraw.Draw(image)

# --- Framebuffer mapping ---
_fb_fd = None
_fb_map = None

def _ensure_fb_mapping():
    global _fb_fd, _fb_map
    if _fb_map is None:
        fb_size = FB_STRIDE * FB_HEIGHT
        _fb_fd = os.open(FB_DEVICE, os.O_RDWR)
        try:
            _fb_map = mmap.mmap(
                _fb_fd,
                fb_size,
                access=mmap.ACCESS_WRITE
            )
        except Exception:
            os.close(_fb_fd)
            _fb_fd = None
            raise
    return _fb_map

def clear_framebuffer():
    """Clear the entire HDMI framebuffer to black."""
    fb = _ensure_fb_mapping()
    fb[:] = b"\x00" * (FB_STRIDE * FB_HEIGHT)

# --- Display refresh ---
def refresh(img: Image.Image = None):
    global _perf_count, _perf_total
    global _perf_resize, _perf_convert, _perf_write, _perf_vsync
    perf_start = time.perf_counter() if PERF_DEBUG else 0
    buf_img = img if img is not None else image
    src_w, src_h = buf_img.size
    # Output dimensions after rotation
    if ROTATION in (90, 270):
        w, h = src_h, src_w
    else:
        w, h = src_w, src_h
    # Resize if necessary
    if w > FB_WIDTH or h > FB_HEIGHT:
        t = time.perf_counter() if PERF_DEBUG else 0
        scale = min(FB_WIDTH / w, FB_HEIGHT / h)
        new_w = max(1, int(src_w * scale))
        new_h = max(1, int(src_h * scale))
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
    # Position on framebuffer
    if HDMI_MODE == "overlay":
        x_off = FB_WIDTH - w
        y_off = 0
    else:
        x_off = (FB_WIDTH - w) // 2
        y_off = (FB_HEIGHT - h) // 2
    # RGB888 -> RGB565, including C rotation
    t = time.perf_counter() if PERF_DEBUG else 0
    rgb565_mv = convert_image_to_rgb565(buf_img, ROTATION, INVERT, BGR)
    if PERF_DEBUG:
        _perf_convert += time.perf_counter() - t
    # Wait for HDMI VBlank
    if PERF_DEBUG:
        t_vsync = time.perf_counter()
    wait_vblank()
    if PERF_DEBUG:
        vsync_ms = (time.perf_counter() - t_vsync) * 1000
        _perf_vsync += vsync_ms / 1000
    # Write framebuffer
    t = time.perf_counter() if PERF_DEBUG else 0
    try:
        fb = _ensure_fb_mapping()
        img_line_bytes = w * 2
        start = 0
        for row in range(h):
            fb_offset = (
                (y_off + row) * FB_STRIDE + x_off * 2
            )
            end = start + img_line_bytes
            fb[fb_offset:fb_offset + img_line_bytes] = rgb565_mv[start:end]
            start = end
    except PermissionError:
        raise PermissionError(
            f"Need root or write permission for {FB_DEVICE}"
        )
    except OSError as e:
        print("refresh mmap error:", e)
    if PERF_DEBUG:
        _perf_write += time.perf_counter() - t
        _perf_count += 1
        _perf_total += time.perf_counter() - perf_start
        if _perf_count >= 100:
            n = _perf_count
            avg_total = _perf_total / n
            print(
                f"HDMI PERF ({w}x{h}, FB {FB_WIDTH}x{FB_HEIGHT}) | "
                f"avg_total={avg_total * 1000:.2f} ms "
                f"resize={_perf_resize / n * 1000:.2f} ms "
                f"convert_c={_perf_convert / n * 1000:.2f} ms "
                f"write={_perf_write / n * 1000:.2f} ms "
                f"vsync={_perf_vsync / n * 1000:.2f} ms "
                f"FPS={1 / avg_total:.1f}"
            )
            _perf_count = 0
            _perf_total = 0.0
            _perf_resize = 0.0
            _perf_convert = 0.0
            _perf_write = 0.0
            _perf_vsync = 0.0

# --- Display control ---
def clear_display():
    draw.rectangle((0, 0, width - 1, height - 1), fill=(0, 0, 0))
    refresh()

def poweroff_safe():
    if os.path.exists(BACKLIGHT_PATH):
        try:
            result = subprocess.run(
                ["sudo", "tee", BACKLIGHT_PATH],
                input=b"1\n",
                check=False,
                capture_output=True
            )
            if result.returncode != 0:
                print(f"Backlight OFF failed for {FB_NAME}: "
                      f"{result.stderr.decode().strip()}")
        except OSError as e:
            print(f"Backlight OFF failed for {FB_NAME}: {e}")
    clear_display()

def poweron_safe():
    if os.path.exists(BACKLIGHT_PATH):
        try:
            result = subprocess.run(
                ["sudo", "tee", BACKLIGHT_PATH],
                input=b"0\n",
                check=False,
                capture_output=True
            )
            if result.returncode != 0:
                print(f"Backlight ON failed for {FB_NAME}: "
                      f"{result.stderr.decode().strip()}")
        except OSError as e:
            print(f"Backlight ON failed for {FB_NAME}: {e}")
    refresh()

# --- Initial display setup ---
prepare_terminal()

if HDMI_MODE == "fullscreen":
    clear_framebuffer()

refresh()
