# Questions & Next Steps

Before implementing the pipeline, the following clarifying questions need answers:

---

## Open Questions

### 1. Subtitle Delivery Format
**"Bake transcript into the downloaded video"** — does this mean:
- **(A) Hardcoded / burned-in**: Subtitles are rendered as pixels on the video. Cannot be turned off. Video must be re-encoded.
- **(B) Soft / embedded**: Subtitles stored as a track inside MP4/MKV. User can toggle on/off. No re-encoding needed.
- **(C) Both**: Produce one video with burned-in subs AND keep the separate SRT file.

**Impact**: Hardcoding requires ffmpeg re-encode (slow, quality loss possible). Soft subs are near-instant.

### 2. Subtitle Styling
If burning in, what style?
- Font: Arial, Helvetica, something else?
- Size: small (18px), medium (24px), large (32px)?
- Position: bottom center (standard), or avoid lower-third graphics?
- Background: black box outline, semi-transparent bar, or text outline only?
- Color: white text with black outline (standard), or yellow/white?

**Impact**: Determines whether we generate plain SRT or styled ASS subtitles.

### 3. Video Output Quality
When burning subtitles, ffmpeg must re-encode the video.
- **CRF value**: Lower = higher quality, larger file. Default is 23. Acceptable range 18-28.
- **Codec**: libx264 (software, slow but compatible) or h264_videotoolbox (hardware, fast, slightly larger files).
- **Resolution**: Keep original, or scale down (e.g., 1080p → 720p to save space)?

### 4. Pipeline Interface
How do you want to invoke this?
- **(A) CLI script**: `python pipeline.py <youtube_url>`
- **(B) Makefile / Justfile**: `just download URL`, `just translate`, `just burn`
- **(C) Interactive**: Ask questions at runtime (language, burn vs soft, etc.)
- **(D) Config-driven**: JSON/YAML config file per batch of videos

### 5. Batch Processing
Will this process one video at a time, or do you need queue/batch support?
- Single video: simple sequential pipeline
- Batch: need job queue, progress tracking, failure handling

### 6. Source Language Handling
The current design assumes source is English (most common on YouTube). Should the pipeline:
- Auto-detect source language and translate to Polish regardless?
- Support a `--source-lang` flag?
- Skip translation if source is already Polish?

### 7. Translation Model Preference
- **Quality-first** (Llama 3.3 70B, ~10 min per hour of video)
- **Speed-first** (Qwen2.5 7B, ~2 min per hour of video, lower quality)
- **Tiers**: Fast mode by default, quality mode via flag?

### 8. Storage & Cleanup
- Keep intermediate files (raw video, English SRT, Polish SRT) or delete them?
- Working directory structure preference?

### 9. Audio Extraction for Transcription
If fallback transcription is needed, should we:
- Transcribe directly from the video file (simpler)
- Extract audio to WAV/MP3 first (faster for repeated processing)

---

## Recommended Next Steps

Once questions are answered, the implementation plan is:

### Phase 1: Foundation (Day 1)
1. Install `yt-dlp`, `ffmpeg`, `ollama`
2. Pull `llama3.3:70b` and `qwen2.5:7b` into Ollama
3. Install `mlx-whisper`
4. Create working directory structure

### Phase 2: Core Pipeline (Day 1-2)
1. Build `download.py`: yt-dlp wrapper with subtitle detection
2. Build `translate.py`: SRT parser + chunked LLM translation via Ollama API
3. Build `burn.py`: ffmpeg wrapper for hardcoded or soft subtitles

### Phase 3: Integration (Day 2)
1. Build `pipeline.py` master script
2. Add idempotency (skip completed steps)
3. Add logging and progress output
4. Error handling (no subs, translation failures, etc.)

### Phase 4: Polish (Day 3)
1. Add ASS styling support if hardcoding
2. Add batch processing if needed
3. Write README with usage examples
4. Test on 3-5 diverse videos (English, no subs, already-Polish)

---

## Quick Validation Checklist

To verify the setup works before building the full pipeline:

```bash
# 1. yt-dlp works
yt-dlp --list-subs "https://youtube.com/watch?v=VIDEO_ID"

# 2. Ollama serves
ollama serve &
curl http://localhost:11434/api/tags

# 3. MLX Whisper works
python3 -c "import mlx_whisper; print('OK')"

# 4. ffmpeg works
ffmpeg -version | head -1
```

---

**Please answer the open questions above so we can proceed to implementation.**
