#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 OliPi Project

# screens/HDMITK.py

import os
import time
import subprocess
import threading
import queue
import tkinter as tk
from PIL import Image, ImageDraw, ImageTk, ImageFont
from ..core_config import get_config

os.environ["DISPLAY"] = ":0"

def _wait_for_x(timeout=15):
    """Wait until the X server accepts connections."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            result = subprocess.run(
                ["xdpyinfo"],
                env={**os.environ, "DISPLAY": ":0"},
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=2,
                check=False,
            )
            if result.returncode == 0:
                print("[HDMITK] X server ready", flush=True)
                return
        except (OSError, subprocess.TimeoutExpired):
            pass
        time.sleep(0.25)
    raise RuntimeError(
        "[HDMITK] X server unavailable after timeout"
    )

_wait_for_x()

# --- Configuration screen size (logical UI) ---
ROTATION = get_config("screen", "rotation", fallback=0, type=int)
DISPLAY_FORMAT = get_config("screen", "display_format", fallback="RGB", type=str)
INVERT = get_config("screen", "invert", fallback=False, type=bool)
DEFAULT_FONT_SCALE = 1.6

# --- UI screen size ---
UI_WIDTH = get_config("screen", "width", fallback=480, type=int)
UI_HEIGHT = get_config("screen", "height", fallback=320, type=int)

def _get_env_int(name):
    """Read an optional integer from the environment."""
    value = os.getenv(name)
    if value is None:
        return None

    try:
        return int(value)
    except ValueError:
        print(f"[HDMITK] Invalid {name}: {value!r}", flush=True)
        return None

# Optional window overrides (provided by the application)
WINDOW_WIDTH = _get_env_int("OLIPI_WINDOW_WIDTH")
WINDOW_HEIGHT = _get_env_int("OLIPI_WINDOW_HEIGHT")
WINDOW_X = _get_env_int("OLIPI_WINDOW_X")
WINDOW_Y = _get_env_int("OLIPI_WINDOW_Y")

# Default logical dimensions, respecting screen rotation
if ROTATION in (90, 270):
    width = UI_HEIGHT
    height = UI_WIDTH
else:
    width = UI_WIDTH
    height = UI_HEIGHT

# Optional dimensions override the configured UI dimensions
if WINDOW_WIDTH is not None and WINDOW_WIDTH > 0:
    width = WINDOW_WIDTH

if WINDOW_HEIGHT is not None and WINDOW_HEIGHT > 0:
    height = WINDOW_HEIGHT

# Logical PIL image & drawer
image = Image.new("RGB", (width, height))
draw = ImageDraw.Draw(image)

# Thread-safe queue for images to display
_img_queue = queue.Queue(maxsize=1)

# Window state
_root = None
_label = None
_photo = None

# Minimize / restore state
_minimized = False
_saved_geometry = None
_minimize_button = None
_icon_label = None
_hover_hide_job = None

_MINIMIZED_SIZE = 38
_MINIMIZED_MARGIN = 16
_MINIMIZE_BUTTON_W = 30
_MINIMIZE_BUTTON_H = 26

# Minimum window size
_MIN_W = 160
_MIN_H = 120

# Resize border detection
_RESIZE_BORDER = 8

# Interaction state
_dragging = False
_resize_mode = None

_drag_start_x = _drag_start_y = 0
_drag_orig_x = _drag_orig_y = 0
_resize_orig_w = _resize_orig_h = 0
_resize_start_x = _resize_start_y = 0

# update interval
_UPDATE_MS = 50

# Last displayed window size
_last_w = _last_h = 0

_display_img = None

# ------------------- Helpers -------------------

def _scale_and_letterbox(buf_img, target_w, target_h):
    """Resize proportionally and center on a black background."""

    src_w, src_h = buf_img.size

    scale = min(target_w / src_w, target_h / src_h)

    new_w = max(1, round(src_w * scale))
    new_h = max(1, round(src_h * scale))

    resized = buf_img.resize(
        (new_w, new_h),
        Image.Resampling.BILINEAR
    )

    result = Image.new("RGB", (target_w, target_h), (0, 0, 0))

    x = (target_w - new_w) // 2
    y = (target_h - new_h) // 2

    result.paste(resized, (x, y))

    return result

# ------------------- Public API -------------------

def refresh(img: Image.Image = None):
    """Queue an image to display, keeping the latest frame."""

    frame = img.copy() if img is not None else image.copy()

    try:
        _img_queue.put_nowait(frame)
    except queue.Full:
        try:
            _img_queue.get_nowait()
        except queue.Empty:
            pass

        try:
            _img_queue.put_nowait(frame)
        except queue.Full:
            pass

def clear_display():
    draw.rectangle((0, 0, width, height), fill=(0, 0, 0))
    refresh()

def poweroff_safe():
    clear_display()

def poweron_safe():
    pass

# ------------------- Minimize / restore -------------------

def _show_minimize_button(event=None):
    """Show the minimize control while the pointer is over the window."""
    global _hover_hide_job

    if _minimized or _minimize_button is None:
        return

    if _hover_hide_job is not None:
        try:
            _root.after_cancel(_hover_hide_job)
        except tk.TclError:
            pass
        _hover_hide_job = None

    _minimize_button.place(
        relx=1.0,
        x=-6,
        y=6,
        anchor="ne",
        width=_MINIMIZE_BUTTON_W,
        height=_MINIMIZE_BUTTON_H,
    )
    _minimize_button.lift()


def _schedule_hide_minimize_button(event=None):
    """Delay hiding so moving onto the button doesn't make it disappear."""
    global _hover_hide_job

    if _minimized or _root is None:
        return

    if _hover_hide_job is not None:
        try:
            _root.after_cancel(_hover_hide_job)
        except tk.TclError:
            pass

    _hover_hide_job = _root.after(180, _hide_minimize_button_if_outside)


def _hide_minimize_button_if_outside():
    global _hover_hide_job

    _hover_hide_job = None

    if _minimized or _minimize_button is None:
        return

    px = _root.winfo_pointerx()
    py = _root.winfo_pointery()
    x = _root.winfo_rootx()
    y = _root.winfo_rooty()

    if 0 <= px - x < _root.winfo_width() and 0 <= py - y < _root.winfo_height():
        return

    _minimize_button.place_forget()


def _minimize_window(event=None):
    """Replace the overlay with a small icon in the bottom-right corner."""
    global _minimized, _saved_geometry, _icon_label

    if _minimized:
        return "break"

    _root.update_idletasks()
    _saved_geometry = (
        _root.winfo_width(),
        _root.winfo_height(),
        _root.winfo_x(),
        _root.winfo_y(),
    )

    _minimized = True
    _minimize_button.place_forget()
    _label.pack_forget()

    _icon_label = tk.Label(
        _root,
        text="O",
        font=("DejaVu Sans", 13, "bold"),
        bg="#202830",
        fg="white",
        bd=1,
        relief="solid",
        cursor="hand2",
    )
    _icon_label.pack(fill="both", expand=True)
    _icon_label.bind("<ButtonPress-1>", _restore_window)

    screen_w = _root.winfo_screenwidth()
    screen_h = _root.winfo_screenheight()
    x = max(0, screen_w - _MINIMIZED_SIZE - _MINIMIZED_MARGIN)
    y = max(0, screen_h - _MINIMIZED_SIZE - _MINIMIZED_MARGIN)

    _root.geometry(
        f"{_MINIMIZED_SIZE}x{_MINIMIZED_SIZE}+{x}+{y}"
    )
    _root.config(cursor="hand2")

    print(
        f"[HDMITK] Minimized at +{x}+{y}; "
        f"saved geometry={_saved_geometry}",
        flush=True,
    )

    return "break"


def _restore_window(event=None):
    """Restore the overlay to its previous size and position."""
    global _minimized, _icon_label, _last_w, _last_h

    if not _minimized or _saved_geometry is None:
        return "break"

    if _icon_label is not None:
        _icon_label.destroy()
        _icon_label = None

    _minimized = False
    _label.pack(fill="both", expand=True)

    w, h, x, y = _saved_geometry
    _root.geometry(f"{w}x{h}+{x}+{y}")
    _root.config(cursor="fleur")

    # Force the latest queued image to be drawn at the restored size.
    _last_w = _last_h = 0

    print(
        f"[HDMITK] Restored window={w}x{h}+{x}+{y}",
        flush=True,
    )

    return "break"


# ------------------- UI Thread -------------------

def _get_resize_mode(x, y):
    """Return resize direction according to pointer position."""
    w = _root.winfo_width()
    h = _root.winfo_height()
    b = _RESIZE_BORDER

    left = x < b
    right = x >= w - b
    top = y < b
    bottom = y >= h - b

    if top and left:
        return "nw"
    if top and right:
        return "ne"
    if bottom and left:
        return "sw"
    if bottom and right:
        return "se"
    if left:
        return "w"
    if right:
        return "e"
    if top:
        return "n"
    if bottom:
        return "s"

    return None


def _update_cursor(event):
    if _dragging or _resize_mode:
        return

    mode = _get_resize_mode(event.x, event.y)

    cursors = {
        "nw": "top_left_corner",
        "ne": "top_right_corner",
        "sw": "bottom_left_corner",
        "se": "bottom_right_corner",
        "n": "top_side",
        "s": "bottom_side",
        "w": "left_side",
        "e": "right_side",
    }

    _root.config(cursor=cursors.get(mode, "fleur"))

def _on_button_press(event):
    global _dragging, _resize_mode
    global _drag_start_x, _drag_start_y
    global _drag_orig_x, _drag_orig_y
    global _resize_orig_w, _resize_orig_h
    global _resize_start_x, _resize_start_y

    mode = _get_resize_mode(event.x, event.y)

    _drag_orig_x = _root.winfo_x()
    _drag_orig_y = _root.winfo_y()

    if mode:
        _resize_mode = mode
        _resize_start_x = event.x_root
        _resize_start_y = event.y_root
        _resize_orig_w = _root.winfo_width()
        _resize_orig_h = _root.winfo_height()
    else:
        _dragging = True
        _drag_start_x = event.x_root
        _drag_start_y = event.y_root
        _drag_orig_x = _root.winfo_x()
        _drag_orig_y = _root.winfo_y()


def _on_button_release(event):
    global _dragging, _resize_mode

    _dragging = False
    _resize_mode = None
    _update_cursor(event)


def _on_motion(event):
    global _dragging, _resize_mode

    x = event.x_root
    y = event.y_root

    if _dragging:
        dx = x - _drag_start_x
        dy = y - _drag_start_y

        _root.geometry(
            f"{_root.winfo_width()}x{_root.winfo_height()}"
            f"+{_drag_orig_x + dx}+{_drag_orig_y + dy}"
        )

    elif _resize_mode:
        dx = x - _resize_start_x
        dy = y - _resize_start_y

        w = _resize_orig_w
        h = _resize_orig_h
        gx = _root.winfo_x()
        gy = _root.winfo_y()

        if "e" in _resize_mode:
            w = max(_MIN_W, _resize_orig_w + dx)
        elif "w" in _resize_mode:
            w = max(_MIN_W, _resize_orig_w - dx)
            gx = _drag_orig_x + dx

        if "s" in _resize_mode:
            h = max(_MIN_H, _resize_orig_h + dy)
        elif "n" in _resize_mode:
            h = max(_MIN_H, _resize_orig_h - dy)
            gy = _drag_orig_y + dy

        _root.geometry(f"{w}x{h}+{gx}+{gy}")

    else:
        _update_cursor(event)

def _update_loop():
    global _photo, _last_w, _last_h, _display_img

    # Last image received
    img = None
    try:
        while True:
            img = _img_queue.get_nowait()
    except queue.Empty:
        pass

    # Detecting Manual Resizing
    w = max(1, _root.winfo_width())
    h = max(1, _root.winfo_height())

    size_changed = (w != _last_w or h != _last_h)

    # Save the last image received
    if img is not None:
        _display_img = img

    # Keep consuming new frames while minimized, but don't resize/render them.
    if not _minimized and _display_img is not None and (
        img is not None or size_changed
    ):
        buf = _scale_and_letterbox(_display_img, w, h)
        _photo = ImageTk.PhotoImage(buf)
        _label.config(image=_photo)

        _last_w, _last_h = w, h

    _root.after(_UPDATE_MS, _update_loop)

def _ui_thread():
    global _root, _label, _photo, _minimize_button
    _root = tk.Tk()
    _root.title("OliPi HDMI Overlay")
    _root.overrideredirect(True)
    _root.attributes("-topmost", True)
    _root.attributes("-alpha", 1.0)
    _root.configure(bg="black")

    # Initial window geometry
    screen_w = _root.winfo_screenwidth()
    screen_h = _root.winfo_screenheight()

    # Default position: centered on the screen
    overlay_x = (
        WINDOW_X if WINDOW_X is not None
        else (screen_w - width) // 2
    )
    overlay_y = (
        WINDOW_Y if WINDOW_Y is not None
        else (screen_h - height) // 2
    )

    # Keep the initial window inside the screen
    overlay_x = min(max(0, overlay_x), max(0, screen_w - width))
    overlay_y = min(max(0, overlay_y), max(0, screen_h - height))

    _root.geometry(
        f"{width}x{height}+{overlay_x}+{overlay_y}"
    )

    print(
        f"[HDMITK] Screen={screen_w}x{screen_h} "
        f"UI={width}x{height} "
        f"Window=+{overlay_x}+{overlay_y}",
        flush=True
    )

    _label = tk.Label(_root, borderwidth=0, highlightthickness=0)
    _label.pack(fill="both", expand=True)

    # Small minimize control, shown only while hovering over the overlay.
    _minimize_button = tk.Label(
        _root,
        text="−",
        font=("DejaVu Sans", 16, "bold"),
        bg="#202830",
        fg="white",
        bd=0,
        cursor="hand2",
    )
    _minimize_button.place_forget()
    _minimize_button.bind("<Enter>", _show_minimize_button)
    _minimize_button.bind("<Leave>", _schedule_hide_minimize_button)
    _minimize_button.bind("<ButtonPress-1>", _minimize_window)

    _root.bind("<Enter>", _show_minimize_button)
    _root.bind("<Leave>", _schedule_hide_minimize_button)
    _label.bind("<Enter>", _show_minimize_button)
    _label.bind("<Leave>", _schedule_hide_minimize_button)

    _root.bind("<ButtonPress-1>", _on_button_press)
    _root.bind("<ButtonRelease-1>", _on_button_release)
    _root.bind("<B1-Motion>", _on_motion)
    _root.bind("<Motion>", _on_motion)

    _root.after(_UPDATE_MS, _update_loop)
    clear_display()

    try:
        _root.mainloop()
    except Exception as e:
        print(
            f"[HDMITK] Tkinter mainloop failed: {e}",
            flush=True,
        )
        os._exit(1)

# Start UI thread
_ui_thread_obj = threading.Thread(target=_ui_thread, daemon=True)
_ui_thread_obj.start()

# ------------------- Standalone test -------------------
if __name__ == "__main__":
    import random
    for i in range(300):
        draw.rectangle((0, 0, width, height), fill=(0, 0, 0))
        draw.text((20, 20), f"OliPi Overlay\nFrame {i}", fill=(255, 200, 0))
        refresh()
        time.sleep(0.05)
