# Tools Research

## 1. Video Download: yt-dlp

**Role**: Download YouTube video + extract existing subtitles/transcripts

**Capabilities relevant to pipeline**:
- `--write-subs` — write subtitle file to disk
- `--write-auto-subs` — download auto-generated (ASR) subtitles
- `--sub-langs pl,en` — specify language preference
- `--convert-subs srt` — convert YouTube VTT to SRT
- `--skip-download` — useful if we only need subtitles
- `--list-subs` — check available subs before downloading
- Supports all major formats: MP4, WEBM, MKV

**Output formats**:
- Video: MP4 (H.264/AAC) for maximum compatibility, or MKV for embedding soft subs
- Subtitles: SRT, VTT, JSON (with `--dump-json`)

**Installation**:
```bash
brew install yt-dlp
# or
pip install yt-dlp
```

---

## 2. Transcription (Fallback when no subs exist)

### Option A: whisper.cpp
- **Pros**: C++ implementation, very fast on Apple Silicon via Metal/ANE, low memory footprint, supports CoreML on macOS
- **Cons**: Requires compilation or prebuilt binary; slightly more setup
- **Model sizes**:
  - tiny (~39 MB) — fast, low quality
  - base (~74 MB)
  - small (~244 MB)
  - medium (~769 MB)
  - large-v2/v3 (~1.5 GB) — recommended for best accuracy
- **RAM usage**: Large-v3 uses ~4–6 GB during inference
- **Repo**: https://github.com/ggerganov/whisper.cpp

### Option B: mlx-whisper (Apple MLX)
- **Pros**: Apple's native framework, extremely optimized for M-series chips, uses ANE efficiently
- **Cons**: Requires `mlx` and `mlx-whisper` packages; newer project
- **Installation**: `pip install mlx-whisper`
- **Usage**: `mlx_whisper audio.mp3 --model large-v3 --output_format srt`
- **Performance**: Often faster than whisper.cpp on Apple Silicon

### Option C: faster-whisper (CTranslate2)
- **Pros**: Supports GPU via Metal on macOS, accurate, supports VAD (voice activity detection) for better timestamps
- **Cons**: Slightly heavier dependencies; Metal support is less mature than CUDA
- **Installation**: `pip install faster-whisper`

### Recommendation
**Primary**: `mlx-whisper` for transcription fallback. It is the most native and fastest on M4 Max.
**Secondary**: `whisper.cpp` if mlx-whisper has compatibility issues.

---

## 3. Translation to Polish

### Strategy: Two possible approaches

#### Approach 1: General-Purpose Local LLM (Recommended)
Use a large multilingual LLM that understands both source language (usually English) and Polish natively. Send chunks of transcript with a system prompt.

**Advantages**:
- Better context understanding (idioms, sarcasm, cultural references)
- Can handle speaker labels, formatting instructions
- One model does it all

**Disadvantages**:
- Slower than dedicated translation models
- Requires careful chunking to stay within context window

#### Approach 2: Dedicated Translation Model
Use models purpose-built for translation (NLLB-200, MADLAD-400, M2M-100).

**Advantages**:
- Faster, more deterministic
- Lower memory footprint
- No need for prompt engineering

**Disadvantages**:
- Lower quality on nuanced/colloquial content
- May struggle with documentary-style speech (interviews, political jargon)
- English→Polish quality varies by model

### Specific Models Researched

#### General LLMs (GGUF via llama.cpp / Ollama)
| Model | Quantization | Size | Polish Quality | Notes |
|-------|-------------|------|----------------|-------|
| **Llama 3.3 70B** | Q4_K_M | ~42 GB | Excellent | Strong multilingual, long context |
| **Qwen2.5 72B** | Q4_K_M | ~45 GB | Very Good | Excellent non-English performance |
| **Mistral Large 2** | Q4_K_M | ~45 GB | Good | Strong reasoning, decent Polish |
| **Mixtral 8x7B** | Q4_K_M | ~26 GB | Good | MoE, faster but slightly lower quality |
| **Llama 3.1 8B** | Q8_0 | ~8 GB | Moderate | Fast, acceptable for simple text |
| **Qwen2.5 7B** | Q8_0 | ~8 GB | Good | Surprisingly good for 7B |

**Top pick for quality**: Llama 3.3 70B Q4_K_M or Qwen2.5 72B Q4_K_M. Both fit in 64 GB budget with room to spare.

#### Dedicated Translation Models
| Model | Size | Framework | Notes |
|-------|------|-----------|-------|
| **NLLB-200 3.3B** | ~6.7 GB | CTranslate2 / transformers | Facebook, 200 languages, decent Polish |
| **NLLB-200 1.3B** | ~2.7 GB | CTranslate2 / transformers | Faster, lower quality |
| **MADLAD-400 3B** | ~6 GB | CTranslate2 / transformers | Google, strong on European languages |
| **MADLAD-400 7B** | ~14 GB | CTranslate2 / transformers | Better quality, fits easily |

**Recommendation**: For documentary/political content (like the Direkt36 film), a **general LLM (70B class)** is strongly preferred because:
- It preserves speaker tone and interview context
- It handles named entities (Hungarian names, institutions) more gracefully
- It can follow formatting instructions ("keep timestamps", "preserve speaker labels")

---

## 4. Subtitle Burn-In

### ffmpeg (the universal tool)

**Hardcode (burn) subtitles into video pixels**:
```bash
ffmpeg -i input.mp4 -vf "subtitles=polish.srt:force_style='Fontsize=24,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000'" -c:a copy output.mp4
```

**Embed as soft subtitle track** (non-destructive, user can toggle):
```bash
ffmpeg -i input.mp4 -i polish.srt -c copy -c:s mov_text output.mp4
# For MKV:
ffmpeg -i input.mp4 -i polish.srt -c copy -c:s srt output.mkv
```

**ASS/SSA for styled subtitles**:
- Convert SRT to ASS for advanced styling (position, fonts, colors, borders)
- Tools: `ffmpeg` itself, or `subtitle-edit` (if GUI needed), or Python `pysubs2`

**Python helper for ASS generation** (if we want custom styling):
- `pysubs2` library: read SRT, apply styles, write ASS

---

## 5. Orchestration / Scripting

### Option A: Shell script pipeline
Simple bash script chaining yt-dlp → python processing → ffmpeg.

### Option B: Python script
More flexible for error handling, chunking, API calls to local LLM.

### Option C: Makefile / Justfile
Declarative task runner for the pipeline steps.

**Recommended**: Python script with `subprocess` calls for yt-dlp/ffmpeg, and direct library calls for MLX/translation.
