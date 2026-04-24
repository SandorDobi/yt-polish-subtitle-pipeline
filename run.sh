#!/usr/bin/env bash
set -euo pipefail

# ---------------------------------------------------------------------------
# YouTube/Local Video → Polish Subtitle Pipeline Runner
#
# Usage: ./run.sh [PIPELINE_ARGS]
#
# This wrapper:
#   1. Activates the Python virtual environment
#   2. Pre-downloads the Whisper model (avoids HF at runtime)
#   3. Starts Ollama server (if not already running) and tears it down after
#   4. Runs pipeline.py with all arguments forwarded
#
# Special flags (consumed by run.sh, not passed to pipeline.py):
#   --setup       Download/cache the Whisper model and exit
#
# Examples:
#   ./run.sh --help
#   ./run.sh --setup
#   ./run.sh --url "https://youtube.com/watch?v=..."
#   ./run.sh --input /path/to/video.mp4 --burn
#   ./run.sh --url "..." --target-lang pl --model llama3.3:70b
# ---------------------------------------------------------------------------

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="${SCRIPT_DIR}/venv"
OLLAMA_URL="${OLLAMA_URL:-http://localhost:11434}"

# Defaults
DEFAULT_WHISPER_MODEL="mlx-community/whisper-large-v3-mlx"
WHISPER_MODEL="${DEFAULT_WHISPER_MODEL}"
SETUP_ONLY=false

# Parse args that belong to run.sh; the rest are forwarded to pipeline.py
PASSTHROUGH_ARGS=()
while [[ $# -gt 0 ]]; do
    case "$1" in
        --whisper-model)
            WHISPER_MODEL="$2"
            PASSTHROUGH_ARGS+=("$1" "$2")
            shift 2
            ;;
        --setup)
            SETUP_ONLY=true
            shift
            ;;
        *)
            PASSTHROUGH_ARGS+=("$1")
            shift
            ;;
    esac
done

echo "[run.sh] Pipeline wrapper starting..."

# ---------------------------------------------------------------------------
# 1. Check / activate virtual environment
# ---------------------------------------------------------------------------
if [[ ! -d "${VENV_DIR}" ]]; then
    echo "[run.sh] ERROR: Virtual environment not found at ${VENV_DIR}"
    echo "[run.sh] Run: python3 -m venv venv && source venv/bin/activate && pip install -r requirements.txt"
    exit 1
fi

# shellcheck source=/dev/null
source "${VENV_DIR}/bin/activate"

# ---------------------------------------------------------------------------
# 2. Pre-download Whisper model
# ---------------------------------------------------------------------------
ensure_whisper_model() {
    echo "[run.sh] Ensuring whisper model is cached: ${WHISPER_MODEL}"
    WHISPER_MODEL="${WHISPER_MODEL}" python3 -c "
import os
import mlx_whisper.load_models as lm
model = os.environ['WHISPER_MODEL']
lm.load_model(model)
print(f'[run.sh] Whisper model ready: {model}')
"
}

ensure_whisper_model

if [[ "$SETUP_ONLY" == true ]]; then
    echo "[run.sh] Setup complete. Model cached."
    exit 0
fi

# ---------------------------------------------------------------------------
# 3. Start Ollama if not already running
# ---------------------------------------------------------------------------
OLLAMA_PID=""
OLLAMA_WAS_RUNNING=false

start_ollama() {
    echo "[run.sh] Starting Ollama server..."
    # Use optimal settings for M4 Max: Flash Attention + quantized KV cache
    export OLLAMA_FLASH_ATTENTION=1
    export OLLAMA_KV_CACHE_TYPE=q8_0
    ollama serve &
    OLLAMA_PID=$!
    # Wait for API to become responsive
    local attempts=0
    while ! curl -sf "${OLLAMA_URL}/api/tags" >/dev/null 2>&1; do
        sleep 0.5
        attempts=$((attempts + 1))
        if [[ $attempts -ge 30 ]]; then
            echo "[run.sh] ERROR: Ollama failed to start within 15 seconds"
            kill "${OLLAMA_PID}" 2>/dev/null || true
            exit 1
        fi
    done
    echo "[run.sh] Ollama is ready at ${OLLAMA_URL}"
}

cleanup_ollama() {
    if [[ -n "${OLLAMA_PID}" ]]; then
        echo "[run.sh] Stopping Ollama (PID ${OLLAMA_PID})..."
        kill "${OLLAMA_PID}" 2>/dev/null || true
        wait "${OLLAMA_PID}" 2>/dev/null || true
    fi
}

trap cleanup_ollama EXIT

if curl -sf "${OLLAMA_URL}/api/tags" >/dev/null 2>&1; then
    OLLAMA_WAS_RUNNING=true
    echo "[run.sh] Ollama already running at ${OLLAMA_URL}"
else
    start_ollama
fi

# ---------------------------------------------------------------------------
# 4. Run the pipeline with all arguments forwarded
# ---------------------------------------------------------------------------
python3 "${SCRIPT_DIR}/pipeline.py" "${PASSTHROUGH_ARGS[@]}"
