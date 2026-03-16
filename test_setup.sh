#!/bin/bash
echo "Starting Cloud Agent Backend (Port 8080)..."
cd cloud_agent
export PORT=8080
python3 app.py &
CLOUD_PID=$!

echo "Starting Local Executor Client (Port 5050)..."
cd ../local_client
python3 server.py &
LOCAL_PID=$!

echo "Both servers running. Press Ctrl+C to stop."
wait
