"""
app.py - REST API for the Google Cloud Hosted Screen Agent.

This service is meant to be run on Cloud Run. It receives screenshots
and intents from a lightweight local client, uses the ADK-powered ScreenAgent
to plan a sequence of physical actions, and returns them as JSON.
It also provides an endpoint for Google Cloud Text-to-Speech synthesis.
"""

import os
from flask import Flask, request, jsonify, Response
from flask_cors import CORS
from dotenv import load_dotenv

# Import the refactored ADK agent
from agent import CloudScreenAgent

from google.cloud import texttospeech

# ── Configuration ───────────────────────────────────────────────────
load_dotenv()

API_KEY = os.getenv("GEMINI_API_KEY", "")

app = Flask(__name__)
CORS(app)

agent = None
tts_client = None

def get_agent():
    global agent
    if agent is None:
        if not API_KEY:
            return None
        agent = CloudScreenAgent(api_key=API_KEY)
    return agent

def get_tts_client():
    global tts_client
    if tts_client is None:
        tts_client = texttospeech.TextToSpeechClient()
    return tts_client


# ── Health Check ────────────────────────────────────────────────────

@app.route("/", methods=["GET"])
def health_check():
    """Simple health check endpoint for Cloud Run."""
    return jsonify({
        "status": "online",
        "service": "Voice Screen Cloud Agent",
        "gemini_api_configured": bool(API_KEY)
    })


# ── Cloud TTS API ───────────────────────────────────────────────────

@app.route("/api/tts", methods=["POST"])
def api_tts():
    """Synthesize speech from text using Google Cloud Text-to-Speech."""
    data = request.get_json()
    if not data or not data.get("text"):
        return jsonify({"error": "Missing 'text' field"}), 400

    text = data["text"]

    try:
        client = get_tts_client()
        synthesis_input = texttospeech.SynthesisInput(text=text)
        voice = texttospeech.VoiceSelectionParams(
            language_code="en-US",
            name="en-US-Neural2-C",
            ssml_gender=texttospeech.SsmlVoiceGender.FEMALE,
        )
        audio_config = texttospeech.AudioConfig(
            audio_encoding=texttospeech.AudioEncoding.MP3,
            speaking_rate=0.95,
            pitch=0.0,
        )

        response = client.synthesize_speech(
            input=synthesis_input,
            voice=voice,
            audio_config=audio_config,
        )

        return Response(
            response.audio_content,
            mimetype="audio/mp3",
            headers={"Content-Disposition": "inline; filename=narration.mp3"}
        )

    except Exception as e:
        print(f"❗ TTS error: {e}")
        return jsonify({"error": str(e)}), 500


# ── Agent Orchestration Pipeline ────────────────────────────────────

@app.route("/api/agent/transcribe", methods=["POST"])
def agent_transcribe():
    """
    Given a base64 encoded audio file, transcribe it using Gemini.
    """
    ag = get_agent()
    if not ag:
        return jsonify({"error": "GEMINI_API_KEY not configured on server"}), 500

    data = request.get_json()
    audio_b64 = data.get("audio_b64")
    mime_type = data.get("mime_type", "audio/webm")

    if not audio_b64:
        return jsonify({"error": "Missing audio_b64"}), 400

    try:
        text = ag.transcribe_audio(audio_b64, mime_type)
        return jsonify({"transcription": text})
    except Exception as e:
        print(f"❗ Transcription Error: {e}")
        return jsonify({"error": str(e)}), 500


@app.route("/api/agent/orchestrate", methods=["POST"])
def agent_orchestrate():
    """
    Given a user voice command and a screenshot from the client,
    run the AI pipeline and return planned actions or narration.
    
    Request JSON:
    {
        "voice_text": "Open Safari",
        "screenshot_b64": "iVBO...",
        "screen_width": 1920,
        "screen_height": 1080
    }
    """
    ag = get_agent()
    if not ag:
        return jsonify({"error": "GEMINI_API_KEY not configured on server"}), 500

    data = request.get_json()
    voice_text = data.get("voice_text", "").strip()
    b64 = data.get("screenshot_b64")
    w = data.get("screen_width")
    h = data.get("screen_height")

    if not voice_text or not b64 or not w or not h:
        return jsonify({"error": "Missing voice_text, screenshot_b64, or dimensions"}), 400

    try:
        # Step 1: Parse Intent
        intent = ag.parse_intent(voice_text)
        
        # Step 2: Narration Request Short-Circuit
        if intent.get("is_narration_request", False):
            narration = ag.narrate_screen(b64)
            return jsonify({
                "type": "narration",
                "intent": intent,
                "narration": narration
            })
            
        # Step 3: Analyze screen + plan actions in one shot (more accurate)
        actions = ag.analyze_and_plan(b64, intent, w, h)
        
        if not actions:
            return jsonify({"type": "error", "error": "Could not plan any actions"})
            
        # Check confirmation risk
        needs_confirmation = ag.needs_confirmation(intent, actions)

        # Return plan to client so the client can execute PyAutoGUI
        return jsonify({
            "type": "execution_plan",
            "intent": intent,
            "actions": actions,
            "requires_confirmation": needs_confirmation,
            "ui_analysis_summary": intent.get("task", "")
        })

    except Exception as e:
        print(f"❗ Pipeline Error: {e}")
        return jsonify({"type": "error", "error": str(e)}), 500


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port, debug=False)
