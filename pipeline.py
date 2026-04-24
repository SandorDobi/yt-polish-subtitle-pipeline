#!/usr/bin/env python3
"""
YouTube / Local Video → Polish Subtitle Pipeline

Downloads (or uses local) video, gets/transcribes subtitles, translates to Polish
via local LLM (Ollama), and embeds or burns subtitles into the output video.

Usage:
    python pipeline.py --url "https://youtube.com/watch?v=..."
    python pipeline.py --input /path/to/video.mp4
    python pipeline.py --url "..." --burn --target-lang pl
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any, Optional

import requests

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
DEFAULT_MODEL = "llama3.3:70b"
DEFAULT_WHISPER_MODEL = "mlx-community/whisper-large-v3-mlx"
DEFAULT_TARGET_LANG = "pl"
CHUNK_SIZE = 3000          # chars per translation chunk
CHUNK_OVERLAP = 100        # overlap between chunks to avoid mid-sentence cuts

TRANSLATION_PROMPT = """You are a professional subtitle translator.
Translate the following subtitle text to {target_lang_name}.

Rules:
- Preserve the original tone (formal, informal, sarcastic, etc.)
- Keep speaker labels unchanged (e.g., "JOURNALIST:", "MAYOR:")
- Do NOT translate names of people, places, or political parties unless they have established {target_lang_name} equivalents
- Output ONLY the translation, no explanations, no markdown
- Maintain line breaks between subtitle entries
- Use natural, fluent {target_lang_name}

Text to translate:
{text}
"""

LANG_NAMES = {
    "pl": "Polish",
    "en": "English",
    "de": "German",
    "fr": "French",
    "es": "Spanish",
    "it": "Italian",
    "hu": "Hungarian",
    "ru": "Russian",
    "uk": "Ukrainian",
    "cs": "Czech",
    "sk": "Slovak",
    "ro": "Romanian",
}

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def log(msg: str):
    print(f"[pipeline] {msg}", flush=True)


def run(cmd: list[str], cwd: Optional[Path] = None, timeout: Optional[int] = None) -> str:
    """Run a shell command and return stdout."""
    log(f"Running: {' '.join(cmd)}")
    result = subprocess.run(
        cmd,
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    if result.returncode != 0:
        err = result.stderr.strip()
        raise RuntimeError(f"Command failed: {' '.join(cmd)}\n{err}")
    return result.stdout


def ensure_dir(p: Path) -> Path:
    p.mkdir(parents=True, exist_ok=True)
    return p


def format_timestamp(seconds: float) -> str:
    """Convert seconds to SRT timestamp format HH:MM:SS,mmm."""
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    millis = int((seconds - int(seconds)) * 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def segments_to_srt(segments: list[dict[str, Any]], out_path: Path) -> None:
    """Write whisper-style segments to an SRT file."""
    lines = []
    idx = 1
    for seg in segments:
        text = seg["text"].strip()
        if not text:
            continue
        start = format_timestamp(seg["start"])
        end = format_timestamp(seg["end"])
        lines.append(f"{idx}\n{start} --> {end}\n{text}\n")
        idx += 1
    out_path.write_text("\n".join(lines), encoding="utf-8")


# ---------------------------------------------------------------------------
# Step 1: Input acquisition
# ---------------------------------------------------------------------------

def download_video(url: str, out_dir: Path, skip_existing: bool = False) -> tuple[Path, Optional[Path]]:
    """
    Download video and subtitles with yt-dlp.
    Returns (video_path, subtitle_path_or_None).
    """
    log(f"Downloading from: {url}")
    ensure_dir(out_dir)

    # Check if video already exists
    existing_videos = sorted(out_dir.glob("*.mp4")) + sorted(out_dir.glob("*.mkv")) + sorted(out_dir.glob("*.webm"))
    if skip_existing and existing_videos:
        video_path = existing_videos[0]
        log(f"Skipping download, using existing: {video_path.name}")
    else:
        # Step A: Download video only first (avoids 429 on subtitle fetch)
        run([
            "yt-dlp",
            "--output", str(out_dir / "%(title)s.%(ext)s"),
            "--merge-output-format", "mp4",
            url,
        ], timeout=600)

        videos = sorted(out_dir.glob("*.mp4")) + sorted(out_dir.glob("*.mkv")) + sorted(out_dir.glob("*.webm"))
        if not videos:
            raise RuntimeError("No video file found after yt-dlp download")
        video_path = videos[0]

    # Step B: Try to download subtitles separately
    sub_path: Optional[Path] = None
    try:
        run([
            "yt-dlp",
            "--write-subs",
            "--write-auto-subs",
            "--sub-langs", "all",
            "--convert-subs", "srt",
            "--skip-download",
            "--output", str(out_dir / "%(title)s"),
            url,
        ], timeout=120)
    except Exception as e:
        log(f"Subtitle download failed (will transcribe if needed): {e}")

    # Find subtitle file (prefer manual over auto, prefer en)
    subs = sorted(out_dir.glob("*.srt"))
    manual_subs = [s for s in subs if not s.stem.endswith(".auto")]
    auto_subs = [s for s in subs if s.stem.endswith(".auto")]

    # Also look for VTT files and convert them to SRT
    vtt_files = sorted(out_dir.glob("*.vtt"))
    for vtt in vtt_files:
        try:
            import pysubs2
            srt_path_from_vtt = vtt.with_suffix(".srt")
            if not srt_path_from_vtt.exists():
                subs_vtt = pysubs2.load(str(vtt))
                subs_vtt.save(str(srt_path_from_vtt))
                log(f"Converted VTT to SRT: {srt_path_from_vtt.name}")
            # Re-scan after conversion
            if srt_path_from_vtt.exists():
                if not srt_path_from_vtt.stem.endswith(".auto"):
                    manual_subs.append(srt_path_from_vtt)
                else:
                    auto_subs.append(srt_path_from_vtt)
        except Exception as e:
            log(f"Failed to convert VTT {vtt.name}: {e}")

    # Deduplicate
    manual_subs = list(dict.fromkeys(manual_subs))
    auto_subs = list(dict.fromkeys(auto_subs))

    # Prefer English manual subs if multiple exist
    def en_first(paths):
        return sorted(paths, key=lambda p: (0 if ".en" in p.stem.lower() else 1, p.name))

    if manual_subs:
        sub_path = en_first(manual_subs)[0]
        log(f"Found manual subtitle: {sub_path.name}")
    elif auto_subs:
        sub_path = en_first(auto_subs)[0]
        log(f"Found auto subtitle: {sub_path.name}")
    else:
        log("No subtitles found. Will transcribe if needed.")

    return video_path, sub_path


def setup_local_input(video_path: Path, out_dir: Path) -> tuple[Path, Optional[Path]]:
    """Copy/link local video into working dir."""
    ensure_dir(out_dir)
    dest = out_dir / video_path.name
    if not dest.exists():
        shutil.copy2(video_path, dest)
    return dest, None


# ---------------------------------------------------------------------------
# Step 2: Transcription fallback
# ---------------------------------------------------------------------------

def transcribe(video_path: Path, out_dir: Path, model: str = DEFAULT_WHISPER_MODEL) -> Path:
    """Transcribe video audio with mlx-whisper. Returns SRT path."""
    log(f"Transcribing with mlx-whisper ({model})...")
    srt_path = out_dir / "transcript.srt"

    if srt_path.exists():
        log(f"Transcript already exists: {srt_path}")
        return srt_path

    import mlx_whisper

    result = mlx_whisper.transcribe(
        str(video_path),
        path_or_hf_repo=model,
        verbose=False,
        word_timestamps=False,
    )

    segments = result.get("segments", [])
    if not segments:
        raise RuntimeError("mlx-whisper returned no segments")

    segments_to_srt(segments, srt_path)
    log(f"Transcription saved: {srt_path}")
    return srt_path


# ---------------------------------------------------------------------------
# Step 3: Language detection & translation
# ---------------------------------------------------------------------------

def detect_language_from_srt(srt_path: Path) -> str:
    """
    Very naive language detection from first few subtitle lines.
    Returns ISO-639-1 code (e.g., 'en', 'pl').
    """
    try:
        with open(srt_path, "r", encoding="utf-8") as f:
            text = f.read(5000)
    except Exception:
        return "en"

    # Common Polish markers
    polish_words = ["się", "nie", "jest", "tego", "jak", "dla", "ale", "co", "na", "w", "z"]
    text_lower = text.lower()
    polish_score = sum(1 for w in polish_words if w in text_lower)

    # Common English markers
    english_words = ["the", "and", "is", "it", "to", "of", "in", "that", "for", "with"]
    english_score = sum(1 for w in english_words if w in text_lower)

    if polish_score > english_score:
        return "pl"
    return "en"


def translate_chunk(text: str, target_lang: str, model: str) -> str:
    """Send a single chunk to Ollama for translation."""
    target_name = LANG_NAMES.get(target_lang, target_lang)
    prompt = TRANSLATION_PROMPT.format(target_lang_name=target_name, text=text)

    resp = requests.post(
        f"{OLLAMA_URL}/api/generate",
        json={
            "model": model,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": 0.3,
                "num_predict": 4096,
            },
        },
        timeout=300,
    )
    resp.raise_for_status()
    return resp.json()["response"].strip()


def translate_srt(srt_path: Path, out_dir: Path, target_lang: str, model: str) -> Path:
    """Translate an SRT file to target language, preserving timestamps."""
    translated_path = out_dir / f"{target_lang}.srt"
    if translated_path.exists():
        log(f"Translation already exists: {translated_path}")
        return translated_path

    import pysubs2
    subs = pysubs2.load(str(srt_path))

    # Group events into chunks
    chunks = []
    current_events = []
    current_len = 0

    for event in subs:
        text_len = len(event.text)
        if current_len + text_len > CHUNK_SIZE and current_events:
            chunks.append(current_events)
            current_events = [event]
            current_len = text_len
        else:
            current_events.append(event)
            current_len += text_len

    if current_events:
        chunks.append(current_events)

    log(f"Translating {len(subs)} subtitle lines in {len(chunks)} chunks...")

    # Translate each chunk
    translated_events = []
    for i, chunk in enumerate(chunks):
        # Build numbered text for reliable round-trip
        numbered_lines = []
        for idx, ev in enumerate(chunk):
            numbered_lines.append(f"[{idx}] {ev.text}")
        chunk_text = "\n".join(numbered_lines)

        log(f"  Chunk {i+1}/{len(chunks)} ({len(chunk_text)} chars)")
        try:
            translated = translate_chunk(chunk_text, target_lang, model)
        except Exception as e:
            log(f"  ERROR translating chunk {i+1}: {e}")
            # Fallback: keep original text
            translated = chunk_text

        # Parse back
        trans_map = {}
        for line in translated.splitlines():
            line = line.strip()
            m = re.match(r"^\[(\d+)\]\s*(.*)$", line)
            if m:
                trans_map[int(m.group(1))] = m.group(2)

        for idx, ev in enumerate(chunk):
            new_text = trans_map.get(idx, ev.text)
            ev.text = new_text
            translated_events.append(ev)

        if i < len(chunks) - 1:
            time.sleep(0.5)

    # Save translated SRT
    out_subs = pysubs2.SSAFile()
    for ev in translated_events:
        out_subs.append(ev)
    out_subs.save(str(translated_path))
    log(f"Translated subtitles saved: {translated_path}")
    return translated_path


# ---------------------------------------------------------------------------
# Step 4: Subtitle burn / embed
# ---------------------------------------------------------------------------

def burn_subtitles(video_path: Path, srt_path: Path, out_path: Path) -> Path:
    """Hardcode subtitles into video with default white text + dark outline."""
    log(f"Burning subtitles into: {out_path.name}")
    # ffmpeg subtitles filter with styling
    # Using force_style for readability
    style = (
        "FontName=Arial,FontSize=24,PrimaryColour=&H00FFFFFF,"
        "OutlineColour=&H00000000,Outline=2,Shadow=1,"
        "MarginV=30,Alignment=2"
    )
    run([
        "ffmpeg", "-y",
        "-i", str(video_path),
        "-vf", f"subtitles={srt_path}:force_style='{style}'",
        "-c:a", "copy",
        "-crf", "23",
        "-preset", "fast",
        str(out_path),
    ], timeout=1800)
    log(f"Output saved: {out_path}")
    return out_path


def embed_subtitles(video_path: Path, srt_path: Path, out_path: Path) -> Path:
    """Embed subtitles as a toggleable track (soft subs)."""
    log(f"Embedding soft subtitles into: {out_path.name}")
    # For MP4 we use mov_text; for MKV we can copy SRT directly
    if out_path.suffix.lower() == ".mkv":
        sub_codec = "srt"
    else:
        sub_codec = "mov_text"

    run([
        "ffmpeg", "-y",
        "-i", str(video_path),
        "-i", str(srt_path),
        "-c", "copy",
        "-c:s", sub_codec,
        "-metadata:s:s:0", f"language={srt_path.stem}",
        str(out_path),
    ], timeout=1800)
    log(f"Output saved: {out_path}")
    return out_path


# ---------------------------------------------------------------------------
# Main pipeline
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="YouTube/Local Video → Polish Subtitle Pipeline"
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--url", help="YouTube URL to download")
    group.add_argument("--input", type=Path, help="Local video file path")

    parser.add_argument("--target-lang", default=DEFAULT_TARGET_LANG,
                        help="Target language code (default: pl)")
    parser.add_argument("--burn", action="store_true",
                        help="Hardcode (burn) subtitles instead of embedding soft subs")
    parser.add_argument("--output-dir", type=Path, default=Path("./output"),
                        help="Output directory (default: ./output)")
    parser.add_argument("--model", default=DEFAULT_MODEL,
                        help="Ollama model for translation (default: llama3.3:70b)")
    parser.add_argument("--whisper-model", default=DEFAULT_WHISPER_MODEL,
                        help="Whisper model for transcription (default: mlx-community/whisper-large-v3-mlx)")
    parser.add_argument("--keep-intermediate", action="store_true", default=True,
                        help="Keep intermediate files (default: True)")
    parser.add_argument("--skip-download", action="store_true",
                        help="Skip download if files already exist")
    parser.add_argument("--force", action="store_true",
                        help="Overwrite existing outputs")

    args = parser.parse_args()

    # Validate Ollama connectivity
    try:
        r = requests.get(f"{OLLAMA_URL}/api/tags", timeout=5)
        r.raise_for_status()
        models = [m["name"] for m in r.json().get("models", [])]
        if args.model not in models and f"{args.model}:latest" not in models:
            log(f"WARNING: Model {args.model} not found in Ollama. Available: {models}")
            log("Run: ollama pull " + args.model)
            sys.exit(1)
    except requests.RequestException as e:
        log(f"Cannot connect to Ollama at {OLLAMA_URL}: {e}")
        sys.exit(1)

    # Working directory
    if args.url:
        vid_id = str(uuid.uuid4())[:8]
        work_dir = args.output_dir / f"yt_{vid_id}"
    else:
        work_dir = args.output_dir / args.input.stem

    ensure_dir(work_dir)
    log(f"Working directory: {work_dir}")

    # ------------------------------------------------------------------
    # Step 1: Get video + subtitle
    # ------------------------------------------------------------------
    if args.url:
        video_path, sub_path = download_video(args.url, work_dir, skip_existing=args.skip_download)
    else:
        video_path, sub_path = setup_local_input(args.input, work_dir)

    # ------------------------------------------------------------------
    # Step 2: Transcribe if needed
    # ------------------------------------------------------------------
    if sub_path is None:
        sub_path = transcribe(video_path, work_dir, args.whisper_model)

    # ------------------------------------------------------------------
    # Step 3: Detect language & translate
    # ------------------------------------------------------------------
    source_lang = detect_language_from_srt(sub_path)
    log(f"Detected source language: {source_lang}")

    if source_lang == args.target_lang:
        log(f"Source is already {args.target_lang}. Skipping translation.")
        translated_sub = sub_path
    else:
        translated_sub = translate_srt(sub_path, work_dir, args.target_lang, args.model)

    # ------------------------------------------------------------------
    # Step 4: Burn or embed
    # ------------------------------------------------------------------
    suffix = ".burned.mp4" if args.burn else ".subtitled.mp4"
    out_path = work_dir / (video_path.stem + suffix)

    if out_path.exists() and not args.force:
        log(f"Output already exists: {out_path}")
    else:
        if args.burn:
            burn_subtitles(video_path, translated_sub, out_path)
        else:
            embed_subtitles(video_path, translated_sub, out_path)

    log("=" * 50)
    log("Pipeline complete!")
    log(f"Output: {out_path}")
    log(f"Subtitles: {translated_sub}")
    if not args.keep_intermediate:
        # Optional cleanup
        for f in work_dir.glob("*"):
            if f not in (video_path, translated_sub, out_path, sub_path):
                f.unlink()


if __name__ == "__main__":
    main()
