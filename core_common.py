#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2025 OliPi Project

import os
import time
import yaml
import threading
import string
from pathlib import Path
from copy import deepcopy
from .core_config import config, get_config, save_config, reload_config
from importlib import import_module
from olipi_core import screens

env_dir = os.getenv("OLIPI_DIR")
if env_dir:
    OLIPI_DIR = Path(env_dir).expanduser().resolve()
else:
    OLIPI_DIR = Path.cwd()

THEME_PATH_MAIN = OLIPI_DIR / "theme_colors.yaml"
THEME_PATH_USER = OLIPI_DIR / "theme_user.yaml"

OLIPICORE_DIR = Path(__file__).resolve().parent
MASK_PATH = OLIPICORE_DIR / "mask.png"

SCREEN_TYPE = os.getenv("OLIPI_SCREEN_DRIVER") or get_config("screen", "current_screen", fallback="SSD1306", type=str).upper()
screen = import_module(f"olipi_core.screens.{SCREEN_TYPE}")

# --- Wrappers / Shortcuts ---
image = screen.image
draw = screen.draw
Image = screen.Image
width  = screen.width
height = screen.height

refresh = screen.refresh
clear_display = screen.clear_display
poweroff_safe = screen.poweroff_safe
poweron_safe = screen.poweron_safe

display_format = getattr(screen, "DISPLAY_FORMAT", "MONO")

default_font_scale = screen.DEFAULT_FONT_SCALE
user_font_scale = get_config("screen", "font_scale", fallback=1.0, type=float)

clear_display()

TARGET_FPS = 20

class FramePacer:
    def __init__(self, fps=None):
        self.period = 1.0 / (fps or TARGET_FPS)
        self.next_frame = time.monotonic()

    def wait(self):
        self.next_frame += self.period
        now = time.monotonic()
        # Skip missed frames instead of accumulating delay
        if self.next_frame <= now:
            missed = int((now - self.next_frame) / self.period) + 1
            self.next_frame += missed * self.period
        delay = self.next_frame - now
        if delay > 0:
            time.sleep(delay)

    def reset(self):
        self.next_frame = time.monotonic()

DEBUG = get_config("settings", "debug", fallback=False, type=bool)
LANGUAGE = get_config("settings", "language", fallback="en", type=str)
SCREEN_TIMEOUT = get_config("settings", "screen_timeout", fallback=0, type=int)



def get_font(path, base_size):
    scale = default_font_scale * user_font_scale
    size = max(1, round(base_size * scale))
    return screen.ImageFont.truetype(str(path), size)

if height < 64:
    font_title_menu = get_font("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", get_config("other_fonts", "font_title_menu", fallback=10, type=int))
    font_item_menu = get_font("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", get_config("other_fonts", "font_item_menu", fallback=11, type=int))
    font_message = get_font("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", get_config("other_fonts", "font_message", fallback=10, type=int))
    font_text_input = get_font("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", get_config("other_fonts", "font_text_input", fallback=12, type=int))
    font_input_info = get_font("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", get_config("other_fonts", "font_input_info", fallback=10, type=int))
else:
    font_title_menu = get_font("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", get_config("other_fonts", "font_title_menu", fallback=10, type=int))
    font_item_menu = get_font("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", get_config("other_fonts", "font_item_menu", fallback=11, type=int))
    font_message = get_font("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", get_config("other_fonts", "font_message", fallback=11, type=int))
    font_text_input = get_font("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", get_config("other_fonts", "font_text_input", fallback=12, type=int))
    font_input_info = get_font("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", get_config("other_fonts", "font_input_info", fallback=10, type=int))

def get_rpi_model():
    model_path = Path("/proc/device-tree/model")
    try:
        with model_path.open("r") as f:
            return f.read().strip("\x00\n ")
    except Exception:
        return "Unknown"

"""def detect_refresh_interval():
    if config.has_option("screen", "refresh_interval"):
        return get_config("screen", "refresh_interval", type=float)
    model = get_rpi_model()
    if "Zero 2" in model:
        return 0.05
    elif "Raspberry Pi 3" in model:
        return 0.05
    elif "Raspberry Pi 4" in model:
        return 0.07
    elif "Raspberry Pi 5" in model:
        return 0.09
    else:
        return 0.05
REFRESH_INTERVAL = detect_refresh_interval()"""

THEME_NAME = get_config("settings", "color_theme", fallback="default", type=str)
if display_format.upper() == "MONO":
    THEME_NAME = "default"

def deep_merge(base, override):
    for key, val in override.items():
        if (
            key in base
            and isinstance(base[key], dict)
            and isinstance(val, dict)
        ):
            base[key] = deep_merge(base[key], val)
        else:
            base[key] = val
    return base

def load_theme_file():
    themes = {}
    if THEME_PATH_MAIN.exists():
        with THEME_PATH_MAIN.open("r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
            themes.update(data)
    default_theme = themes.get("default", {})
    if THEME_PATH_USER.exists():
        with THEME_PATH_USER.open("r", encoding="utf-8") as f:
            user_data = yaml.safe_load(f) or {}
            for theme_name, theme_data in user_data.items():
                base_theme = deepcopy(default_theme)
                themes[theme_name] = deep_merge(base_theme, theme_data)
    return themes

# --- Color handling ---
def load_theme(theme_name="default"):
    themes = load_theme_file()
    theme = themes.get(theme_name, themes.get("default", {}))

    colors = theme.get("colors", {})
    for key, val in colors.items():
        globals()["COLOR_" + key.upper()] = get_color(tuple(val))

def get_color(color):
    """Return color adapted to the screen's pixel format (RGB, BGR, MONO)."""
    # Monochrome screen
    if display_format.upper() == "MONO":
        if isinstance(color, int):
            return color  # Already 0..255
        elif isinstance(color, tuple) and len(color) == 3:
            r, g, b = color
            # Convert to grayscale luminance
            return int(0.299*r + 0.587*g + 0.114*b)
        else:
            return 255  # fallback = white
    # Other case, return as is
    return color

load_theme(THEME_NAME)

message_text = None
message_start_time = 0
message_permanent = False

spinner_thread = None
spinner_running = False
spinner_text = ""
spinner_extra = ""
spinner_lock = threading.Lock()

scroll_offset_message = 0
scroll_speed_message = 1
last_scroll_time = 0
scroll_delay = 0.05

SCROLL_SPEED_MENU = 0.1
SCROLL_SPEED_LINEAR = 0.05
SCROLL_TITLE_PADDING_END = 20

scroll_state = {
    "menu_title": {"offset": 0, "last_update": time.time()},
    "menu_item": {"offset": 0, "last_update": time.time(), "phase": "pause_start", "pause_start_time": time.time()},
    "message": {"offset": 0, "direction": 1, "last_update": time.time(), "total_lines": 0, "max_visible_lines": 0}
}

def reset_scroll(*keys):
    now = time.time()
    for key in keys:
        state = scroll_state.get(key)
        if state:
            state["offset"] = 0
            state["direction"] = 1
            state["pause"] = False
            state["pause_start_time"] = now
            state["phase"] = "pause_start"

translations = {}
def load_translations(script_name="script"):
    global translations
    translations.clear()

    lang_dir = OLIPI_DIR / "language"
    selected_file = lang_dir / f"{script_name}_{LANGUAGE}.yaml"
    fallback_file = lang_dir / f"{script_name}_en.yaml"

    if selected_file.exists():
        with open(selected_file, "r", encoding="utf-8") as f:
            translations.update(yaml.safe_load(f) or {})
    elif fallback_file.exists():
        print(f"Translation file not found: {selected_file.name}, using fallback: {fallback_file.name}")
        with open(fallback_file, "r", encoding="utf-8") as f:
            translations.update(yaml.safe_load(f) or {})
    else:
        print(f"No translation file found for script: {script_name}")

def t(msg_id, **kwargs):
    template = translations.get(msg_id, msg_id)
    try:
        return template.format(**kwargs)
    except Exception as e:
        if DEBUG:
            print(f"[i18n error] {msg_id}: {e}")
        return template

def get_theme_menu():
    themes = load_theme_file()
    menu = []
    for theme_id in themes.keys():
        key = f"theme_{theme_id}"
        label = t(key)
        if label == key:
            label = theme_id
        menu.append({"id": theme_id, "label": label})
    return menu

# --------------------------------------------------------
# Text input
# --------------------------------------------------------
valid_chars = string.ascii_lowercase + '-' + string.digits + " '"
accent_variants = {
    "a": ["a", "à", "â", "ä"],
    "e": ["e", "é", "è", "ê", "ë"],
    "i": ["i", "î", "ï"],
    "o": ["o", "ô", "ö"],
    "u": ["u", "ù", "û", "ü"],
    "c": ["c", "ç"],
}

def handle_text_input(key, text, cursor, final_code=0):
    """
    Handle common text input controls.
    Returns:
        text, cursor, action
    action:
        None          : Continue editing.
        "confirm"     : Confirm input.
        "cancel"      : Cancel input.
        "ok_long"     : Long OK press.
        "left_long"   : Long LEFT press.
    """
    # Long press
    if final_code >= 4:
        # Accent switching
        if key in ("KEY_UP", "KEY_DOWN"):
            if 0 <= cursor < len(text):
                char = text[cursor].lower()
                for variants in accent_variants.values():
                    if char in variants:
                        current_index = variants.index(char)
                        if key == "KEY_UP":
                            next_index = (current_index + 1) % len(variants)
                        else:
                            next_index = (current_index - 1) % len(variants)
                        new_char = variants[next_index]
                        text = (
                            text[:cursor]
                            + new_char
                            + text[cursor + 1:]
                        )
                        print(f"→ Accent switch: {char} -> {new_char}")
                        break
            return text, cursor, None
        if key == "KEY_OK":
            return text, cursor, "ok_long"
        if key == "KEY_LEFT":
            return text, cursor, "left_long"
        return text, cursor, None

    # Short press
    if key == "KEY_BACKSPACE":
        if cursor > 0:
            text = text[:cursor - 1] + text[cursor:]
            cursor -= 1
    elif key == "KEY_ESC":
        return text, cursor, "cancel"
    elif key == "KEY_LEFT":
        if cursor > 0:
            cursor -= 1
    elif key == "KEY_RIGHT":
        if cursor < len(text) - 1:
            cursor += 1
        elif cursor == len(text) - 1:
            last_char = text[-1] if text else ""
            if last_char == " ":
                text += "a"
            else:
                text += " "
            cursor += 1
    elif key == "KEY_UP":
        if not text:
            text = "1"
        elif 0 <= cursor < len(text):
            char = text[cursor]
            if char in valid_chars:
                index = (valid_chars.index(char) + 1) % len(valid_chars)
                text = text[:cursor] + valid_chars[index] + text[cursor + 1:]
    elif key == "KEY_DOWN":
        if not text:
            text = "a"
        elif 0 <= cursor < len(text):
            char = text[cursor]
            if char in valid_chars:
                index = (valid_chars.index(char) - 1) % len(valid_chars)
                text = text[:cursor] + valid_chars[index] + text[cursor + 1:]
    elif key == "KEY_CHANNELUP":
        text = text[:cursor] + " " + text[cursor:]
    elif key in ("KEY_DELETE", "KEY_CHANNELDOWN"):
        if cursor < len(text):
            text = text[:cursor] + text[cursor + 1:]
        cursor = min(cursor, len(text))
    elif key == "KEY_OK":
        return text, cursor, "confirm"
    elif isinstance(key, str) and key.isprintable():
        text = text[:cursor] + key + text[cursor:]
        cursor += len(key)
    return text, cursor, None

def draw_text_input(title, text, cursor, info_lines=None):
    draw.rectangle((0, 0, width, height), fill=COLOR_BG)
    padding_x = max(1, int(width * 0.02)) if height > 64 else 0
    if height <= 64:
        spacing_title_items = 2
        padding_y = 1
    else:
        spacing_title_items = 10
        padding_y = 6
    # --- Title ---
    if height > 32:
        title_width = draw.textlength(title, font=font_title_menu)
        x_title = (width - title_width) // 2
        draw.text((x_title, padding_y), title, font=font_title_menu, fill=COLOR_TITLE)
    # --- Input box ---
    input_y = padding_y + font_title_menu.getbbox("Ay")[3] + spacing_title_items if height > 32 else 0
    input_padding_x = 4
    input_padding_y = 3
    bbox = font_text_input.getbbox("Ay")
    input_h = bbox[3] - bbox[1] + 2 * input_padding_y
    input_bottom = input_y + input_h
    draw.rectangle((0, input_y, width, input_bottom), fill=COLOR_INPUT_BG)
    # --- Horizontal scroll ---
    text_before_cursor = text[:cursor]
    text_width_before_cursor = draw.textlength(text_before_cursor, font=font_text_input)
    visible_width = width - 2 * input_padding_x
    scroll_offset = 0
    if text_width_before_cursor > visible_width:
        scroll_offset = text_width_before_cursor - visible_width + 10
    draw.text((input_padding_x - scroll_offset, input_y + input_padding_y), text, font=font_text_input, fill=COLOR_INPUT_TEXT)
    # --- Cursor ---
    cursor_x = (text_width_before_cursor - scroll_offset + input_padding_x)
    cursor_y = input_y + input_padding_y
    draw.line((cursor_x, cursor_y, cursor_x, cursor_y + font_text_input.getbbox("A")[3]), fill=COLOR_INPUT_CURSOR)
    # --- Information lines ---
    if info_lines:
        info_bbox = font_input_info.getbbox("Ay")
        line_height = info_bbox[3] - info_bbox[1]
        max_width = width - 2 * padding_x
        wrapped_lines = []
        for info in info_lines:
            words = info.split()
            current_line = ""
            for word in words:
                test_line = current_line + (" " if current_line else "") + word
                if draw.textlength(test_line, font=font_input_info) > max_width:
                    if current_line:
                        wrapped_lines.append(current_line)
                    current_line = word
                else:
                    current_line = test_line
            if current_line:
                wrapped_lines.append(current_line)
        max_lines = 3 if height > 32 else 1
        wrapped_lines = wrapped_lines[:max_lines]
        for i, line in enumerate(wrapped_lines):
            y = height - max_lines * line_height + i * line_height
            draw.text((padding_x, y), line, font=font_input_info, fill=COLOR_INPUT_INFO)

def draw_custom_menu(options, selection, title="Menu", multi=None, checkmark="✓ "):
    """Full-width menu, spacing/scroll dynamic, fixed line height, selection rectangle aligned to text."""
    global scroll_state
    now = time.time()

    # --- Panel geometry (full screen) ---
    menu_width = width
    border = 1
    padding_x = max(1, int(menu_width * 0.02))
    padding_y = max(1, int(height * 0.01))

    # --- Title & linear scroll ---
    state_t = scroll_state["menu_title"]
    title_w = draw.textlength(title, font=font_title_menu)
    bbox_title = font_title_menu.getbbox("Ay")
    title_h = bbox_title[3] - bbox_title[1]

    inner_width_guess = menu_width - 2 * (border + padding_x)
    if title_w > inner_width_guess and now - state_t.get("last_update", 0) > SCROLL_SPEED_LINEAR:
        scroll_w = title_w + SCROLL_TITLE_PADDING_END
        state_t["offset"] = (state_t.get("offset", 0) + 1) % scroll_w
        state_t["last_update"] = now
    else:
        state_t.setdefault("offset", 0)

    # --- Title → items spacing based on screen height ---
    if height <= 64:
        spacing_title_items = 5
        padding_item = 1
    elif height < 128:
        spacing_title_items = 5
        padding_item = 2
    else:
        spacing_title_items = 6
        padding_item = 2

    # --- Fixed line metrics ("Ay") ---
    item_bbox = font_item_menu.getbbox("Ay")
    item_h = item_bbox[3] - item_bbox[1]
    line_height = item_h + padding_item

    # --- Number of visible lines (include borders + paddings) ---
    avail_height_for_items = height - (border + padding_y + title_h + spacing_title_items + padding_y + border)
    max_lines_fit = max(1, avail_height_for_items // line_height)
    visible_lines = min(len(options), max_lines_fit)

    # --- Panel dimensions & vertical centering ---
    menu_inner_height = title_h + spacing_title_items + visible_lines * line_height + 2 * padding_y
    MENU_HEIGHT = menu_inner_height + 2 * border
    y0 = max(0, (height - MENU_HEIGHT) // 2)
    x0 = 0

    # --- Draw panel ---
    draw.rectangle((0, 0, width, height), fill=COLOR_BG)
    draw.rectangle((x0, y0, x0 + menu_width - 1, y0 + MENU_HEIGHT - 1),
                   outline=COLOR_MENU_OUTLINE, fill=COLOR_MENU_BG)

    inner_x = x0 + border + padding_x
    inner_y = y0 + border + padding_y
    inner_width = menu_width - (border + padding_x + border)

    # --- Draw title (centered / scroll) ---
    title_y = inner_y
    if title_w <= inner_width:
        x_title = inner_x + (inner_width - title_w) // 2
        draw.text((x_title, title_y), title, font=font_title_menu, fill=COLOR_MENU_TITLE)
    else:
        off = state_t["offset"]
        draw.text((inner_x - off, title_y), title, font=font_title_menu, fill=COLOR_MENU_TITLE)
        draw.text((inner_x - off + title_w + SCROLL_TITLE_PADDING_END, title_y),
                  title, font=font_title_menu, fill=COLOR_MENU_TITLE)

    # --- Compute visible window of items (center selection) ---
    start_idx = max(0, selection - visible_lines // 2)
    if start_idx + visible_lines > len(options):
        start_idx = max(0, len(options) - visible_lines)

    list_y0 = inner_y + title_h + spacing_title_items

    for i in range(visible_lines):
        idx = start_idx + i
        if idx >= len(options):
            break

        entry = options[idx]
        label = entry[0] if isinstance(entry, tuple) else entry
        prefix = checkmark if (multi and label in multi) else ""
        full_txt = prefix + label

        y_item = list_y0 + i * line_height
        text_y = y_item + (line_height - item_h) // 2 - item_bbox[1]
        x_text_base = inner_x

        if idx == selection:
            # --- Smooth adaptive scroll (pause → scroll → pause) ---
            state_i = scroll_state["menu_item"]
            text_w = draw.textlength(full_txt, font=font_item_menu)
            avail = inner_width - padding_x

            if text_w > avail:
                # Adaptive scroll speed
                BASE_INTERVAL = SCROLL_SPEED_MENU
                MIN_INTERVAL = 0.05
                MAX_INTERVAL = 0.12
                PAUSE_DURATION = 0.6
                BLANK_DURATION = 0.2
                ratio = text_w / float(avail)
                interval = BASE_INTERVAL / max(0.001, ratio)
                scroll_speed = max(MIN_INTERVAL, min(MAX_INTERVAL, interval))

                phase = state_i.get("phase", "pause_start")
                if phase == "pause_start":
                    state_i["offset"] = 0
                    if now - state_i.get("pause_start_time", 0) > PAUSE_DURATION:
                        state_i["phase"] = "scrolling"
                        state_i["last_update"] = now

                elif phase == "scrolling":
                    if now - state_i.get("last_update", 0) > scroll_speed:
                        state_i["offset"] += 1
                        state_i["last_update"] = now
                        if state_i["offset"] >= (text_w - avail):
                            # enter pause_end and mark its start
                            state_i["phase"] = "pause_end"
                            state_i["pause_start_time"] = now

                elif phase == "pause_end":
                    # compute elapsed in pause_end
                    elapsed = now - state_i.get("pause_start_time", 0)
                    # if pause_end completed, reset to pause_start
                    if elapsed >= PAUSE_DURATION:
                        state_i["offset"] = 0
                        state_i["phase"] = "pause_start"
                        state_i["pause_start_time"] = now
                    # else: keep offset at end (no change) and show text normally
            else:
                # text fits; reset
                state_i["offset"] = 0
                state_i["phase"] = "pause_start"
                state_i["pause_start_time"] = now

            # compute x_text once
            off = state_i.get("offset", 0)
            x_text = x_text_base - off if text_w > avail else x_text_base

            # selection rectangle (always shown)
            sel_top = text_y + item_bbox[1] - 3
            sel_bot = text_y + item_bbox[3]
            sel_x0 = x0 + border - 1
            sel_x1 = x0 + menu_width - border
            draw.rectangle((sel_x0, sel_top, sel_x1, sel_bot),
                        outline=COLOR_MENU_OUTLINE, fill=COLOR_MENU_SELECTED_BG)

            # determine whether to draw text:
            draw_text = True
            if state_i.get("phase") == "pause_end":
                elapsed = now - state_i.get("pause_start_time", 0)
                # hide text only during the short BLANK_DURATION at the end of the pause
                if elapsed >= (PAUSE_DURATION - BLANK_DURATION) and elapsed < PAUSE_DURATION:
                    draw_text = False

            if draw_text:
                draw.text((x_text, text_y), full_txt, font=font_item_menu, fill=COLOR_MENU_SELECTED_TEXT)
            # else: skip drawing text -> creates the brief disappearance just before reset
        else:
            draw.text((x_text_base, text_y), full_txt, font=font_item_menu, fill=COLOR_MENU_TEXT)

def compute_message_layout(text):
    # dynamic paddings / margins based on screen
    margin = max(1, int(width * 0.02))
    padding_x = max(2, int(width * 0.04))
    padding_y = max(2, int(height * 0.02))

    max_box_w = max(80, width - 2 * margin)

    # --- split explicit lines first ---
    paragraphs = text.split("\n")

    lines = []

    for para in paragraphs:

        words = para.strip().split()

        if not words:
            lines.append("")   # empty line support
            continue

        cur = ""

        for w in words:

            candidate = (cur + " " + w) if cur else w

            w_box = font_message.getbbox(candidate)
            w_len = w_box[2] - w_box[0]

            inner_w = max_box_w - 2 * padding_x

            if w_len <= inner_w:
                cur = candidate
            else:
                if cur:
                    lines.append(cur)
                cur = w

        if cur:
            lines.append(cur)

    # --- compute width from longest line ---
    max_line_w = 0

    for ln in lines:
        if ln:
            w_box = font_message.getbbox(ln)
            w_len = w_box[2] - w_box[0]
            max_line_w = max(max_line_w, w_len)

    box_w = min(max_line_w + 2 * padding_x, max_box_w)

    # --- line height ---
    line_h = font_message.getbbox("Ay")[3] - font_message.getbbox("Ay")[1] + 2

    total_text_height = len(lines) * line_h

    if len(lines) == 1:
        padding_y = max(padding_y, line_h)

    desired_h = total_text_height + 2 * padding_y

    min_box_h = line_h + 2 * padding_y
    max_box_h = height - 2 * margin

    MESS_HEIGHT = max(min_box_h, min(desired_h, max_box_h))

    return {
        "width": box_w,
        "padding_x": padding_x,
        "padding_y": padding_y,
        "lines": lines,
        "line_height": line_h,
        "total_text_height": total_text_height,
        "MESS_HEIGHT": MESS_HEIGHT,
    }

def show_message(text, permanent=False):
    """Prepare message to display (timed or permanent)."""
    global message_text, message_start_time, message_permanent
    message_permanent = permanent
    message_text = text

    if permanent:
        message_start_time = float('inf')
        return

    # compute layout so we know number of lines and duration
    layout = compute_message_layout(text)
    lines = layout["lines"]

    per_line = 2.0
    duration = min(max(len(lines) * per_line, 2.0), 30.0)
    message_start_time = time.time() + duration

def draw_message():
    """Draw currently active message centered on screen with adaptive box sizing."""
    global scroll_offset_message, last_scroll_time

    if not message_text:
        return

    # compute layout (must match show_message)
    layout = compute_message_layout(message_text)
    MESS_WIDTH = layout["width"]
    MESS_HEIGHT = layout["MESS_HEIGHT"]
    MESS_PADDING_X = layout["padding_x"]
    MESS_PADDING_Y = layout["padding_y"]
    lines = layout["lines"]
    line_h = layout["line_height"]
    total_text_height = layout["total_text_height"]

    # compute box origin (centered horizontally). Center vertically for nicer look.
    x0 = (width - MESS_WIDTH) // 2
    y0 = max(2, (height - MESS_HEIGHT) // 2)  # change to y0 = 2 if you prefer top-aligned box

    # handle vertical auto-scroll if text too tall for the box inner height
    inner_box_h = MESS_HEIGHT - 2 * MESS_PADDING_Y
    now = time.time()
    if total_text_height > inner_box_h:
        # initialize last_scroll_time if unset
        if last_scroll_time == 0:
            last_scroll_time = now
        if now - last_scroll_time >= scroll_delay:
            scroll_offset_message = (scroll_offset_message + scroll_speed_message) % (total_text_height + MESS_PADDING_Y)
            last_scroll_time = now
        y_start = y0 + MESS_PADDING_Y - scroll_offset_message
    else:
        # center text vertically inside the box
        scroll_offset_message = 0
        y_start = y0 + (MESS_HEIGHT - total_text_height) // 2

    # draw background under message box
    if display_format.upper() == "MONO":
        draw.rectangle((0, 0, width, height), fill=COLOR_BG)
    else:
        mask_overlay()
    # draw box and then lines that fall inside visible area
    draw.rectangle((x0, y0, x0 + MESS_WIDTH, y0 + MESS_HEIGHT), outline=COLOR_MESSAGE_OUTLINE, fill=COLOR_MESSAGE_BG)

    for i, ln in enumerate(lines):
        y = y_start + i * line_h
        # only draw lines that fit inside the inner area
        if y >= y0 + MESS_PADDING_Y and y + line_h <= y0 + MESS_HEIGHT - MESS_PADDING_Y:
            w_box = font_message.getbbox(ln)
            text_w = w_box[2] - w_box[0]
            x_text = x0 + (MESS_WIDTH - text_w) // 2
            draw.text((x_text, y), ln, font=font_message, fill=COLOR_MESSAGE_TEXT)

def message_updater():
    global message_text, message_start_time, scroll_offset_message, message_permanent
    while True:
        if message_text and not message_permanent and time.time() >= message_start_time:
            message_text = None
            scroll_offset_message = 0
        time.sleep(1)

def start_message_updater():
    threading.Thread(target=message_updater, daemon=True).start()

def _spinner_worker():
    global message_text, spinner_running
    frames = ["⣾","⣽","⣻","⢿","⡿","⣟","⣯","⣷"]
    i = 0
    while spinner_running:
        with spinner_lock:
            text = spinner_text
            extra = spinner_extra
        if extra:
            message_text = f"{text} {extra} {frames[i % len(frames)]}"
        else:
            message_text = f"{text} {frames[i % len(frames)]}"
        time.sleep(0.3)
        i += 1

def start_spinner(text):
    global spinner_thread, spinner_running, spinner_text, spinner_extra, message_permanent
    with spinner_lock:
        spinner_text = text
        spinner_extra = ""
    message_permanent = True
    spinner_running = True
    spinner_thread = threading.Thread(target=_spinner_worker, daemon=True)
    spinner_thread.start()

def update_spinner(text=None, extra=None):
    global spinner_text, spinner_extra
    with spinner_lock:
        if text is not None:
            spinner_text = text
        if extra is not None:
            spinner_extra = extra

def stop_spinner():
    global spinner_running, message_permanent, message_text
    spinner_running = False
    message_permanent = False
    message_text = None

def mask_overlay():
    overlay = Image.open(MASK_PATH).convert("RGBA")
    overlay = overlay.resize((width, height), Image.Resampling.LANCZOS)
    base = image.copy()
    composite = Image.alpha_composite(base.convert("RGBA"), overlay)
    image.paste(composite)
