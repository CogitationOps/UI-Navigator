# Google Cloud Deployment Guide

This document explains how to deploy the **Cloud Agent** backend to Google Cloud Run, and how to connect your **Local Executor Client** to it.

By splitting the architecture, your heavy ML workloads (Gemini multimodal vision, Google ADK tool planning, and Neural Text-to-Speech) are handled by Google's infrastructure, while a lightweight Python script on your Mac handles the physical execution (screen capturing and mouse/keyboard clicks).

---

## ☁️ Step 1: Deploying the Cloud Agent Backend

### Prerequisites

1. A Google Cloud Project with billing enabled.
2. The [Google Cloud SDK (gcloud CLI)](https://cloud.google.com/sdk/docs/install) installed and authenticated.
3. Your Gemini API Key from [Google AI Studio](https://aistudio.google.com).

### 1. Enable Required APIs

Open your terminal and run the following commands to enable the necessary Google Cloud services on your project:

```bash
gcloud services enable run.googleapis.com
gcloud services enable cloudbuild.googleapis.com
gcloud services enable texttospeech.googleapis.com
```

### 2. Deploy to Cloud Run

Navigate to the `cloud_agent` directory and deploy the container directly from source using the `gcloud` CLI.

```bash
cd cloud_agent

# Deploying from source. This will automatically build the container and deploy it.
gcloud run deploy voice-screen-agent \
  --source . \
  --region us-central1 \
  --allow-unauthenticated \
  --set-env-vars="GEMINI_API_KEY=your_gemini_api_key_here" \
  --port 8080 \
  --memory 1024Mi \
  --cpu 1
```

> [!NOTE]
> Replace `your_gemini_api_key_here` with your actual AI Studio key. We use `--allow-unauthenticated` for ease of setup. If you implement this in production, you should secure this endpoint using IAM!

### 3. Save your Cloud Run Service URL

Once the deployment finishes successfully, the CLI will output a Service URL that looks like `https://voice-screen-agent-xxxxx-uc.a.run.app`.
**Copy this URL!**

---

## 💻 Step 2: Running the Local Executor Client

Now that the "brain" is hosted in the cloud, you need to run the local client script to act as the "hands and eyes" for the agent.

### 1. Configure the Client

Navigate back to the `local_client` folder and configure its environment variables:

```bash
cd ../local_client
cp .env.example .env
```

Open the `.env` file and set the `CLOUD_AGENT_URL` to the URL you saved in Step 1.

```env
CLOUD_AGENT_URL=https://voice-screen-agent-xxxxx-uc.a.run.app
PORT=5050
```

### 2. Install Local Dependencies

The local client uses a much smaller dependency footprint because it no longer runs heavy ML libraries locally:

```bash
pip3 install -r requirements.txt
```

### 3. Start the Client

Run the local web server:

```bash
python3 server.py
```

### 4. Open Control Panel

Open your browser and navigate to `http://localhost:5050`.
Click the microphone button and issue commands. Your local machine will capture the screen, securely upload it to your Cloud Run instance, wait for the AI to generate coordinates, and then physically execute the actions perfectly on your Mac!
