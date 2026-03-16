/**
 * app.js — Frontend logic for the Voice Screen Agent
 *
 * Handles: Web Speech API, SocketIO communication, UI state management,
 *          action log, pipeline visualization, and confirmation modal.
 */

// ── SocketIO Connection ─────────────────────────────────────────
const socket = io();

// ── DOM Elements ────────────────────────────────────────────────
const connectionBadge = document.getElementById("connectionBadge");
const micButton = document.getElementById("micButton");
const micHint = document.getElementById("micHint");
const voiceModeBadge = document.getElementById("voiceModeBadge");
const textInput = document.getElementById("textInput");
const sendButton = document.getElementById("sendButton");
const pipelineBadge = document.getElementById("pipelineBadge");
const pipelineStages = document.getElementById("pipelineStages");
const pipelineDetail = document.getElementById("pipelineDetail");
const previewImage = document.getElementById("previewImage");
const previewPlaceholder = document.getElementById("previewPlaceholder");
const refreshPreview = document.getElementById("refreshPreview");
const logContainer = document.getElementById("logContainer");
const clearLog = document.getElementById("clearLog");
const narrationContent = document.getElementById("narrationContent");
const confirmModal = document.getElementById("confirmModal");
const modalMessage = document.getElementById("modalMessage");
const modalActionsList = document.getElementById("modalActionsList");
const modalConfirm = document.getElementById("modalConfirm");
const modalCancel = document.getElementById("modalCancel");

// ── State ───────────────────────────────────────────────────────
let isListening = false;
let isProcessing = false;
let recognition = null;
let pendingActions = null;

// ── Helpers ─────────────────────────────────────────────────────
function getTime() {
  const now = new Date();
  return now.toLocaleTimeString("en-US", {
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
}

function addLog(message, type = "system", icon = "🤖") {
  const entry = document.createElement("div");
  entry.className = `log-entry ${type}`;
  entry.innerHTML = `
        <span class="log-time">${getTime()}</span>
        <span class="log-icon">${icon}</span>
        <span class="log-message">${message}</span>
    `;
  logContainer.appendChild(entry);
  logContainer.scrollTop = logContainer.scrollHeight;
}

function updatePreview(base64) {
  if (base64) {
    previewImage.src = `data:image/png;base64,${base64}`;
    previewImage.style.display = "block";
    previewPlaceholder.style.display = "none";
  }
}

function resetPipeline() {
  const stages = pipelineStages.querySelectorAll(".stage");
  stages.forEach((s) => {
    s.classList.remove("active", "done");
  });
  pipelineBadge.textContent = "Idle";
  pipelineBadge.className = "card-badge idle";
  pipelineDetail.innerHTML = "<p>Waiting for a command...</p>";
}

function setPipelineStage(stageName) {
  const stageOrder = [
    "parsing_intent",
    "capturing_screen",
    "analyzing_screen",
    "planning_actions",
    "executing",
    "complete",
  ];

  const currentIndex = stageOrder.indexOf(stageName);
  const stages = pipelineStages.querySelectorAll(".stage");

  stages.forEach((stage, i) => {
    const si = stageOrder.indexOf(stage.dataset.stage);
    if (si < currentIndex) {
      stage.classList.remove("active");
      stage.classList.add("done");
    } else if (si === currentIndex) {
      stage.classList.remove("done");
      stage.classList.add("active");
    } else {
      stage.classList.remove("active", "done");
    }
  });

  pipelineBadge.textContent = "Active";
  pipelineBadge.className = "card-badge active";
}

function setBusy(busy) {
  isProcessing = busy;
  micButton.classList.toggle("processing", busy);
  sendButton.disabled = busy;
  textInput.disabled = busy;
}

// ── Media Recorder API (Gemini Audio) ───────────────────────────
function initAudioRecording() {
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    micHint.textContent = "Audio recording not supported in this browser.";
    micButton.style.opacity = 0.5;
    micButton.disabled = true;
    addLog("Microphone access is not available in this browser.", "warning", "⚠️");
    return;
  }
  
  // Audio configuration
  voiceModeBadge.textContent = "Ready";
  voiceModeBadge.className = "card-badge";
}

async function toggleMic() {
  if (isProcessing) return;

  if (isListening) {
    // Stop recording
    if (recognition && recognition.state !== "inactive") {
      recognition.stop();
    }
  } else {
    // Start recording
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      startRecording(stream);
    } catch (e) {
      addLog(`Microphone access denied: ${e.message}`, "error", "❌");
      micHint.textContent = "Microphone access denied.";
    }
  }
}

function startRecording(stream) {
  let chunks = [];
  
  // Use a widely supported format
  const mimeType = MediaRecorder.isTypeSupported('audio/webm') 
                   ? 'audio/webm' 
                   : 'audio/mp4';
                   
  recognition = new MediaRecorder(stream, { mimeType });

  recognition.onstart = () => {
    isListening = true;
    micButton.classList.add("listening");
    micButton.classList.remove("processing");
    micHint.textContent = "Recording... Click to stop";
    voiceModeBadge.textContent = "Recording";
    voiceModeBadge.className = "card-badge active";
    addLog("Recording audio for Gemini...", "system", "🎤");
  };

  recognition.ondataavailable = (e) => {
    if (e.data.size > 0) chunks.push(e.data);
  };

  recognition.onstop = () => {
    isListening = false;
    micButton.classList.remove("listening");
    
    // Stop all tracks to release the mic
    stream.getTracks().forEach(track => track.stop());
    
    if (chunks.length === 0) {
      addLog("No audio captured.", "warning", "⚠️");
      resetMicUI();
      return;
    }

    const audioBlob = new Blob(chunks, { type: mimeType });
    
    // We only process if not busy
    if (!isProcessing) {
      sendAudioCommand(audioBlob, mimeType);
    } else {
      resetMicUI();
    }
  };

  recognition.start();
}

function resetMicUI() {
  micHint.textContent = "Click or press Space to speak";
  voiceModeBadge.textContent = "Ready";
  voiceModeBadge.className = "card-badge";
}

// ── Send Command ────────────────────────────────────────────────
function sendAudioCommand(audioBlob, mimeType) {
  if (isProcessing) return;

  setBusy(true);
  resetPipeline();
  voiceModeBadge.textContent = "Transcribing";
  voiceModeBadge.className = "card-badge active";

  addLog("Sending audio to Cloud Agent...", "action", "⬆️");
  
  // Convert Blob to Base64
  const reader = new FileReader();
  reader.readAsDataURL(audioBlob);
  reader.onloadend = () => {
    const base64Data = reader.result.split(',')[1];
    socket.emit("voice_audio", { 
      audio_b64: base64Data, 
      mime_type: mimeType 
    });
  };
}

function sendCommand(text) {
  if (!text.trim() || isProcessing) return;

  setBusy(true);
  resetPipeline();
  voiceModeBadge.textContent = "Processing";
  voiceModeBadge.className = "card-badge active";

  addLog(`Sending command: "${text}"`, "action", "🚀");
  socket.emit("voice_command", { text: text.trim() });
}

// ── Event Listeners ─────────────────────────────────────────────
micButton.addEventListener("click", toggleMic);

sendButton.addEventListener("click", () => {
  const text = textInput.value.trim();
  if (text) {
    sendCommand(text);
    textInput.value = "";
  }
});

textInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter") {
    sendButton.click();
  }
});

// Keyboard shortcut: Space to toggle mic (when not in input)
document.addEventListener("keydown", (e) => {
  if (e.code === "Space" && document.activeElement !== textInput) {
    e.preventDefault();
    toggleMic();
  }
});

// Quick action buttons
document.querySelectorAll(".quick-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    const command = btn.dataset.command;
    if (command) sendCommand(command);
  });
});

// Refresh preview
refreshPreview.addEventListener("click", async () => {
  try {
    const res = await fetch("/api/capture");
    const data = await res.json();
    if (data.base64) {
      updatePreview(data.base64);
      addLog("Screenshot refreshed", "system", "📸");
    }
  } catch (e) {
    addLog("Failed to capture screenshot", "error", "❌");
  }
});

// Clear log
clearLog.addEventListener("click", () => {
  logContainer.innerHTML = "";
  addLog("Log cleared", "system", "🗑️");
});

// Modal: Confirm
modalConfirm.addEventListener("click", () => {
  confirmModal.classList.remove("visible");
  if (pendingActions) {
    addLog("User confirmed. Executing actions...", "success", "✅");
    socket.emit("confirm_action", { actions: pendingActions });
    pendingActions = null;
  }
});

// Modal: Cancel
modalCancel.addEventListener("click", () => {
  confirmModal.classList.remove("visible");
  if (pendingActions) {
    addLog("User cancelled the action", "warning", "🚫");
    socket.emit("reject_action", {});
    pendingActions = null;
    setBusy(false);
    resetPipeline();
  }
});

// ── SocketIO Event Handlers ─────────────────────────────────────
socket.on("connect", () => {
  connectionBadge.classList.add("connected");
  connectionBadge.classList.remove("error");
  connectionBadge.querySelector(".status-text").textContent = "Connected";
  addLog("Connected to server", "success", "🟢");
});

socket.on("disconnect", () => {
  connectionBadge.classList.remove("connected");
  connectionBadge.classList.add("error");
  connectionBadge.querySelector(".status-text").textContent = "Disconnected";
  addLog("Disconnected from server", "error", "🔴");
});

socket.on("server_status", (data) => {
  if (!data.api_key_set) {
    addLog(
      "⚠️ Gemini API key not configured! Add it to .env file.",
      "warning",
      "🔑",
    );
  }
});

socket.on("agent_status", (data) => {
  const { stage, data: stageData } = data;

  // Map stages to pipeline visual
  const stageMap = {
    parsing_intent: "parsing_intent",
    intent_parsed: "parsing_intent",
    capturing_screen: "capturing_screen",
    screen_captured: "capturing_screen",
    analyzing_screen: "analyzing_screen",
    screen_analyzed: "analyzing_screen",
    planning_actions: "planning_actions",
    actions_planned: "planning_actions",
    executing: "executing",
    action_done: "executing",
    verifying: "executing",
    verified: "executing",
    narrating: "analyzing_screen",
    complete: "complete",
    cancelled: "complete",
  };

  const pipelineStage = stageMap[stage] || stage;
  setPipelineStage(pipelineStage);

  // Process each stage
  switch (stage) {
    case "parsing_intent":
      pipelineDetail.innerHTML = `<p>🧠 Parsing: "${stageData.text}"</p>`;
      break;

    case "intent_parsed":
      pipelineDetail.innerHTML = `<p>✅ Intent: ${stageData.task || "unknown"}</p>`;
      addLog(`Intent parsed: ${stageData.task || "unknown"}`, "action", "🧠");
      break;

    case "capturing_screen":
      pipelineDetail.innerHTML = "<p>📸 Capturing screenshot...</p>";
      break;

    case "screen_captured":
      if (stageData.base64) updatePreview(stageData.base64);
      pipelineDetail.innerHTML = `<p>📸 Captured: ${stageData.width}×${stageData.height}</p>`;
      addLog("Screenshot captured", "action", "📸");
      break;

    case "analyzing_screen":
      pipelineDetail.innerHTML = "<p>👁️ Analyzing UI elements...</p>";
      break;

    case "screen_analyzed":
      const elements = stageData.relevant_elements?.length || 0;
      pipelineDetail.innerHTML = `<p>👁️ Found ${elements} UI elements. App: ${stageData.current_app || "unknown"}</p>`;
      addLog(
        `Screen analyzed: ${elements} elements found in ${stageData.current_app || "unknown"}`,
        "action",
        "👁️",
      );
      break;

    case "planning_actions":
      pipelineDetail.innerHTML = "<p>📋 Planning actions...</p>";
      break;

    case "actions_planned":
      pipelineDetail.innerHTML = `<p>📋 Planned ${stageData.count} action(s)</p>`;
      addLog(`Planned ${stageData.count} action(s)`, "action", "📋");
      break;

    case "executing":
      pipelineDetail.innerHTML = `<p>⚡ Step ${stageData.step}/${stageData.total}: ${stageData.action?.description || "executing..."}</p>`;
      addLog(
        `Executing step ${stageData.step}/${stageData.total}: ${stageData.action?.description || "..."}`,
        "action",
        "⚡",
      );
      break;

    case "action_done":
      const res = stageData.result;
      const icon = res?.success ? "✅" : "❌";
      addLog(
        `${icon} ${res?.detail || "action completed"}`,
        res?.success ? "success" : "error",
        icon,
      );
      break;

    case "verifying":
      pipelineDetail.innerHTML = `<p>🔍 Verifying step ${stageData.step}...</p>`;
      break;

    case "verified":
      if (stageData.base64) updatePreview(stageData.base64);
      break;

    case "narrating":
      pipelineDetail.innerHTML = "<p>🗣️ Describing screen...</p>";
      break;

    case "complete":
      setPipelineStage("complete");
      pipelineBadge.textContent = "Done";
      pipelineBadge.className = "card-badge";
      pipelineDetail.innerHTML = `<p>✅ Completed (${stageData.total_steps || 0} steps)</p>`;
      setBusy(false);
      voiceModeBadge.textContent = "Ready";
      voiceModeBadge.className = "card-badge";
      addLog("Pipeline complete!", "success", "🎉");
      break;

    case "cancelled":
      resetPipeline();
      setBusy(false);
      voiceModeBadge.textContent = "Ready";
      voiceModeBadge.className = "card-badge";
      addLog("Action cancelled", "warning", "🚫");
      break;
  }
});

socket.on("confirmation_required", (data) => {
  pendingActions = data.actions;
  modalMessage.textContent =
    data.message || "This action may have permanent effects.";

  // Populate action list
  modalActionsList.innerHTML = "";
  data.actions.forEach((action, i) => {
    const item = document.createElement("div");
    item.className = "modal-action-item";
    item.innerHTML = `
            <span class="modal-action-step">${i + 1}</span>
            <span>${action.description || action.action}</span>
        `;
    modalActionsList.appendChild(item);
  });

  confirmModal.classList.add("visible");
  addLog("⚠️ Confirmation required — check the dialog", "warning", "⚠️");
});

socket.on("narration_result", (data) => {
  narrationContent.classList.add("active");
  narrationContent.innerHTML = `<p>${data.narration}</p>`;
  setBusy(false);
  voiceModeBadge.textContent = "Ready";
  voiceModeBadge.className = "card-badge";
  pipelineBadge.textContent = "Done";
  pipelineBadge.className = "card-badge";
  pipelineDetail.innerHTML = "<p>✅ Screen narration complete</p>";
  addLog("Screen narrated", "success", "💬");

  // Speak the narration using Google Cloud Text-to-Speech
  speakWithCloudTTS(data.narration);
});

/**
 * Synthesize speech using Google Cloud Text-to-Speech API via /api/tts endpoint.
 * Falls back to browser speechSynthesis if Cloud TTS fails.
 */
async function speakWithCloudTTS(text) {
  try {
    addLog("🔊 Synthesizing speech via Cloud TTS...", "system", "🔊");
    const res = await fetch("/api/tts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    });

    if (!res.ok) {
      throw new Error(`TTS API returned ${res.status}`);
    }

    const blob = await res.blob();
    const audioUrl = URL.createObjectURL(blob);
    const ttsAudio = document.getElementById("ttsAudio");
    ttsAudio.src = audioUrl;
    ttsAudio.play();
    addLog("🔊 Playing Cloud TTS audio", "success", "🔊");
  } catch (e) {
    addLog(`Cloud TTS failed: ${e.message}. Falling back to browser TTS.`, "warning", "⚠️");
    // Fallback to browser TTS
    if ("speechSynthesis" in window) {
      const utterance = new SpeechSynthesisUtterance(text);
      utterance.rate = 0.95;
      utterance.pitch = 1;
      speechSynthesis.speak(utterance);
    }
  }
}

socket.on("execution_complete", (data) => {
  setPipelineStage("complete");
  pipelineBadge.textContent = "Done";
  pipelineBadge.className = "card-badge";
  pipelineDetail.innerHTML = `<p>✅ All ${data.total_steps} action(s) executed</p>`;
  setBusy(false);
  voiceModeBadge.textContent = "Ready";
  voiceModeBadge.className = "card-badge";
  addLog(`Execution complete: ${data.total_steps} action(s)`, "success", "🎉");
});

socket.on("agent_error", (data) => {
  setBusy(false);
  resetPipeline();
  pipelineBadge.textContent = "Error";
  pipelineBadge.className = "card-badge error";
  voiceModeBadge.textContent = "Ready";
  voiceModeBadge.className = "card-badge";
  addLog(`Error: ${data.error}`, "error", "❌");
});

// ── Initialize ──────────────────────────────────────────────────
initAudioRecording();
addLog(
  "Voice Screen Agent ready. Say something or type a command!",
  "system",
  "🚀",
);
