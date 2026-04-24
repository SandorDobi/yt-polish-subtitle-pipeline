# Implementation Notes

## Files Created

| File | Purpose |
|------|---------|
| `pipeline.py` | Main CLI script — the entire pipeline |
| `requirements.txt` | Python dependencies |
| `venv/` | Python virtual environment (not committed) |

## Quick Start

```bash
# 1. Activate the virtual environment
source venv/bin/activate

# 2. Download from YouTube → Polish soft subs
python pipeline.py --url "https://youtube.com/watch?v=VIDEO_ID"

# 3. Local video → Polish soft subs
python pipeline.py --input /path/to/video.mp4

# 4. Hardcoded (burned-in) subtitles
python pipeline.py --url "..." --burn

# 5. Different target language
python pipeline.py --url "..." --target-lang de
```

## CLI Arguments

| Flag | Default | Description |
|------|---------|-------------|
| `--url` | — | YouTube URL to download (mutually exclusive with `--input`) |
| `--input` | — | Local video file path |
| `--target-lang` | `pl` | Target language ISO code |
| `--burn` | False | Hardcode subtitles instead of embedding soft track |
| `--output-dir` | `./output` | Working/output directory |
| `--model` | `llama3.3:70b` | Ollama model for translation |
| `--whisper-model` | `large-v3` | mlx-whisper model for transcription |
| `--force` | False | Overwrite existing outputs |

## Pipeline Steps (in code)

1. **Validate Ollama** — checks `OLLAMA_URL` (default `localhost:11434`) and verifies model availability
2. **Acquire video** — either `yt-dlp` download or copy local file into working directory
3. **Acquire subtitles** — download via yt-dlp (manual preferred over auto-generated); if none found, look for existing VTT files and convert them to SRT with pysubs2; if still none, run `mlx-whisper` transcription via its Python API (avoiding a subprocess cwd bug)
4. **Language detection** — naive keyword-based detector on first 5000 chars of SRT
5. **Translation** — chunk SRT into ~3000 char blocks, send to Ollama with structured prompt, parse numbered response back into SRT events
6. **Delivery** — `ffmpeg` either burns hardcoded subs with styled ASS-like formatting (white text, dark outline, bottom) or embeds soft `mov_text` track

## Working Directory Layout

```
output/
├── yt_a1b2c3d4/          # random ID for URL downloads
│   ├── video_title.mp4
│   ├── video_title.en.srt    # downloaded English subs (kept)
│   ├── transcript.srt        # generated transcript (if no subs)
│   ├── pl.srt                # translated Polish subs
│   └── video_title.subtitled.mp4   # final output (soft)
└── video_stem/            # for local input
    └── ...
```

## Design Decisions

### Chunked Translation with Numbered Markers
Instead of sending the entire SRT file to the LLM (which would exceed context or lose timestamp alignment), the script:
1. Groups subtitle events into ~3000-character chunks
2. Numbers each line `[0] text`, `[1] text`...
3. Sends to Ollama with explicit instruction to preserve numbering
4. Parses numbered output back into original event objects, preserving timestamps

This avoids regex-based timestamp extraction from raw LLM output and makes parsing robust.

### Naive Language Detection
A simple keyword-frequency heuristic is used instead of pulling in `langdetect` or `fasttext` libraries. For subtitle text this is usually sufficient (Polish has very distinct common words like "się", "nie", "jest"). If it misdetects, the user can force translation by removing the generated `pl.srt` and re-running.

### mlx-whisper as Transcription Backend
`mlx-whisper` is the fastest Whisper implementation on Apple Silicon because it compiles to Metal Performance Shaders and can use the Neural Engine. On M4 Max, large-v3 transcription of a 1-hour video takes roughly 10–15 minutes.

### Temperature 0.3 for Translation
Lower temperature makes the LLM more deterministic and less likely to add explanatory text or deviate from the source meaning. The prompt explicitly requests "Output ONLY the translation, no explanations."

## Known Limitations

1. **Language detection** is heuristic — may fail on very short or mixed-language subtitles.
2. **Whisper model download** — first run of `mlx-whisper` downloads the model from HuggingFace (~1.5 GB for large-v3). The `transcribe()` function now calls the Python API directly instead of shelling out, avoiding a `cwd`-related ffmpeg audio-loading bug.
3. **Ollama must be running** — the script assumes `ollama serve` is active. Start it with:
   ```bash
   OLLAMA_FLASH_ATTENTION=1 OLLAMA_KV_CACHE_TYPE=q8_0 ollama serve
   ```
4. **ffmpeg burn-in** uses software encoding (`libx264`). For very large videos this is slow. Hardware encoding via `h264_videotoolbox` could be added as a flag.
5. **No progress bars** — current implementation logs chunk-by-chunk but does not show percentage during long translation or ffmpeg operations.
6. **VTT subtitles** are auto-converted to SRT if found in the working directory, but yt-dlp subtitle downloads may still fail with HTTP 429 on some videos.

## Future Enhancements

- Add `--hw-encode` flag for VideoToolbox hardware encoding
- Add `--list-subs-only` to preview available subtitle languages before download
- Add `--style-json` for custom ASS subtitle styling (font, color, position)
- Add batch mode: `--batch urls.txt` for processing multiple videos
- Add whisper.cpp fallback if mlx-whisper is unavailable
- Integrate `langdetect` for more robust language identification
