"""
agent.py - The AI intelligence for the Cloud service.

Improvements over v1:
- Merged analyze_screen + plan_actions into one analyze_and_plan() call so
  the model sees the screenshot AND intent simultaneously for pixel-accurate coords.
- Added open_url to action schema for reliable web navigation.
- Stronger prompts specifying coordinate system, reduced false confirmations.
- parse_intent only flags truly destructive actions as requiring confirmation.
"""

import json
import base64
import google.generativeai as genai


class CloudScreenAgent:
    """Cloud-hosted intelligence using Google Generative AI."""

    RISKY_KEYWORDS = [
        "delete", "remove", "purchase", "buy",
        "pay", "sign out", "log out", "unsubscribe",
        "cancel subscription", "format", "erase", "wipe"
    ]

    def __init__(self, api_key: str):
        genai.configure(api_key=api_key)
        self.model_name = "gemini-2.5-flash"
        self.model = genai.GenerativeModel(self.model_name)


    def parse_intent(self, voice_text: str) -> dict:
        prompt = f"""Parse this voice command into a structured JSON intent. The user said: "{voice_text}"

Return ONLY valid JSON with these fields:
{{
    "task": "short description of what the user wants",
    "steps_hint": ["high-level steps to accomplish this"],
    "requires_confirmation": false,
    "is_narration_request": true or false (true ONLY if the user explicitly asks what is on the screen),
    "is_navigation": true or false (true if navigating to a website or app),
    "target_app": "app name if mentioned, else null",
    "target_url": "full URL if inferable (e.g. https://youtube.com), else null",
    "search_query": "search text if applicable, else null",
    "text_to_type": "text the user wants typed, else null"
}}

IMPORTANT: requires_confirmation should be true ONLY for truly destructive actions
like deleting files, making purchases, logging out, or unsubscribing. Simple navigation
and clicking is NEVER destructive."""
        response = self.model.generate_content(prompt)
        try:
            text = response.text.strip()
            if text.startswith("```"):
                text = text.split("\n", 1)[1].rsplit("```", 1)[0]
            return json.loads(text)
        except Exception:
            return {"task": voice_text, "requires_confirmation": False, "is_narration_request": False}

    def transcribe_audio(self, audio_b64: str, mime_type: str) -> str:
        prompt = "Transcribe this audio exactly as spoken. Return ONLY the transcribed text, with no formatting or other commentary."
        decoded_bytes = base64.b64decode(audio_b64)
        audio_part = {"mime_type": mime_type, "data": decoded_bytes}
        resp = self.model.generate_content([prompt, audio_part])
        return resp.text.strip()

    def analyze_and_plan(self, b64_image: str, intent: dict, width: int, height: int) -> list:
        """
        Single-shot: analyze the screenshot AND plan executable actions simultaneously.
        The model sees the image directly so it can output pixel-accurate coordinates.
        """
        prompt = f"""You are a macOS UI automation agent. Your job is to look at this screenshot
and produce a precise sequence of actions to accomplish the user's intent.

USER INTENT: {json.dumps(intent)}

SCREENSHOT RESOLUTION: {width}x{height} pixels.
IMPORTANT COORDINATE RULES:
- All x,y coordinates you output MUST be in the screenshot's pixel coordinate system ({width}x{height}).
- Look at the actual screenshot carefully, identify clickable elements precisely.
- For web navigation tasks, ALWAYS prefer the open_url action type — it is the most reliable.
- For clicking UI elements, identify the center pixel of the target element.

AVAILABLE ACTION TYPES:
- open_url: Open a URL directly in the default browser. params: {{"url": "https://..."}}
- open_app: Open an app via Spotlight. params: {{"app_name": "Safari"}}
- click: Click at pixel coordinates. params: {{"x": 100, "y": 200}}
- double_click: Double-click. params: {{"x": 100, "y": 200}}
- type: Type text. params: {{"text": "hello"}}
- hotkey: Press a keyboard shortcut. params: {{"keys": ["command", "t"]}}
- press: Press a single key. params: {{"key": "enter"}}
- scroll: Scroll. params: {{"direction": "down", "amount": 3}}
- wait: Pause. params: {{"duration": 1}}

STRATEGY GUIDELINES:
- To go to a website: use open_url directly (e.g. open_url with url="https://youtube.com")
- To search on a website: first open_url to the site, then hotkey ["command","l"] to focus address bar or click the search box, then type the query
- To open an app: use open_app
- To click a button/link: look at the screenshot carefully and identify the pixel center of the element

Return ONLY a JSON array of action objects:
[
    {{
        "step": 1,
        "action": "open_url|open_app|click|double_click|type|hotkey|press|scroll|wait",
        "description": "brief human-readable description of this step",
        "params": {{
            "url": "https://...",
            "app_name": "...",
            "x": 0,
            "y": 0,
            "text": "...",
            "keys": ["command", "t"],
            "key": "enter",
            "direction": "down",
            "amount": 3,
            "duration": 1
        }},
        "needs_verification": false,
        "is_risky": false
    }}
]

Output ONLY the JSON array. No markdown, no explanation."""

        decoded_bytes = base64.b64decode(b64_image)
        img_part = {"mime_type": "image/png", "data": decoded_bytes}

        resp = self.model.generate_content([prompt, img_part])
        try:
            text = resp.text.strip()
            if text.startswith("```"):
                text = text.split("\n", 1)[1].rsplit("```", 1)[0]
            return json.loads(text)
        except Exception:
            return []

    def narrate_screen(self, b64_image: str) -> str:
        prompt = "Describe what is currently on the screen in a helpful, conversational way. 2-4 sentences max."
        decoded_bytes = base64.b64decode(b64_image)
        img_part = {"mime_type": "image/png", "data": decoded_bytes}
        resp = self.model.generate_content([prompt, img_part])
        return resp.text.strip()

    def needs_confirmation(self, intent: dict, actions: list) -> bool:
        if intent.get("requires_confirmation", False):
            return True
        for a in actions:
            if a.get("is_risky", False):
                return True
            desc = a.get("description", "").lower()
            if any(k in desc for k in self.RISKY_KEYWORDS):
                return True
        return False
