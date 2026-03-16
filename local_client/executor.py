"""
executor.py - Local physical execution engine.

Only contains the PyAutoGUI implementations for interacting with the Mac.
Receives orders from the Cloud API and executes them locally.

Retina display fix: pyautogui.screenshot() captures at 2x resolution on Retina
Macs but pyautogui.click(x, y) uses logical (1x) screen coordinates.
All coordinates from the cloud agent are in screenshot pixels and must be
divided by the scale factor before being passed to pyautogui.
"""

import io
import time
import base64
import subprocess
import pyautogui

# Safety: small pause between actions
pyautogui.PAUSE = 0.4
pyautogui.FAILSAFE = True  # Move mouse to corner to abort


def _get_scale_factor() -> float:
    """Calculate the Retina display scale factor."""
    logical = pyautogui.size()
    screenshot = pyautogui.screenshot()
    if logical.width == 0:
        return 1.0
    return screenshot.width / logical.width


# Pre-compute scale factor at startup
SCALE_FACTOR = _get_scale_factor()


def _focus_browser():
    """Bring the frontmost browser window to focus using AppleScript."""
    # Try Chrome first, then Safari, then any browser
    for browser in ["Google Chrome", "Safari", "Firefox", "Arc", "Brave Browser"]:
        try:
            script = f'tell application "{browser}" to activate'
            result = subprocess.run(
                ["osascript", "-e", script],
                capture_output=True, timeout=3
            )
            if result.returncode == 0:
                time.sleep(0.5)
                return
        except Exception:
            continue


def _scale(val) -> int:
    """Convert a screenshot-resolution coordinate to logical screen coordinate."""
    if val is None:
        return 0
    return int(round(int(val) / SCALE_FACTOR))


def capture_screen() -> dict:
    """Capture the current screen and return image + logical dimensions."""
    screenshot = pyautogui.screenshot()
    logical = pyautogui.size()

    buffer = io.BytesIO()
    screenshot.save(buffer, format="PNG")
    b64 = base64.b64encode(buffer.getvalue()).decode("utf-8")

    return {
        "base64": b64,
        # Report SCREENSHOT resolution to cloud so AI can use actual pixel coords
        "width": screenshot.width,
        "height": screenshot.height,
        # Also send logical for reference
        "logical_width": logical.width,
        "logical_height": logical.height,
        "scale_factor": SCALE_FACTOR,
    }


def execute_action(action: dict) -> dict:
    """Execute a single action JSON object using PyAutoGUI."""
    action_type = action.get("action", "")
    params = action.get("params", {})
    result = {"success": False, "action": action_type, "detail": ""}

    try:
        if action_type == "click":
            # Scale from screenshot coords → logical coords
            x = _scale(params.get("x", 0))
            y = _scale(params.get("y", 0))
            pyautogui.moveTo(x, y, duration=0.2)
            pyautogui.click(x, y)
            result["success"] = True
            result["detail"] = f"Clicked at logical ({x}, {y}) [screenshot scale {SCALE_FACTOR}x]"

        elif action_type == "double_click":
            x = _scale(params.get("x", 0))
            y = _scale(params.get("y", 0))
            pyautogui.moveTo(x, y, duration=0.2)
            pyautogui.doubleClick(x, y)
            result["success"] = True
            result["detail"] = f"Double-clicked at ({x}, {y})"

        elif action_type == "type":
            text = params.get("text", "")
            if text.isascii():
                pyautogui.typewrite(text, interval=0.05)
            else:
                # Use clipboard for non-ASCII text
                subprocess.run(["pbcopy"], input=text.encode("utf-8"))
                pyautogui.hotkey("command", "v")
            result["success"] = True
            result["detail"] = f"Typed: {text}"

        elif action_type == "hotkey":
            keys = params.get("keys", [])
            pyautogui.hotkey(*keys)
            result["success"] = True
            result["detail"] = f"Pressed hotkey: {'+'.join(keys)}"

        elif action_type == "press":
            key = params.get("key", "")
            pyautogui.press(key)
            result["success"] = True
            result["detail"] = f"Pressed key: {key}"

        elif action_type == "scroll":
            direction = params.get("direction", "down")
            amount = params.get("amount", 3)
            scroll_val = amount if direction == "up" else -amount
            pyautogui.scroll(scroll_val)
            result["success"] = True
            result["detail"] = f"Scrolled {direction} by {amount}"

        elif action_type == "open_app":
            app_name = params.get("app_name", "")
            # Use Spotlight on macOS
            pyautogui.hotkey("command", "space")
            time.sleep(0.6)
            pyautogui.typewrite(app_name, interval=0.05)
            time.sleep(0.5)
            pyautogui.press("enter")
            time.sleep(1.0)  # wait for app to open
            result["success"] = True
            result["detail"] = f"Opened app: {app_name}"

        elif action_type == "open_url":
            # Most reliable way to navigate to a URL on macOS
            url = params.get("url", "")
            if not url:
                result["detail"] = "No URL provided"
            else:
                if not url.startswith("http"):
                    url = "https://" + url
                subprocess.run(["open", url])
                time.sleep(2.5)  # wait for browser to open and load
                # Bring browser to front using AppleScript
                _focus_browser()
                result["success"] = True
                result["detail"] = f"Opened URL: {url}"

        elif action_type == "wait":
            duration = params.get("duration", 1)
            time.sleep(float(duration))
            result["success"] = True
            result["detail"] = f"Waited {duration}s"

        else:
            result["detail"] = f"Unknown action type: {action_type}"

    except Exception as e:
        result["detail"] = f"Error: {str(e)}"

    return result
