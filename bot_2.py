"""
Bot.py - Robust automated chat responder using pyautogui + OpenAI

Features:
- Secure API key handling (environment variable recommended)
- Optional hard-coded API-key place (commented and explained)
- Multiple text-selection strategies (mouse drag, dragRel, shift+click, triple-click, Ctrl+A)
- Clipboard verification for selection success
- Helpful debug logging and a show_mouse_position helper
- Stable main loop with exception handling to avoid crashes
- Works on Windows; macOS users may set is_mac=True when calling main_loop

Usage:
  - Configure API key:
      * Recommended: set OPENAI_API_KEY environment variable
      * Or (not recommended): uncomment and paste key in HARD_CODED_API_KEY below
  - Adjust coordinates for your screen near the top of the file (or use --show-mouse)
  - Run: python Bot.py
"""

import os
import time
import argparse
import traceback
import pyautogui
import pyperclip
from openai import OpenAI

# ----------------- Configuration -----------------
# Preferred: use environment variable OPENAI_API_KEY
# Uncomment the next line ONLY if you must hard-code the key (NOT recommended).
# HARD_CODED_API_KEY = "PASTE-YOUR-KEY-HERE"   # <-- DON'T commit or share this file with key inside

# If you uncomment HARD_CODED_API_KEY, comment out the environment read below.
api_key = os.environ.get("OPENAI_API_KEY")
# api_key = HARD_CODED_API_KEY   # <-- optional hard-code (unsafe); uncomment if you know what you're doing

if not api_key or not api_key.strip():
    raise RuntimeError("No API key found. Set OPENAI_API_KEY environment variable or uncomment HARD_CODED_API_KEY.")

client = OpenAI(api_key=api_key)

# PyAutoGUI safety/tuning
pyautogui.PAUSE = 0.12
pyautogui.FAILSAFE = True  # move mouse to top-left to abort if script goes wrong

# Default coordinates - UPDATE USING show_mouse_position() if necessary
# These were used earlier; change to match your screen & target application.
CLICK_CHROME_ICON = (2414, 2087)
SELECT_START = (3318, 309)
SELECT_END = (2876, 1929)
CLICK_AFTER_COPY = (2537, 611)
CLICK_INPUT_BOX = (2274, 1933)

# If target environment is macOS, set to True when calling main_loop
DEFAULT_IS_MAC = False

# ----------------- Utilities -----------------
def show_mouse_position():
    """Print mouse coords until Ctrl-C (useful to capture SELECT_START / SELECT_END)"""
    print("SHOW MOUSE POSITION MODE — press Ctrl-C to stop")
    try:
        while True:
            x, y = pyautogui.position()
            print(f"\rX={x:4d} Y={y:4d}", end="", flush=True)
            time.sleep(0.12)
    except KeyboardInterrupt:
        print("\nStopped show_mouse_position.")

def copy_clipboard(is_mac=False):
    """Perform copy (ctrl/command+c) then return clipboard text (with short delay)"""
    if is_mac:
        pyautogui.hotkey('command', 'c')
    else:
        pyautogui.hotkey('ctrl', 'c')
    time.sleep(0.18)
    try:
        return pyperclip.paste()
    except Exception:
        return ""

def safe_print(s):
    try:
        print(s)
    except Exception:
        pass

# ----------------- Selection: multi-strategy -----------------
def robust_select_and_copy(start, end, is_mac=False, debug=True, drag_duration=0.9):
    """
    Try multiple selection strategies and return clipboard text.
    Strategies tried (in order):
      1) mouseDown -> slow moveTo -> mouseUp
      2) dragRel fallback
      3) Shift+click (place caret at start, hold shift, click end)
      4) Triple-click at start (paragraph)
      5) Click to focus + Ctrl+A (Select All) + Copy
    Returns: copied text ("" if all strategies fail)
    """
    sx, sy = start
    ex, ey = end

    def dbg(msg):
        if debug:
            safe_print("[select_debug] " + msg)

    def try_copy_and_check(label):
        txt = copy_clipboard(is_mac=is_mac)
        txt_preview = (txt[:200] + '...') if txt and len(txt) > 200 else txt
        dbg(f"{label} -> clipboard_len={len(txt) if txt else 0}; preview={repr(txt_preview)}")
        if txt and txt.strip():
            return txt
        return None

    # Click start to focus
    try:
        pyautogui.moveTo(sx, sy, duration=0.16)
        pyautogui.click()
        time.sleep(0.12)
    except Exception as e:
        dbg(f"Failed to focus start point: {e}")

    # Strategy 1: mouseDown/moveTo/mouseUp
    try:
        pyautogui.mouseDown(button='left')
        pyautogui.moveTo(ex, ey, duration=drag_duration)
        pyautogui.mouseUp(button='left')
        time.sleep(0.18)
        result = try_copy_and_check("mouseDown->moveTo")
        if result:
            return result
    except Exception as e:
        dbg(f"strategy1 failed: {e}")

    # Strategy 2: dragRel
    try:
        pyautogui.moveTo(sx, sy, duration=0.12)
        dx = ex - sx
        dy = ey - sy
        pyautogui.dragRel(dx, dy, duration=drag_duration, button='left')
        time.sleep(0.18)
        result = try_copy_and_check("dragRel")
        if result:
            return result
    except Exception as e:
        dbg(f"strategy2 failed: {e}")

    # Strategy 3: shift+click (caret at start, hold shift, click end)
    try:
        pyautogui.moveTo(sx, sy, duration=0.12)
        pyautogui.click()  # place cursor at start
        time.sleep(0.08)
        pyautogui.keyDown('shift')
        pyautogui.click(ex, ey)
        pyautogui.keyUp('shift')
        time.sleep(0.18)
        result = try_copy_and_check("shift+click")
        if result:
            return result
    except Exception as e:
        dbg(f"strategy3 failed: {e}")

    # Strategy 4: triple-click (paragraph select)
    try:
        pyautogui.moveTo(sx, sy, duration=0.12)
        pyautogui.click(clicks=3, interval=0.12)
        time.sleep(0.18)
        result = try_copy_and_check("triple_click")
        if result:
            return result
    except Exception as e:
        dbg(f"strategy4 failed: {e}")

    # Strategy 5: focus + Ctrl+A (select all) + copy
    try:
        pyautogui.moveTo(sx, sy, duration=0.12)
        pyautogui.click()
        time.sleep(0.12)
        if is_mac:
            pyautogui.hotkey('command', 'a')
        else:
            pyautogui.hotkey('ctrl', 'a')
        time.sleep(0.08)
        result = try_copy_and_check("select_all")
        if result:
            return result
    except Exception as e:
        dbg(f"strategy5 failed: {e}")

    dbg("All selection strategies attempted — nothing copied.")
    return ""

# ----------------- Chat logic / OpenAI call -----------------
def is_last_message_from_sender(chat_log, sender_name="Anandi"):
    """Return True if the last meaningful chat line appears to be from sender_name."""
    if not chat_log:
        return False
    for line in reversed(chat_log.strip().splitlines()):
        line = line.strip()
        if not line:
            continue
        if ']' in line and ':' in line:
            try:
                after = line.split(']')[-1].strip()
                name_part = after.split(':', 1)[0].strip()
                if name_part:
                    return name_part == sender_name
            except Exception:
                continue
        elif ':' in line:
            try:
                name_part = line.split(':', 1)[0].strip()
                return name_part == sender_name
            except Exception:
                continue
    return False

def build_messages_from_history(chat_history):
    return [
        {
            "role": "system",
            "content":
            (
                "Your name is Prasanna Nathile. "
                "You speak Hindi, Marathi, and English. "
                "You are from India and you are a coder. "
                "You analyze chat history and roast people in a funny way. "
                "You must only output the next chat response (text message only)."
            )
        },
        {
            "role": "system",
            "content":
            (
                "Do NOT start the message with anything like "
                "'[21:02, 12/6/2025] Sarv:' or any timestamp."
            )
        },
        {
            "role": "user",
            "content": chat_history
        }
    ]

def call_openai_and_get_response(messages, model="gpt-4.0-mini", timeout=30):
    """Call OpenAI chat completions and return text response or raise an exception."""
    # The OpenAI Python client used here expects client.chat.completions.create
    resp = client.chat.completions.create(model=model, messages=messages)
    # Defensive extraction of content
    try:
        return resp.choices[0].message.content
    except Exception as e:
        raise RuntimeError("Unexpected OpenAI response format: " + str(e))

# ----------------- Main Loop -----------------
def main_loop(select_start, select_end, click_input_box, is_mac=False, debug=True):
    safe_print("Starting main loop. Press Ctrl+C to stop.")
    # initial click to follow user's earlier behavior
    try:
        pyautogui.click(*CLICK_CHROME_ICON)
    except Exception:
        pass
    time.sleep(1.0)

    while True:
        try:
            time.sleep(3)  # main loop delay

            # Try robust selection & copy
            chat_history = robust_select_and_copy(select_start, select_end, is_mac=is_mac, debug=debug)
            if not chat_history:
                safe_print("Selection produced empty clipboard. Suggestions:")
                safe_print(" - Verify SELECT_START/SELECT_END coordinates using --show-mouse")
                safe_print(" - Make sure the target window is focused and not running elevated (Admin)")
                safe_print(" - Try running Python with Administrator privileges if target is elevated")
                # continue loop to try again
                continue

            # Debug print (truncated)
            safe_print("---- Copied Chat (preview) ----")
            safe_print(chat_history[:1000])
            safe_print("-------------------------------")

            # Check last message sender
            if is_last_message_from_sender(chat_history, sender_name="Anandi"):
                try:
                    messages = build_messages_from_history(chat_history)
                    response = call_openai_and_get_response(messages)
                    if not response:
                        safe_print("OpenAI returned empty response.")
                        continue

                    # Copy to clipboard and paste into input box
                    pyperclip.copy(response)
                    time.sleep(0.08)

                    # Click input area and paste
                    pyautogui.click(*click_input_box)
                    time.sleep(0.12)
                    if is_mac:
                        pyautogui.hotkey('command', 'v')
                    else:
                        pyautogui.hotkey('ctrl', 'v')
                    time.sleep(0.08)
                    pyautogui.press('enter')
                    safe_print("Response pasted and sent.")

                except KeyboardInterrupt:
                    safe_print("Interrupted by user during API step.")
                    break
                except Exception as e:
                    safe_print("Error calling OpenAI or sending response: " + str(e))
                    traceback.print_exc()
                    time.sleep(3)
                    continue
            else:
                safe_print("Last message not from 'Anandi' — waiting.")
                continue

        except KeyboardInterrupt:
            safe_print("Main loop interrupted by user. Exiting.")
            break
        except Exception as e:
            safe_print("Unexpected error in main loop: " + str(e))
            traceback.print_exc()
            time.sleep(2)
            continue

# ----------------- CLI / Entrypoint -----------------
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Automated chat responder bot (pyautogui + OpenAI)")
    parser.add_argument("--show-mouse", action="store_true", help="Show mouse position to capture coords")
    parser.add_argument("--is-mac", action="store_true", help="Set if running on macOS (use command instead of ctrl)")
    parser.add_argument("--debug", action="store_true", help="Enable debug prints")
    parser.add_argument("--select-start", nargs=2, type=int, metavar=("X","Y"), help="Selection start coords (overrides SELECT_START)")
    parser.add_argument("--select-end", nargs=2, type=int, metavar=("X","Y"), help="Selection end coords (overrides SELECT_END)")
    parser.add_argument("--input-box", nargs=2, type=int, metavar=("X","Y"), help="Input box coords (overrides CLICK_INPUT_BOX)")
    args = parser.parse_args()

    if args.show_mouse:
        show_mouse_position()
        raise SystemExit(0)

    select_start = tuple(args.select_start) if args.select_start else SELECT_START
    select_end = tuple(args.select_end) if args.select_end else SELECT_END
    input_box = tuple(args.input_box) if args.input_box else CLICK_INPUT_BOX

    # Run main loop; pass is_mac flag for mac keyboard mapping
    main_loop(select_start, select_end, input_box, is_mac=args.is_mac or DEFAULT_IS_MAC, debug=args.debug)
