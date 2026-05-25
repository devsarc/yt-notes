# yt-notes Claude Plugin

Claude Code plugin that turns YouTube URLs and local video files into structured Markdown study notes with embedded frames and GIFs.

## Commands

```bash
# Install Python deps (inside venv)
pip install -r requirements.txt
pip install -r requirements-dev.txt

# Run all tests
pytest tests/

# Run a single test file
pytest tests/test_download.py -v

# Health check (checks system deps, Python imports, CLIP model, config)
python scripts/health_check.py

# Full setup (installs everything missing — run once in a fresh env)
python scripts/setup.py --full

# End-to-end: process a YouTube video
python scripts/transcribe.py --video-id <id> --language english --whisper-model distil-large-v3 --device cpu
python scripts/download.py "https://www.youtube.com/watch?v=<id>"
```

## Architecture

```
.claude-plugin/plugin.json   # Plugin manifest
.claude-plugin/marketplace.json  # Marketplace catalog (enables /plugin marketplace add)
skills/yt-notes/SKILL.md     # Orchestration skill (the brain of the pipeline)
scripts/                     # One Python script per pipeline stage
  health_check.py            # Checks all deps; outputs JSON {ok, missing[]}
  setup.py                   # Staged installer; called by skill on first run
  download.py                # yt-dlp wrapper; downloads video + extracts audio (--note-dir)
  transcribe.py              # faster-whisper + YouTube captions fallback (--note-dir)
  detect_scenes.py           # PySceneDetect scene boundary detection
  extract_frames.py          # Extracts one frame per scene into assets/
  clip_score.py              # CLIP relevance + diversity scoring; writes frames_metadata.json
  detect_motion.py           # Finds motion-heavy scenes for GIF candidates
  make_gif.py                # Creates GIFs from motion candidates
  utils.py                   # Shared helpers (out/err JSON emitters, config loader)
config/yt-notes.config.yaml  # Factory defaults — DO NOT edit
tests/                       # pytest unit tests, one per script
```

## Output Structure

Each processed video produces a self-contained folder:
```
~/yt-notes/<YYYY-MM-DD-title>/
  <YYYY-MM-DD-title>.md    ← the note
  transcript.srt           ← full transcript
  video.mp4                ← source video
  audio.m4a                ← extracted audio track
  assets/
    frame_*.jpg            ← CLIP-scored frames
    frames_metadata.json   ← per-frame classification, relevance, keep/drop reason
```

## Environment

Data dir is resolved at runtime by `utils._resolve_yt_notes_dir()` in this priority order:
1. `$YT_NOTES_DATA_DIR` env var — explicit override, useful if the user has a custom Claude dir name
2. `$CLAUDE_PLUGIN_ROOT` (set by Claude Code) — walks up 4 levels to `<claude-dir>/yt-notes/`
3. Fallback: `~/.claude/yt-notes/`

Within that dir:
- `config.yaml` — user config (copied from factory defaults on first run)
- `models/ViT-B-32.pt` — CLIP model (~340 MB, downloaded once)
- `cache/<video_id>/` — transcript SRT/JSON (and optionally raw video)

## Gotchas

- **Never edit `config/yt-notes.config.yaml`** — it is the factory reset source. User config is `~/.claude/yt-notes/config.yaml`.
- `health_check.py` exits with code 1 when deps are missing — the skill reads its JSON stdout regardless.
- `setup.py --full` installs ffmpeg via `winget` on Windows; requires winget to be available.
- CLIP model download (~340 MB) happens only on first `setup.py` run that detects the model missing.
- All scripts emit a single JSON line to stdout and use stderr for human-readable progress.
- Tests mock external calls (yt-dlp, ffmpeg, torch) — they do not require real downloads or GPU.

## Testing

```bash
# Activate venv first, then:
pytest tests/ -v

# Run with coverage
pytest tests/ --cov=scripts --cov-report=term-missing
```
