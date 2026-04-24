# Pipeline Design & Architecture

## Recommended Architecture

```
┌───────────────────────────────────────────────────────────────┐
│                    INPUT: YouTube URL                                │
└───────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
┌────────────────────────────0───────────────────────────────────┐
│  STEP 1: DOWNLOAD                                               │
│  Tool: yt-dlp                                                   │
│  ──────────────────────────────────────────────────────────────── │
│  yt-dlp --write-subs --write-auto-subs --sub-langs en,pl \     │
│         --convert-subs srt --output "%(id)s/%(title)s.%(ext)s" \ │
│         <URL>                                                  │
│                                                                │
│  Outputs:                                                     │
│    • video.mp4                                                │
│    • video.en.srt  (if exists)                                │
│    • video.pl.srt  (if exists) → skip to Step 4 if good      │
└───────────────────────────────────────────────────────────────┘
                                    │
                    ┌────────────┐
                    │ subs found?  │
                    └────────────┘
                   Yes /           \ No
                  │                 ▼
                  ▼         ┌───────────────────────────────────────────────────────────────┐
          ┌──────────────┐    │  STEP 2: TRANSCRIBE (Fallback)                           │
          │ skip to   │    │  Tool: mlx-whisper                                       │
          │ Step 3    │    │  ──────────────────────────────────────────────────────────────── │
          └──────────────┘    │  mlx_whisper video.mp4 --model large-v3 \               │
                             │         --language en --output_format srt \               │
                             │         --output_dir .                                    │
                             │                                                           │
                             │  Output: video.srt                                       │
                             └───────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
┌───────────────────────────────────────────────────────────────┐
│  STEP 3: TRANSLATE                                             │
│  Tool: Local LLM via Ollama or llama.cpp                       │
│  ──────────────────────────────────────────────────────────────── │
│  Process:                                                      │
│    1. Parse SRT into chunks (preserve timestamps)             │
│    2. Send each chunk to LLM with system prompt:               │
│       "Translate the following subtitle text to Polish.        │
│        Preserve meaning, tone, and named entities.             │
│        Output only the Polish translation."                    │
│    3. Re-assemble into Polish SRT                               │
│                                                                │
│  Model: Llama 3.3 70B Q4_K_M (Ollama)                          │
│  Context window: 128k tokens                                   │
│  Chunk size: ~2000-4000 chars (~500-1000 tokens)              │
│  Overlap: ~100 chars to avoid cutting mid-sentence            │
│                                                                │
│  Alternative fast mode:                                        │
│    Model: Qwen2.5 7B Q8_0 (fits in ~8 GB)                     │
│    Use when quality can be traded for speed                    │
└───────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
┌───────────────────────────────────────────────────────────────┐
│  STEP 4: BURN SUBTITLES                                        │
│  Tool: ffmpeg                                                   │
│  ──────────────────────────────────────────────────────────────── │
│  Option A: Hardcoded (burned-in)                               │
│  ffmpeg -i video.mp4 -vf "subtitles=polish.srt" \            │
│         -c:a copy -crf 23 output.mp4                          │
│                                                                │
│  Option B: Soft subtitle track (toggleable)                    │
│  ffmpeg -i video.mp4 -i polish.srt -c copy -c:s mov_text \    │
│         output.mp4                                             │
│                                                                │
│  Option C: Styled ASS burn-in                                  │
│  → Convert SRT → ASS with pysubs2 for custom font/style       │
│  ffmpeg -i video.mp4 -vf "ass=polish.ass" -c:a copy out.mp4  │
└───────────────────────────────────────────────────────────────┘
```

## Data Flow & File Naming Convention

```
working_dir/
├── <video_id>/
│   ├── raw_video.mp4
│   ├── raw_subs.en.srt       # downloaded subs (optional)
│   ├── transcript.srt        # generated transcript (fallback)
│   ├── polish.srt            # translated subs
│   ├── polish.ass            # styled subs (optional)
│   └── output.mp4            # final video with subs
```

## Key Design Decisions

1. **Chunked Translation**: SRT files for a 1-hour video can be ~40K chars. We chunk by grouping consecutive subtitle entries (~2000-4000 chars) and translate each chunk. Overlap of ~100 chars prevents mid-sentence cuts.

2. **Timestamp Preservation**: The translation step only translates the text content, never the timestamps. The SRT parser/extractor preserves the original timing.

3. **Speaker Labels**: If the source has speaker labels (e.g., "JOURNALIST: ..."), the system prompt instructs the LLM to preserve them.

4. **Language Detection**: Before translation, detect the source language. If the video already has Polish subs, skip translation entirely.

5. **Idempotency**: Each step checks for existing output files. Re-running the pipeline on the same URL skips completed steps.
