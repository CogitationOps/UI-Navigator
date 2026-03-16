"""
server.py - Local Client Server for Voice-Driven Screen Agent.

This lightweight server runs locally on your Mac. It serves the UI,
captures screenshots, sends them to the Cloud Agent, and executes
the returned JSON plan using `pyautogui`. It no longer runs ML logic.
"""

import os
import time
import requests
from flask import Flask, render_template, send_from_directory, jsonify, request, Response
from flask_socketio import SocketIO, emit
from flask_cors import CORS
from dotenv import load_dotenv

import executor

# ── Configuration ───────────────────────────────────────────────────
load_dotenv()

PORT = int(os.getenv("PORT", 5050))
CLOUD_AGENT_URL = os.getenv("CLOUD_AGENT_URL", "http://localhost:8080")

app = Flask(__name__, static_folder="static", template_folder="static")
CORS(app)
socketio = SocketIO(app, cors_allowed_origins="*", async_mode="threading", max_http_buffer_size=10*1024*1024)

# ── HTTP Routes ─────────────────────────────────────────────────────

@app.route("/")
def index():
    return send_from_directory("static", "index.html")

@app.route("/api/status")
def api_status():
    """Health check for local client."""
    return jsonify({
        "status": "ok",
        "cloud_url_configured": bool(CLOUD_AGENT_URL),
        "message": "Local Executor Client is running"
    })

@app.route("/api/capture")
def api_capture():
    capture = executor.capture_screen()
    return jsonify(capture)

@app.route("/api/tts", methods=["POST"])
def api_tts():
    """Proxy TTS requests to the Cloud Agent backend if configured."""
    data = request.get_json()
    if not CLOUD_AGENT_URL:
        return jsonify({"error": "No cloud backend configured"}), 500
        
    try:
        url = f"{CLOUD_AGENT_URL.rstrip('/')}/api/tts"
        resp = requests.post(url, json=data, stream=True)
        if not resp.ok:
            return jsonify({"error": f"Cloud TTS returned {resp.status_code}"}), resp.status_code
            
        def generate():
            for chunk in resp.iter_content(chunk_size=4096):
                yield chunk
                
        return Response(generate(), mimetype="audio/mp3", headers={"Content-Disposition": "inline"})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ── WebSocket Events ────────────────────────────────────────────────

@socketio.on("connect")
def handle_connect():
    print("✅ Web UI connected to Local Client")
    emit("server_status", {
        "status": "connected",
        "api_key_set": True, # Always true now since backend handles API key
    })

@socketio.on("disconnect")
def handle_disconnect():
    print("❌ Web UI disconnected")

@socketio.on("voice_audio")
def handle_voice_audio(data):
    """Receive audio from the frontend, forward to Cloud for transcription, then execute."""
    audio_b64 = data.get("audio_b64")
    mime_type = data.get("mime_type", "audio/webm")

    if not audio_b64:
        return

    print("🎤 Received audio recording, sending to Cloud for transcription...")
    emit("agent_status", {"stage": "parsing_intent", "data": {"text": "Transcribing audio..."}})

    try:
        url = f"{CLOUD_AGENT_URL.rstrip('/')}/api/agent/transcribe"
        payload = {
            "audio_b64": audio_b64,
            "mime_type": mime_type
        }
        res = requests.post(url, json=payload, timeout=120)
        if not res.ok:
            raise Exception(f"Cloud Audio returned {res.status_code}: {res.text}")
            
        result = res.json()
        transcript = result.get("transcription", "").strip()
        
        if not transcript:
            emit("agent_error", {"error": "Could not understand audio."})
            return
            
        print(f"✅ Transcribed: {transcript}")
        # Proceed as if the user typed it or used the old speech API
        handle_voice_command({"text": transcript})
            
    except Exception as e:
        print(f"❗ Audio Transcription error: {e}")
        emit("agent_error", {"error": f"Transcription failed: {str(e)}"})

@socketio.on("voice_command")
def handle_voice_command(data):
    """Orchestrate sending tasks to the cloud and executing results."""
    voice_text = data.get("text", "").strip()
    if not voice_text:
        return

    print(f"🎤 Command: {voice_text}")
    emit("agent_status", {"stage": "capturing_screen", "data": {}})
    
    # 1. Capture screen locally
    capture = executor.capture_screen()
    emit("agent_status", {"stage": "screen_captured", "data": {"width": capture["width"], "height": capture["height"], "base64": capture["base64"]}})

    # 2. Forward to Cloud Agent API
    emit("agent_status", {"stage": "planning_actions", "data": {}})
    try:
        url = f"{CLOUD_AGENT_URL.rstrip('/')}/api/agent/orchestrate"
        payload = {
            "voice_text": voice_text,
            "screenshot_b64": capture["base64"],
            "screen_width": capture["width"],
            "screen_height": capture["height"]
        }
        res = requests.post(url, json=payload, timeout=120)
        if not res.ok:
            raise Exception(f"Cloud Agent returned {res.status_code}: {res.text}")
            
        result = res.json()
        
        # 3. Handle Cloud Response
        if result.get("type") == "error":
            emit("agent_error", {"error": result.get("error")})
            
        elif result.get("type") == "narration":
            emit("narration_result", {"narration": result.get("narration")})
            
        elif result.get("type") == "execution_plan":
            actions = result.get("actions", [])
            intent = result.get("intent", {})
            emit("agent_status", {"stage": "actions_planned", "data": {"actions": actions, "count": len(actions)}})
            
            if result.get("requires_confirmation"):
                emit("confirmation_required", {
                    "actions": actions, "intent": intent,
                    "message": "This action may have permanent effects. Confirm to proceed."
                })
            else:
                _execute_actions_locally(actions)
                
    except Exception as e:
        print(f"❗ Cloud Pipeline error: {e}")
        emit("agent_error", {"error": str(e)})

def _execute_actions_locally(actions):
    """Execute a planned list of actions strictly locally."""
    results = []
    for i, action in enumerate(actions):
        emit("agent_status", {"stage": "executing", "data": {"step": i + 1, "total": len(actions), "action": action}})
        res = executor.execute_action(action)
        results.append(res)
        emit("agent_status", {"stage": "action_done", "data": {"step": i + 1, "result": res}})
        
        if action.get("needs_verification"):
            time.sleep(0.5)
            emit("agent_status", {"stage": "verifying", "data": {"step": i + 1}})
            cap = executor.capture_screen()
            emit("agent_status", {"stage": "verified", "data": {"step": i + 1, "base64": cap["base64"]}})
        time.sleep(0.3)
        
    emit("execution_complete", {"type": "execution", "results": results, "total_steps": len(actions)})


@socketio.on("confirm_action")
def handle_confirm_action(data):
    actions = data.get("actions", [])
    if actions:
        _execute_actions_locally(actions)

@socketio.on("narrate_screen")
def handle_narrate_screen():
    print("👁️ Screen narration requested")
    emit("agent_status", {"stage": "capturing_screen", "data": {}})
    capture = executor.capture_screen()
    
    emit("agent_status", {"stage": "narrating", "data": {}})
    try:
        url = f"{CLOUD_AGENT_URL.rstrip('/')}/api/agent/orchestrate"
        payload = {
            "voice_text": "What is on my screen?",
            "screenshot_b64": capture["base64"],
            "screen_width": capture["width"],
            "screen_height": capture["height"]
        }
        res = requests.post(url, json=payload, timeout=120)
        if res.ok:
            result = res.json()
            if result.get("type") == "narration":
                emit("narration_result", {"narration": result.get("narration")})
            else:
                emit("agent_error", {"error": "Unexpected cloud response for narration"})
        else:
            emit("agent_error", {"error": f"Cloud returned {res.status_code}"})
    except Exception as e:
        emit("agent_error", {"error": str(e)})


if __name__ == "__main__":
    print(f"🚀 Local Executor Client starting on http://localhost:{PORT}")
    print(f"🔗 Connected to Cloud Agent at: {CLOUD_AGENT_URL}")
    print(f"🎤 Open the URL above in Chrome for voice input\n")
    socketio.run(app, host="0.0.0.0", port=PORT, debug=False, allow_unsafe_werkzeug=True)
