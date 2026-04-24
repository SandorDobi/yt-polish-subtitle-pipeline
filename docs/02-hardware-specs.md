# Hardware Specs & Memory Budget

## Machine
- **Model**: MacBook Pro (likely 16-inch) with Apple Silicon M4 Max
- **SoC**: M4 Max (3nm)
- **CPU**: 16-core (12 performance + 4 efficiency)
- **GPU**: 40-core with hardware-accelerated ray tracing
- **Neural Engine**: 16-core, 38 TOPS (trillion ops/sec)
- **Memory**: 128 GB unified memory (LPDDR5X, 546 GB/s bandwidth)
- **Storage**: SSD (assume >= 1 TB free for video workloads)
- **OS**: macOS (assumed latest or recent)

## Why This Matters
Apple Silicon uses **unified memory architecture** — CPU, GPU, and Neural Engine share the same memory pool. There is no separate VRAM. This means:
- A 70B model at Q4_K_M (~42 GB) fits entirely in RAM with plenty left for Whisper, OS, and video processing.
- The Neural Engine (ANE) can run Whisper inference at very low power.
- The 40-core GPU can be used for LLM inference via Metal Performance Shaders (MPS) or MLX.

## Memory Budget (64 GB for LLMs)

| Workload | Typical RAM | Notes |
|----------|-------------|-------|
| OS + base apps | ~4 GB | Always reserved |
| yt-dlp + ffmpeg | ~1 GB | Spikes during encode |
| Whisper transcription | ~2–8 GB | Depends on model size (see below) |
| Translation LLM (70B Q4) | ~42–48 GB | Largest consumer |
| Safety headroom | ~8–12 GB | For spikes, caching, other apps |
| **Total LLM budget** | **~64 GB** | Fits comfortably |

## Inference Backends Available on Apple Silicon

1. **llama.cpp** (with Metal GPU offload)
   - Excellent for large LLMs. Offloads layers to GPU.
   - Supports GGUF quantizations (Q4_K_M, Q5_K_M, Q6_K, Q8_0).

2. **MLX / mlx-lm** (Apple's own ML framework)
   - Native Apple Silicon optimization.
   - Very fast for both LLM inference and Whisper.
   - Supports LoRA adapters and quantization.

3. **CTranslate2**
   - Cross-platform, supports Metal on macOS.
   - Good for translation-specific models (NLLB, MADLAD).

4. **Ollama**
   - User-friendly wrapper around llama.cpp.
   - Easy model management, REST API.
   - Recommended for quick prototyping and stable serving.

5. **vLLM**
   - Primarily CUDA/Linux; macOS support is experimental/nonexistent.
   - **Not recommended** for this setup.

## Performance Expectations

| Task | Model | Expected Speed |
|------|-------|----------------|
| Transcription | Whisper Large-v3 (mlx-whisper) | ~real-time or faster |
| Transcription | Whisper Large-v3 (whisper.cpp) | ~0.5–1x real-time |
| Translation | 70B Q4_K_M (llama.cpp/Metal) | ~10–30 tok/sec |
| Translation | 8B Q8 (llama.cpp/Metal) | ~80–120 tok/sec |

For a 1-hour video (~10K tokens of transcript), a 70B model at 20 tok/sec translates in ~8–10 minutes. A smaller 8B model would do it in ~2 minutes but with lower quality.
