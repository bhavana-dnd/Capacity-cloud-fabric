#!/usr/bin/env bash
# =============================================================================
# RoboNexus Enterprise Robot AI Private Cloud - Linux Launcher
# =============================================================================
set -e

CYAN='\033[0;36m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

echo -e "${CYAN}==============================================================${NC}"
echo -e "${CYAN}      ROBONEXUS — ROBOTICS-AWARE PRIVATE AI CLOUD             ${NC}"
echo -e "${CYAN}                Linux Mission Launcher                        ${NC}"
echo -e "${CYAN}==============================================================${NC}"

# Set Redis Host and Port and unbuffered Python output
export REDIS_HOST="127.0.0.1"
export REDIS_PORT="6379"
export PYTHONUNBUFFERED="1"

# Step 1: Ensure Redis is Running
echo -e "\n${YELLOW}[1/4] Checking Redis State Fabric on 127.0.0.1:6379...${NC}"
if ! python3 -c "import socket; s = socket.socket(); s.settimeout(1); exit(0 if s.connect_ex(('127.0.0.1', 6379)) == 0 else 1)" 2>/dev/null; then
    echo -e "${YELLOW}[*] Redis is not active. Attempting to start container...${NC}"
    if docker ps -a --format '{{.Names}}' 2>/dev/null | grep -q "^robonexus-redis$"; then
        docker start robonexus-redis >/dev/null 2>&1
        echo -e "${GREEN}[+] Started existing container 'robonexus-redis'.${NC}"
    elif docker ps -a --format '{{.Names}}' 2>/dev/null | grep -q "^yhack26-redis$"; then
        docker start yhack26-redis >/dev/null 2>&1
        echo -e "${GREEN}[+] Started existing container 'yhack26-redis'.${NC}"
    elif command -v docker >/dev/null 2>&1; then
        docker run -d --name robonexus-redis -p 6379:6379 redis:7-alpine >/dev/null 2>&1
        echo -e "${GREEN}[+] Spawned new Redis container 'robonexus-redis' on port 6379.${NC}"
    elif command -v redis-server >/dev/null 2>&1; then
        redis-server --daemonize yes
        echo -e "${GREEN}[+] Started native redis-server daemon.${NC}"
    else
        echo -e "${RED}[!] Redis server not found. Please install Redis or start Docker.${NC}"
        exit 1
    fi
    sleep 1
else
    echo -e "${GREEN}[+] Redis is active on 127.0.0.1:6379.${NC}"
fi

# Step 2: Virtual Environment
echo -e "\n${YELLOW}[2/4] Verifying Python runtime and virtual environment...${NC}"
if [ -d ".venv" ]; then
    PYTHON_BIN="$ROOT_DIR/.venv/bin/python"
    UVICORN_BIN="$ROOT_DIR/.venv/bin/uvicorn"
    STREAMLIT_BIN="$ROOT_DIR/.venv/bin/streamlit"
elif [ -d "venv" ]; then
    PYTHON_BIN="$ROOT_DIR/venv/bin/python"
    UVICORN_BIN="$ROOT_DIR/venv/bin/uvicorn"
    STREAMLIT_BIN="$ROOT_DIR/venv/bin/streamlit"
else
    echo -e "${YELLOW}[*] Setting up virtual environment (.venv)...${NC}"
    python3 -m venv .venv
    .venv/bin/pip install --upgrade pip
    .venv/bin/pip install -r requirements.txt
    PYTHON_BIN="$ROOT_DIR/.venv/bin/python"
    UVICORN_BIN="$ROOT_DIR/.venv/bin/uvicorn"
    STREAMLIT_BIN="$ROOT_DIR/.venv/bin/streamlit"
fi
echo -e "${GREEN}[+] Using Python environment: $PYTHON_BIN${NC}"

# Step 3: Clean up previous running instances
echo -e "\n${YELLOW}[3/4] Cleaning up previous instances...${NC}"
pkill -f "uvicorn server:app" 2>/dev/null || true
pkill -f "python worker.py" 2>/dev/null || true
pkill -f "streamlit run dashboard.py" 2>/dev/null || true
sleep 1

# Step 4: Launch Services
echo -e "\n${YELLOW}[4/4] Launching Private AI Cloud Services...${NC}"

# Create logs directory
mkdir -p "$ROOT_DIR/logs"

echo -e "  [+] Starting FastAPI Gateway (Port 8000)..."
"$UVICORN_BIN" server:app --host 0.0.0.0 --port 8000 > "$ROOT_DIR/logs/gateway.log" 2>&1 &
GATEWAY_PID=$!

echo -e "  [+] Starting YOLOv8 AI Inference Worker..."
"$PYTHON_BIN" worker.py > "$ROOT_DIR/logs/worker.log" 2>&1 &
WORKER_PID=$!

echo -e "  [+] Starting Streamlit Mission Control (Port 8501)..."
"$STREAMLIT_BIN" run dashboard.py --server.port 8501 --server.headless true --server.enableCORS false > "$ROOT_DIR/logs/dashboard.log" 2>&1 &
DASHBOARD_PID=$!

cleanup() {
    echo -e "\n${YELLOW}[*] Shutting down services...${NC}"
    kill "$GATEWAY_PID" "$WORKER_PID" "$DASHBOARD_PID" 2>/dev/null || true
    echo -e "${GREEN}[+] All services stopped cleanly.${NC}"
    exit 0
}

trap cleanup SIGINT SIGTERM

sleep 2

# Check if services are actually running
FAILED=0
if ! kill -0 "$GATEWAY_PID" 2>/dev/null; then
    echo -e "${RED}[!] FastAPI Gateway failed to stay up. Check $ROOT_DIR/logs/gateway.log${NC}"
    FAILED=1
fi
if ! kill -0 "$WORKER_PID" 2>/dev/null; then
    echo -e "${RED}[!] AI Inference Worker failed to stay up. Check $ROOT_DIR/logs/worker.log${NC}"
    FAILED=1
fi
if ! kill -0 "$DASHBOARD_PID" 2>/dev/null; then
    echo -e "${RED}[!] Streamlit Dashboard failed to stay up. Check $ROOT_DIR/logs/dashboard.log${NC}"
    FAILED=1
fi

if [ $FAILED -ne 0 ]; then
    echo -e "\n${RED}[ERROR] One or more services failed to start. Stopping remaining processes.${NC}"
    cleanup
fi

echo -e "\n${GREEN}==============================================================${NC}"
echo -e "${GREEN} [SUCCESS] Private AI Cloud is operational!                   ${NC}"
echo -e "${GREEN}==============================================================${NC}"
echo -e " - API Gateway:        ${CYAN}http://127.0.0.1:8000${NC}"
echo -e " - Interactive Docs:   ${CYAN}http://127.0.0.1:8000/docs${NC}"
echo -e " - Web Dashboard:      ${CYAN}http://127.0.0.1:8000/dashboard${NC}"
echo -e " - Streamlit Station:  ${CYAN}http://localhost:8501${NC}"
echo -e " - Logs Directory:     ${CYAN}$ROOT_DIR/logs/${NC}"
echo -e "--------------------------------------------------------------"
echo -e "To run the multi-robot concurrent stress simulation in another terminal:"
echo -e "  ${YELLOW}$PYTHON_BIN robot_simulator.py${NC}"
echo -e "--------------------------------------------------------------"
echo -e "${YELLOW}Press Ctrl+C to stop all services.${NC}"

# Wait for background processes
wait
