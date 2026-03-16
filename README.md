# 🎯 Voice Screen Agent

**Hands-free computer control powered by AI**

A voice-driven screen agent built for motor accessibility. Speak a command, the AI sees your screen, understands the UI, and performs actions — so you never have to touch the keyboard or mouse.

> _"Siri + Cursor + Vision" — the user speaks, the agent sees, understands, and acts._

![Python](https://img.shields.io/badge/Python-3.9+-3776AB?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-3.x-000000?logo=flask)
![Gemini](https://img.shields.io/badge/Gemini_AI-2.5_Flash-4285F4?logo=google&logoColor=white)
![Google Cloud](https://img.shields.io/badge/Google_Cloud-TTS-4285F4?logo=googlecloud&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green)

---

## 🔄 How It Works

```
🎤 You speak          "Open YouTube and search for black holes"
    ↓
🧠 Intent parsed      { task: "search YouTube", query: "black holes" }
    ↓
📸 Screen captured     Screenshot taken via PyAutoGUI (Retina-aware)
    ↓
👁️ UI analyzed         Gemini 2.5 Flash analyzes screen + plans actions
    ↓
📋 Actions planned     Direct navigation (open_url) → click → type query
    ↓
🖱️ Executed            Local Executor clicks and types on your actual Mac
    ↓
🔄 Verified            Automatic window focus + AppleScript support
```

---

## ✨ Features

| Feature                  | Description                                                      |
| ------------------------ | ---------------------------------------------------------------- |
| **🎤 Voice Control**     | Speak commands using Chrome's Web Speech API                     |
| **🎯 Accuracy+**         | **Retina Display Fix**: Clicks land perfectly on high-res Macs   |
| **🌐 Smart Navigation**  | `open_url` action launches sites directly in your default browser |
| **🧠 Single-Shot AI**    | Merged Analyze+Plan for higher pixel-level precision             |
| **👁️ Screen Perception** | Gemini 2.5 Flash identifies buttons, inputs, and icons           |
| **🖱️ OS-Level Actions**  | Clicks, types, hotkeys, and scrolls on any application           |
| **🗣️ Screen Narration**  | Ask "What's on my screen?" to hear a description                 |
| **⚡ Live Pipeline**     | Watch the agent stage progress in real-time via WebSocket        |

---

## 📋 Prerequisites

- **Python 3.9+**
- **Google Chrome** — Required for voice input
- **Gemini API Key** — Get one at [aistudio.google.com](https://aistudio.google.com)
- **macOS** — Required for physical screen control and AppleScript focus

### 🔐 macOS Permissions (Required)

1. **Accessibility**: System Settings → Privacy → Accessibility → Allow **Terminal**
2. **Screen Recording**: System Settings → Privacy → Screen Recording → Allow **Terminal**

---

## 🚀 Setup & Running

The project is split into two parts: a **Cloud Agent** (Brain) and a **Local Client** (Hands).

### 1. Setup Environment
Create a `.env` file in the `cloud_agent/` directory:
```env
GEMINI_API_KEY=your_key_here
```

### 2. Start the Cloud Agent (Brain)
```bash
cd cloud_agent
pip3 install -r requirements.txt
python3 app.py
```
_Runs on http://localhost:8080 by default._

### 3. Start the Local Client (Hands)
In a new terminal:
```bash
cd local_client
pip3 install -r requirements.txt
python3 server.py
```
_Runs on http://localhost:5050._

### 4. Open the Interface
Navigate to **[http://localhost:5050](http://localhost:5050)** in **Google Chrome**.

---

## 💬 Example Commands

- **Navigation**: "Go to YouTube", "Open Safari", "Open the Settings app"
- **Web Interaction**: "Search for cats on YouTube", "Click the first video"
- **Screen Reading**: "What's on my screen?", "Narrate the page"
- **System**: "Scroll down", "Open a new browser tab", "Take a screenshot"

---

## 🧪 Reproducible Testing

Follow these steps to verify the full system is working correctly end-to-end.

### Step 1: Verify Cloud Backend Health

After deploying to Google Cloud Run (see [Deployment Guide](GOOGLE_CLOUD_DEPLOYMENT.md)), confirm the service is online:

```bash
curl https://<YOUR_CLOUD_RUN_URL>/
```

**Expected Output:**
```json
{"gemini_api_configured": true, "service": "Voice Screen Cloud Agent", "status": "online"}
```

If you see `"status": "online"` and `"gemini_api_configured": true`, the cloud backend is healthy.

### Step 2: Verify Local Client Connectivity

Start the local client and confirm it connects to the cloud:

```bash
cd local_client
pip3 install -r requirements.txt
python3 server.py
```

**Expected Terminal Output:**
```
🚀 Local Executor Client starting on http://localhost:5050
🔗 Connected to Cloud Agent at: https://<YOUR_CLOUD_RUN_URL>
🎤 Open the URL above in Chrome for voice input
```

Then open **http://localhost:5050** in **Google Chrome**. You should see:
- ✅ The dark glassmorphism control panel UI
- ✅ A green "Connected" indicator in the status bar
- ✅ The microphone button is visible and clickable

### Step 3: Test the Voice Pipeline (End-to-End)

Run these test scenarios in order. For each, click the 🎤 microphone button and speak the command clearly.

| # | Voice Command | Expected Behavior |
|---|--------------|-------------------|
| 1 | **"Go to YouTube"** | Browser opens YouTube via `open_url` action. No mouse movement needed. |
| 2 | **"Search for James Webb Space Telescope"** | Agent clicks the search bar, types the query, and presses Enter. |
| 3 | **"What's on my screen?"** | Agent captures the screen and speaks a 2-4 sentence narration of what it sees. |
| 4 | **"Scroll down"** | The page scrolls down smoothly. |
| 5 | **"Open a new tab"** | Agent triggers ⌘+T hotkey to open a new browser tab. |

### Step 4: Verify macOS Permissions

If actions fail silently, ensure these macOS permissions are granted:

```
System Settings → Privacy & Security → Accessibility → ✅ Terminal
System Settings → Privacy & Security → Screen Recording → ✅ Terminal
```

> **Tip:** After granting permissions, restart your terminal for changes to take effect.

### Step 5: Check Cloud Logs (Optional)

To view real-time processing logs from the cloud backend:

```bash
gcloud logging read "resource.type=cloud_run_revision AND resource.labels.service_name=voice-screen-agent" \
  --limit 20 --format="value(textPayload)"
```

You should see log entries for each request showing intent parsing, Gemini vision calls, and action planning.

---

## 🏗️ Project Structure

```
UI navigatorv3/
├── cloud_agent/           # AI Intelligence Layer
│   ├── app.py             # Flask Orchestrator
│   └── agent.py           # Gemini Vision Logic
├── local_client/          # Execution Layer
│   ├── server.py          # Local WebSocket Gateway
│   ├── executor.py        # PyAutoGUI + Retina Logic
│   └── static/            # Web Interface
└── requirements.txt       # Combined dependencies
```

---

## 🔧 Troubleshooting

- **Clicks landing in wrong spot?** Ensure you haven't changed your display scaling mid-session; the executor pre-calculates the Retina scale at startup.
- **Browser actions not landing?** We use AppleScript to focus the browser. Ensure your browser (Chrome/Safari) has permission to stay in the foreground.
- **Quota Exceeded?** Gemini 2.5 Flash has higher free-tier limits. If you hit limits, create a new API key in a new project at AI Studio.

---

<p align="center">
  Built for accessibility with ❤️.<br/>
  <strong>Voice Screen Agent</strong> — because everyone deserves hands-free control.
</p>
