# YouTube → Polish Subtitle Pipeline — Research Docs

This folder contains the full research for building a local-only pipeline that downloads YouTube videos, translates subtitles to Polish using local LLMs, and bakes them into the video.

## Documents

| File | Content |
|------|---------|
| `01-overview.md` | Pipeline goals, high-level flow diagram |
| `02-hardware-specs.md` | M4 Max 128GB capabilities, memory budget, inference backends |
| `03-tools-research.md` | Deep dive into yt-dlp, Whisper variants, translation models, ffmpeg |
| `04-pipeline-design.md` | Step-by-step architecture with commands and file layout |
| `05-local-llm-research.md` | Model comparison table, recommendations, system prompts |
| `06-questions-and-next-steps.md` | Open questions + implementation plan |

## One-Page Summary

**Tools chosen**:
- **Download**: `yt-dlp`
- **Transcription fallback**: `mlx-whisper` (Apple native, fastest on M4)
- **Translation**: `Llama 3.3 70B` via Ollama (Q4_K_M, ~42GB, fits in 64GB budget)
- **Burn-in**: `ffmpeg` (hardcoded or soft subs)

**Memory budget**: 64 GB allocated → 42 GB for 70B model + 4 GB for Whisper + overhead = comfortable.

**Time estimate**:
- 1-hour video: ~1 min download + ~10 min transcription (if needed) + ~10 min translation + ~5 min burn = **~30 min total** for hardcoded, **~15 min** if subs already exist.
