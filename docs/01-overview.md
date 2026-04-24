# YouTube Video Polish Subtitle Pipeline — Overview

## Goal
Build an automated pipeline that:

1. Downloads a YouTube video via `yt-dlp`
2. Downloads the transcript/subtitles if available
3. Translates the transcript to **Polish** using a **local LLM**
4. Bakes the Polish subtitles into the downloaded video
5. **Fallback**: if no transcript is available, transcribes the video audio locally

## Constraints
- **Host**: MacBook Pro M4 Max, 128 GB unified memory
- **Memory budget**: ~64 GB for LLM workloads
- **All inference local** — no cloud APIs for transcription/translation
- **Target language**: Polish

## High-Level Pipeline

```
YouTube URL
    │
    ▼
┌─────────────────┐
│ 1. yt-dlp       │──► Video file (MP4/MKV)
│    + subtitles  │──► Subtitle file (SRT/VTT/JSON) ──► skip to step 3
└─────────────────┘
    │ no subs available
    ▼
┌─────────────────┐
│ 2. Local        │──► Transcript (SRT)
│    Transcription│    (Whisper / MLX-Whisper / faster-whisper)
└─────────────────┘
    │
    ▼
┌─────────────────┐
│ 3. Local LLM    │──► Polish translation (SRT)
│    Translation  │    (Llama / Qwen / Mistral / NLLB-200 / MADLAD)
└─────────────────┘
    │
    ▼
┌─────────────────┐
│ 4. Subtitle     │──► Final video with baked-in Polish subs
│    Burn-in      │    (ffmpeg)
└─────────────────┘
```

## Deliverables
This folder contains:
- `01-overview.md` — this document
- `02-hardware-specs.md` — M4 Max capabilities and memory budget
- `03-tools-research.md` — tool-by-tool deep dive
- `04-pipeline-design.md` — recommended architecture and data flow
- `05-local-llm-research.md` — model comparison for transcription & translation
- `06-questions-and-next-steps.md` — open questions before implementation
