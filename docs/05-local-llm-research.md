# Local LLM Research: Transcription & Translation

## Hardware Context Recap
- MacBook Pro M4 Max, 128 GB unified memory
- Budget: ~64 GB for LLM workloads
- Apple Silicon optimized inference: llama.cpp (Metal), MLX (native), CTranslate2 (Metal)

---

## PART A: TRANSCRIPTION MODELS

### Whisper (OpenAI)
The de-facto standard for open-source speech recognition.

| Variant | Implementation | Speed on M4 Max | Quality | Recommendation |
|---------|---------------|-----------------|---------|----------------|
| **mlx-whisper** | Apple MLX | Very Fast | Excellent | **Primary choice** |
| **whisper.cpp** | ggerganov/C++ | Fast | Excellent | Secondary/fallback |
| **faster-whisper** | CTranslate2 | Moderate | Excellent | If MLX issues |
| **insanely-fast-whisper** | transformers | Moderate | Excellent | Batch optimized |

### mlx-whisper Details
- **Repo**: `github.com/ml-explore/mlx-examples/tree/main/whisper`
- **Install**: `pip install mlx-whisper`
- **Model sizes**: tiny, base, small, medium, large, large-v3
- **VRAM**: large-v3 uses ~2-4 GB
- **Special flags**:
  - `--word-level-timestamps` for precise SRT
  - `--output_format srt`
  - `--language en` (auto-detect if omitted)
  - `--condition-on-previous-text` (helps with context)

### whisper.cpp Details
- **Repo**: `github.com/ggerganov/whisper.cpp`
- **Build**: `make` (or download prebuilt macOS binary)
- **CoreML**: Can convert models to CoreML for ANE acceleration
- **Usage**:
  ```bash
  ./main -m models/ggml-large-v3.bin -f audio.wav --output-srt
  ```
- **Pros**: Extremely mature, CoreML support, very low latency
- **Cons**: Requires building from source or finding prebuilt binary

### Model Size Recommendation
- **For accurate transcription**: `large-v3` (1.5 GB model file, ~4 GB RAM)
- **For speed-critical**: `medium` (769 MB model file, ~2 GB RAM)
- **For memory-constrained**: `small` (244 MB model file, ~1 GB RAM)

**Verdict**: Use **mlx-whisper large-v3** as default. It is the most native Apple Silicon implementation and uses the Neural Engine efficiently.

---

## PART B: TRANSLATION MODELS

### Option 1: General-Purpose LLM (Recommended for Quality)

These models handle nuance, context, named entities, and documentary-style speech far better than dedicated translation models.

#### Llama 3.3 70B Instruct
- **Context**: 128k tokens
- **Polish quality**: Excellent. Meta trained on very diverse multilingual data.
- **GGUF sizes**:
  - Q4_K_M: ~42 GB RAM → **Fits in budget**
  - Q5_K_M: ~48 GB RAM → **Fits in budget**
  - Q6_K: ~55 GB RAM → Tight but fits
- **Speed**: ~15-25 tok/sec on M4 Max (Metal)
- **Ollama pull**: `ollama pull llama3.3:70b`
- **Strengths**: Best-in-class reasoning, handles long context well, excellent instruction following

#### Qwen2.5 72B Instruct
- **Context**: 128k tokens
- **Polish quality**: Excellent. Alibaba's Qwen series is known for strong multilingual performance, especially Asian and European languages.
- **GGUF sizes**:
  - Q4_K_M: ~45 GB RAM → **Fits in budget**
- **Speed**: ~15-25 tok/sec on M4 Max (Metal)
- **Ollama pull**: `ollama pull qwen2.5:72b`
- **Strengths**: Strong non-English performance, good at following complex formatting instructions

#### Qwen2.5 7B / 14B / 32B (Fast Tiers)
- **7B Q8_0**: ~8 GB RAM — acceptable quality, very fast (~80 tok/sec)
- **14B Q6_K**: ~12 GB RAM — good quality, fast
- **32B Q4_K_M**: ~20 GB RAM — very good quality, moderate speed
- **Use case**: When 70B is too slow or not needed

#### Mistral Large 2 (123B MoE)
- **Effective params**: ~123B (Mixture of Experts)
- **GGUF size**: Q4_K_M ~45-50 GB
- **Polish quality**: Good, but slightly behind Llama 3.3 and Qwen2.5 for Slavic languages
- **Note**: MoE models can be slower on Apple Silicon because gating overhead is not as optimized as on CUDA

### Option 2: Dedicated Translation Model (Recommended for Speed)

These are encoder-decoder models trained specifically for translation. Much faster but less nuanced.

#### NLLB-200 (Facebook / Meta)
- **Models**: 600M, 1.3B, 3.3B
- **3.3B size**: ~6.7 GB in float16, ~3.5 GB in int8
- **Framework**: transformers, ctranslate2
- **Pros**: 200 languages, deterministic, fast
- **Cons**: Struggles with colloquial speech, documentary interviews, and context beyond sentence level
- **Polish quality**: Moderate — grammatically correct but can sound robotic

#### MADLAD-400 (Google)
- **Models**: 3B, 7B, 10B
- **7B size**: ~14 GB float16, ~7 GB int8
- **Framework**: ctranslate2, transformers
- **Pros**: Trained on massive web crawl, good European language coverage
- **Cons**: Similar to NLLB — sentence-level translation lacks document coherence
- **Polish quality**: Good, slightly better than NLLB for European languages

#### Comparison Table

| Model | Type | RAM | Speed | Polish Quality | Context Awareness |
|-------|------|-----|-------|----------------|-------------------|
| Llama 3.3 70B Q4 | General LLM | ~42 GB | ~20 tok/s | **Excellent** | **Excellent** |
| Qwen2.5 72B Q4 | General LLM | ~45 GB | ~20 tok/s | **Excellent** | **Excellent** |
| Qwen2.5 32B Q4 | General LLM | ~20 GB | ~40 tok/s | Very Good | Very Good |
| Qwen2.5 7B Q8 | General LLM | ~8 GB | ~100 tok/s | Good | Good |
| MADLAD-400 7B | Translation | ~7 GB | Very Fast | Good | Poor |
| NLLB-200 3.3B | Translation | ~4 GB | Very Fast | Moderate | Poor |

### Recommendation

**Primary**: **Llama 3.3 70B Instruct (Q4_K_M)** via Ollama or llama.cpp.
- Fits in 64 GB budget with 20 GB headroom
- Best translation quality for documentary/political content
- Handles Hungarian names, institutions, and political jargon better than dedicated models

**Fast mode**: **Qwen2.5 32B Q4_K_M** or **Qwen2.5 7B Q8_0**
- For quick drafts or when processing many videos

**Dedicated fallback**: **MADLAD-400 7B** via CTranslate2
- If you want deterministic, fast translation and can accept lower nuance

---

## PART C: RUNTIME ENVIRONMENT

### Ollama (Recommended for ease of use)
```bash
# Install
brew install ollama

# Pull models
ollama pull llama3.3:70b
ollama pull qwen2.5:32b
ollama pull qwen2.5:7b

# Serve (background)
ollama serve

# API call
 curl http://localhost:11434/api/generate -d '{
  "model": "llama3.3:70b",
  "prompt": "Translate to Polish:\n\nHello world",
  "stream": false
}'
```

### llama.cpp (Recommended for maximum control)
```bash
# Clone and build
 git clone https://github.com/ggerganov/llama.cpp
cd llama.cpp
 cmake -B build -DLLAMA_METAL=ON
 cmake --build build --config Release -j

# Download GGUF
# (from HuggingFace, e.g., bartowski/Llama-3.3-70B-Instruct-GGUF)

# Run
 ./build/bin/llama-cli \
  -m models/Llama-3.3-70B-Instruct-Q4_K_M.gguf \
  -p "Translate to Polish:\n\n[text]" \
  -n 512 --ctx-size 8192
```

### MLX for Translation
```python
from mlx_lm import load, generate

model, tokenizer = load("mlx-community/Llama-3.3-70B-Instruct-4bit")
prompt = "Translate the following to Polish:\n\n[subtitle text]"
response = generate(model, tokenizer, prompt, max_tokens=512)
```

**Note**: MLX for LLMs is excellent but the model ecosystem is smaller than GGUF. Verify models exist in `mlx-community` on HuggingFace.

---

## System Prompt for Translation

Recommended prompt to send to the LLM for subtitle translation:

```
You are a professional translator specializing in documentary subtitles.
Translate the following text to Polish.

Rules:
- Preserve the original tone (formal, informal, sarcastic, etc.)
- Keep speaker labels unchanged (e.g., "JOURNALIST:", "MAYOR:")
- Do not translate names of people, places, or political parties unless they have established Polish equivalents
- Output ONLY the Polish translation, no explanations
- Maintain paragraph breaks

Text to translate:
[CHUNK_TEXT]
```

This prompt structure works well with Llama 3.3 and Qwen2.5.
