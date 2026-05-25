# yt-notes Plugin — Design Spec

**Date:** 2026-05-24  
**Status:** Approved for implementation  
**Project:** `yt-notes`

---

## Overview

`yt-notes` is a Claude Code plugin that turns YouTube URLs and local video files into structured Markdown study notes with embedded images, GIFs, and timestamp references. It is fully self-contained — no external auth, no signup, no persistent server. All heavy processing runs locally; Claude handles intelligence and synthesis.

---

## 1. Plugin Architecture

### Approach: Script Pipeline + Skill Playbook

- **Python scripts** handle all deterministic heavy work. Each script does one job, takes CLI args, returns JSON to stdout.
- **Skill** gives Claude a complete orchestration playbook — how to run scripts, read their output, make mid-pipeline decisions, and generate Markdown.
- **Command** exposes the `/yt-notes` slash command entry point.
- **Claude** is the runtime orchestrator — reads JSON, decides frame analysis strategy, runs vision on pre-selected frames, writes final Markdown.
- **No MCP server.** Claude's native bash tool is the bridge to scripts.

### Plugin Directory Structure

```
yt-notes/
├── .claude-plugin/
│   └── plugin.json
├── commands/
│   └── yt-notes.md             # /yt-notes slash command
├── skills/
│   └── yt-notes/
│       └── SKILL.md            # Conversational trigger + full orchestration playbook
├── scripts/
│   ├── health_check.py         # Runs every invocation — fast (<2s)
│   ├── setup.py                # Staged installer for deps + models
│   ├── download.py             # yt-dlp wrapper (YouTube URL only — local files skip this)
│   ├── transcribe.py           # youtube-transcript-api → faster-whisper fallback
│   ├── detect_scenes.py        # PySceneDetect AdaptiveDetector
│   ├── extract_frames.py       # ffmpeg, one frame per scene boundary
│   ├── clip_score.py           # CLIP — relevance scoring + frame type classification
│   ├── detect_motion.py        # ffmpeg pixel diff — GIF candidate detection
│   └── make_gif.py             # ffmpeg GIF creation with duration cap
├── config/
│   └── yt-notes.config.yaml    # Factory defaults (never overwritten by updates)
└── requirements.txt            # Python dependency list for setup.py
```

### User Data (outside plugin, never touched by updates)

```
~/.yt-notes/
├── config.yaml                 # User config (copied from factory defaults on first run)
├── models/                     # CLIP (~340MB), distil-whisper (~1.5GB, lazy)
└── cache/                      # Per-video cache (transcript, frames, video)
    └── <video_id>/
        ├── transcript.srt
        ├── transcript.json
        └── frames/
```

---

## 2. Plugin Manifest

**`.claude-plugin/plugin.json`**

```json
{
  "name": "yt-notes",
  "version": "1.0.0",
  "description": "Turn YouTube videos and local video files into structured Markdown study notes with embedded images, GIFs, and timestamps",
  "author": {
    "name": "your-handle"
  },
  "license": "MIT",
  "keywords": ["youtube", "notes", "markdown", "study", "video", "obsidian"]
}
```

Components auto-discovered from `commands/` and `skills/` directories per plugin-dev spec. No hooks used — conversational triggering is handled by the skill, not a hook event.

---

## 3. Config Schema

**`~/.yt-notes/config.yaml`** (pre-filled factory defaults shown)

```yaml
# yt-notes configuration
# All settings are defaults — override per-run with flags or conversationally

output:
  folder: ~/notes/yt-notes
  assets_subfolder: assets
  filename_template: "{date}-{title}"   # {date} {title} {video_id} {channel}
  obsidian_frontmatter: true
  obsidian_wikilinks: false             # false = portable ![]() links

pipeline:
  transcript: true                      # always on — foundation of all notes
  frames: true                          # PySceneDetect → frame extraction
  vision_analysis: true                 # Claude analyzes + describes pre-selected frames
                                        # false = frames still embedded as images, not described
  gifs: true                            # auto-detect motion segments → GIFs
  read_frame_text: true                 # instruct Claude to actively transcribe text visible
                                        # in frames (code, slides, terminal) — only applies
                                        # when vision_analysis is also true

models:
  device: auto                          # auto | cpu | cuda | mps
  whisper_model: distil-large-v3        # distil-large-v3 | large-v3 | medium | small
  clip_model: openai/clip-vit-base-patch32
  cache_dir: ~/.yt-notes/models

cache:
  transcript: true
  frames: false
  video: false
  cache_dir: ~/.yt-notes/cache

frame_selection:
  max_frames_to_claude: 20             # hard cap — CLIP picks best N by relevance
  min_relevance_score: 0.25            # CLIP threshold — below this, frame skipped
  skip_types:                          # frame types dropped before Claude sees them
    - talking_head
    - black_frame
    - duplicate

gif:
  max_duration_seconds: 8              # clips longer → static frame used instead
  fps: 10
  width: 640
  quality: medium                      # low | medium | high

notes:
  language: english
  tone: technical                      # technical | academic | casual
  detail: concise                      # concise | standard | comprehensive
  code_first: true                     # lead with code/commands before explanation
  include_timestamps: true
  timestamp_link: true                 # timestamps → clickable YouTube links
  tags: []

  sections:
    - name: Summary
      instruction: "3-5 sentence overview of what this video covers and why it matters. Written last, after full content is processed."
    - name: Prerequisites
      instruction: "What the viewer needs to know before watching. Skip section entirely if none."
    - name: Core Concepts
      instruction: "Key ideas explained concisely. Each with a [HH:MM:SS] timestamp reference."
    - name: Code & Commands
      instruction: "All code snippets, commands, configs from the video. Fenced blocks with language tags."
    - name: Key Visuals
      instruction: "Embedded frames and GIFs with a one-line caption each."
    - name: Gotchas & Tradeoffs
      instruction: "Non-obvious pitfalls, edge cases, warnings the speaker mentioned."
    - name: Open Questions
      instruction: "Gaps left unexplained, follow-up topics worth exploring. Written last."

# Natural language user profile — Claude reads this as a soft system instruction.
# Handles everything a rigid config key cannot. Overrides nothing; augments tone/style.
# Edit the text below to describe YOUR preferences. The examples shown are just a starting
# point — replace or extend them freely in plain English.
user:
  profile: |
    Write for an advanced CS grad — skip fundamentals, assume Python/ML familiarity.
    Use bullets over paragraphs wherever possible.
    Bold the most important terms in each section.
    Keep notes skimmable — one page max unless the video is genuinely dense.
    Prefer concrete examples and analogies over abstract explanation.

presets:
  fast:
    pipeline: {frames: false, vision_analysis: false, gifs: false}
    notes: {detail: concise}
  deep:
    pipeline: {frames: true, vision_analysis: true, gifs: true}
    notes: {detail: comprehensive}
```

### Config Resolution Priority (strict order)

1. Load `~/.yt-notes/config.yaml` → base config
2. Apply named preset if `--profile <name>` specified
3. Apply explicit CLI flags (`--no-frames`, `--tone casual`, `--output ~/path`)
4. Scan conversation message for natural overrides:
   - "keep it short" → `notes.detail: concise`
   - "skip the code section" → remove Code & Commands from sections list
   - "no screenshots" → `pipeline.frames: false`
   - "just the summary" → `sections: [Summary]`
   - "explain simply" → appended to `user.profile`
5. Print resolved config one-liner before starting: `Running: deep | frames ✓ | gifs ✓ | vision ✓ | tone: technical`

---

## 4. HuggingFace / Local Model Layer

Three tools. Each has a job Claude cannot do without paying the token cost first.

| Tool | Model | Size | Device | Job |
|---|---|---|---|---|
| faster-whisper | distil-large-v3 | 756MB | CPU int8 / CUDA float16 | Transcription when no YouTube captions |
| faster-whisper (multilingual fallback) | large-v3 | 1.55GB | CPU int8 / CUDA float16 | Non-English content |
| CLIP | clip-vit-base-patch32 | 340MB | CPU / CUDA | Frame relevance score + type classification (one pass) |
| PySceneDetect | AdaptiveDetector | N/A | CPU | Scene boundary detection |

**CLIP does two things in one pass per frame:**
1. Cosine similarity vs nearest transcript segment text → relevance score (0.0–1.0)
2. Zero-shot classification via text prompts (`"presentation slide"`, `"code editor"`, `"terminal output"`, `"architecture diagram"`, `"speaker face"`) → frame type

Both outputs feed Claude as compact JSON metadata. Claude never re-derives classification — it acts on CLIP's labels.

**Why CLIP not Claude for pre-selection:**
- 60 candidate frames × ~1,568 vision tokens = ~94,000 tokens burned on bookkeeping
- CLIP: 0 tokens, 3–6s CPU, 0.3s GPU
- Without CLIP, half the session context window is gone before synthesis starts

**Everything else Claude handles directly:** OCR on frames, section segmentation, frame description, GIF captioning, Markdown synthesis.

---

## 5. Pipeline Flow

```
/yt-notes <input> [flags]
         │
         ▼
┌─────────────────────┐
│   health_check.py   │  Verify: ffmpeg, yt-dlp, Python deps, CLIP model, Whisper model
│                     │  Missing anything → run setup.py for that item → confirm → proceed
└────────┬────────────┘
         │
         ▼
┌─────────────────────┐
│  Config Resolution  │  Merge: config.yaml + preset + flags + conversational overrides
│     (Claude)        │  Print resolved one-liner. Ask user to confirm any ambiguity.
└────────┬────────────┘
         │
         ▼
┌─────────────────────┐
│   transcribe.py     │  1. Try youtube-transcript-api (instant, no download)
│                     │  2. Fallback: yt-dlp audio extract → distil-whisper
│                     │  Output: transcript.srt + transcript.json
│                     │  Cache: if cache.transcript=true, skip if exists
└────────┬────────────┘
         │
    pipeline.frames?
    ┌────┴────┐
   YES       NO ──────────────────────────────────┐
    │                                             │
    │  local file input?                          │
    ├────┐                                        │
   NO  YES → skip download.py                    │
    │    │                                        │
    ▼    ▼                                        │
┌─────────────────────┐                           │
│    download.py      │  YouTube URL only         │
│                     │  yt-dlp 720p max          │
│                     │  Cache: if cache.video    │
│                     │  Deleted after GIF step   │
│                     │  if cache.video=false     │
└────────┬────────────┘                           │
         │                                        │
         ▼                                        │
┌─────────────────────┐                           │
│  detect_scenes.py   │  PySceneDetect             │
│                     │  AdaptiveDetector          │
│                     │  Output: scenes.json       │
└────────┬────────────┘                           │
         │                                        │
         ▼                                        │
┌─────────────────────┐                           │
│  extract_frames.py  │  ffmpeg, 1 frame/scene    │
│                     │  Output: assets/frame_N.jpg│
└────────┬────────────┘                           │
         │                                        │
         ▼                                        │
┌─────────────────────┐                           │
│   clip_score.py     │  One embedding pass/frame │
│                     │  Output per frame:         │
│                     │    type: slide|code|...    │
│                     │    relevance: 0.0-1.0      │
│                     │    keep: true|false        │
└────────┬────────────┘                           │
         │                                        │
    pipeline.gifs?                                │
    ┌────┴────┐                                   │
   YES       NO                                   │
    │                                             │
    ▼                                             │
┌─────────────────────┐                           │
│  detect_motion.py   │  ffmpeg pixel diff        │
│                     │  Output: gif_candidates   │
└────────┬────────────┘                           │
         │                                        │
         ▼                                        │
┌─────────────────────┐                           │
│    make_gif.py      │  ffmpeg GIF creation      │
│                     │  Clips > max_duration      │
│                     │  → static frame instead   │
└────────┬────────────┘                           │
         │                                        │
         └──────────────────┬─────────────────────┘
                            │
                            ▼
              ┌─────────────────────────────┐
              │      CHUNKED SYNTHESIS      │
              │          (Claude)           │
              └─────────────────────────────┘
```

### Chunked Synthesis Detail

Scenes are **grouped** into synthesis chunks — not one chunk per scene. Claude groups consecutive scenes that share a coherent topic (typically 5–10 scenes per chunk), producing 3–8 chunks for a 1-hour video regardless of how many scenes PySceneDetect detected. Grouping is decided by Claude based on transcript content, not by fixed time windows.

**Pre-synthesis:** Write YAML frontmatter + placeholder section headers to file immediately — user can open the file and watch it populate.

**Per chunk:**
- Inform user: `"Writing notes for 00:14:30 – 00:31:20 (Core Concepts)..."`
- Input to Claude: transcript segments + assigned frames (kept=true only) + frame metadata (type, relevance) + user profile + section instructions
- Output: Markdown streamed directly to .md file
- Assets appended as they are referenced

**Final pass (after all chunks):**
- Write Summary section (requires full-video awareness)
- Write Open Questions section (same)
- Print final path + asset count

### Script Output Contract

Every script outputs a single JSON object to stdout. Claude reads and decides next step.

```json
// clip_score.py example output
{
  "frames": [
    {
      "path": "assets/frame_003.jpg",
      "timestamp_ms": 184000,
      "type": "code_editor",
      "relevance": 0.82,
      "keep": true,
      "nearest_transcript_segment": "now let's look at the actual implementation"
    },
    {
      "path": "assets/frame_007.jpg",
      "timestamp_ms": 312000,
      "type": "talking_head",
      "relevance": 0.18,
      "keep": false,
      "reason": "skip_type:talking_head"
    }
  ],
  "kept": 14,
  "dropped": 31,
  "gif_candidates": [{"start_ms": 420000, "end_ms": 426000}]
}
```

### Context Window Budget (1-hour video estimate)

```
Resolved config              ~500 tokens
Full transcript (SRT)        ~8,000 tokens
scenes.json                  ~2,000 tokens
clip_score output            ~1,500 tokens
Per-chunk synthesis          ~3,000 tokens active at a time
─────────────────────────────────────────
Peak active context          ~15,000 tokens
```

Well within 200K limit. Chunking ensures full video content is never in context simultaneously.

---

## 6. Skill Playbook Design

### Trigger Conditions (SKILL.md)

**Conversational trigger — detected patterns:**
- Bare YouTube URL or playlist URL in message
- Local file path ending in `.mp4`, `.mkv`, `.mov`
- Natural language: "take notes on this", "summarize this video", "process this lecture" + URL/path

**On conversational trigger:** Do NOT silently start. Confirm intent first:
```
Detected: https://youtube.com/watch?v=abc123

Using your default config (deep mode, technical tone, all sections).
This video is 1h 23m — chunked output, first section in ~30s.
frames + vision analysis on.

Start? Or any quick overrides first?
```

**Slash command trigger:** Start immediately, no confirmation.

### Orchestration Decision Points

```
On health check failure:
  Show exactly what is missing
  Ask user to confirm before installing
  Re-run after install, proceed only on clean pass

On transcript extraction:
  If fallback_used=true: "No captions found — transcribed via Whisper"
  If error: surface error, suggest checking if video is private or geo-blocked

On CLIP scores:
  If kept < 3: warn user, notes will be mostly text-based
  If kept > max_frames_to_claude: take top N by relevance, inform user

On GIF detection:
  If segment > max_duration_seconds: use middle frame as static image
  Caption: "[Motion sequence — see video at HH:MM:SS]"

On chunked synthesis:
  Pre-write frontmatter + placeholder headers immediately
  Tell user which time range is being processed for each chunk
  Stream output to .md file as it generates
  Summary and Open Questions written last (require full-video context)
```

### Progress Output Pattern

Stage count is dynamic — shown as `[N/TOTAL]` where TOTAL reflects only the enabled pipeline stages for this run. Example for deep mode (all stages on):

```
yt-notes starting — deep mode | frames ✓ | gifs ✓ | vision ✓

[1/6] Health check ✓
[2/6] Transcript extracted — 847 segments, 1h 23m (youtube captions)
[3/6] Video downloaded — 720p, 284MB
[4/6] Scene detection — 61 scenes detected, grouped into 7 synthesis chunks
[5/6] CLIP scoring — 18 frames kept, 43 dropped (22 talking-head, 21 below threshold)
      3 GIF candidates detected → making clips
[6/6] Synthesis starting — ~/notes/yt-notes/2026-05-24-title.md is open now

Writing: 00:00:00 – 00:14:20 (Core Concepts — Introduction)... ✓
Writing: 00:14:20 – 00:31:05 (Core Concepts — Architecture)... ✓
Writing: 00:31:05 – 00:48:40 (Code & Commands)...              ✓
Writing: 00:48:40 – 01:05:15 (Gotchas & Tradeoffs)...          ✓
Writing: 01:05:15 – 01:23:00 (Deep Dive — Optimization)...     ✓
Finalizing Summary + Open Questions...                          ✓

Done. 1 file, 18 images, 3 GIFs → ~/notes/yt-notes/2026-05-24-title/
```

---

## 7. Setup & Health Check Design

### health_check.py (runs every invocation, <2s)

Checks presence only — no model loading, no network calls.

```python
checks = [
    ("ffmpeg",         which("ffmpeg")),
    ("yt-dlp",         which("yt-dlp")),
    ("python-deps",    check_imports(["faster_whisper", "scenedetect", "clip", "torch", "yt_dlp"])),
    ("clip-model",     path_exists("~/.yt-notes/models/clip-vit-base-patch32")),
    ("whisper-model",  path_exists("~/.yt-notes/models/distil-large-v3")),  # skipped if lazy not yet needed
    ("user-config",    path_exists("~/.yt-notes/config.yaml")),
]
# Output: {"ok": true} or {"ok": false, "missing": [...]}
```

Whisper model check is skipped until first caption-less video — lazy download.

### requirements.txt

```
faster-whisper>=1.0.0
scenedetect[opencv]>=0.6.0
openai-clip>=1.0.1
torch>=2.0.0
pillow>=10.0.0
yt-dlp>=2024.1.0
huggingface-hub>=0.20.0
pyyaml>=6.0
```

### Cross-Platform Path Handling

All scripts resolve user home directory via Python's `Path.home()` — works correctly on Windows (`C:\Users\username`), macOS, and Linux without special handling. Scripts never hardcode `~` directly in shell contexts; always expand via Python before passing to subprocesses.

### setup.py (staged, only installs what's missing)

```
Stage 1 — System dependencies
  ffmpeg:  macOS → brew | Linux → apt/dnf | Windows → winget install ffmpeg
  yt-dlp:  pip install yt-dlp

Stage 2 — Python packages
  pip install -r requirements.txt

Stage 3 — GPU detection
  CUDA available?     → device: cuda
  Apple Silicon?      → device: mps
  Fallback            → device: cpu
  Write detected device to ~/.yt-notes/config.yaml

Stage 4 — Model downloads
  CLIP (340MB)        → huggingface_hub, no auth, progress bar
  distil-whisper      → lazy: only on first caption-less video, 1.5GB

Stage 5 — User config init
  ~/.yt-notes/config.yaml missing?
    → copy factory defaults → ~/.yt-notes/config.yaml
    Never overwrite existing user config
```

### GPU-Adaptive Model Loading

```python
DEVICE_PROFILES = {
    "cuda": {"device": "cuda", "compute_type": "float16"},
    "mps":  {"device": "mps",  "compute_type": "float32"},
    "cpu":  {"device": "cpu",  "compute_type": "int8"},
}
profile = DEVICE_PROFILES[resolved_config["models"]["device"]]
model = WhisperModel("distil-large-v3", **profile)
```

### Update Behavior

| Path | On Update |
|---|---|
| `.claude-plugin/`, `commands/`, `skills/`, `scripts/`, `config/` | Overwritten |
| `~/.yt-notes/config.yaml` | **Never touched** |
| `~/.yt-notes/models/` | **Never touched** |
| `~/.yt-notes/cache/` | **Never touched** |

New `requirements.txt` deps installed automatically on next health check.

---

## 8. Commands Design

### `/yt-notes` (commands/yt-notes.md)

Primary entry point. Accepts:

```
/yt-notes <url>
/yt-notes <local-file-path>
/yt-notes <url> --profile fast
/yt-notes <url> --profile deep
/yt-notes <url> --no-frames
/yt-notes <url> --no-gifs
/yt-notes <url> --tone casual
/yt-notes <url> --detail comprehensive
/yt-notes <url> --output ~/Desktop
/yt-notes <url> --sections "Summary,Code & Commands,Gotchas"
/yt-notes --config show
/yt-notes --config set <key> <value>
/yt-notes --config reset
/yt-notes --setup
```

Config subcommands handled by the skill playbook — no separate command file needed.

---

## 9. Output Format

### Final Note Structure (example)

```markdown
---
title: "Understanding Transformers — Andrej Karpathy"
source: "https://youtube.com/watch?v=..."
channel: "Andrej Karpathy"
date: 2026-05-24
duration: "1:23:45"
tags: [video-notes, transformers, ml, attention]
---

## Summary
...

## Prerequisites
...

## Core Concepts
- **Attention mechanism** [00:04:30] — ...
- **Multi-head attention** [00:18:12] — ...

![Attention diagram](assets/frame_003.jpg)
*Self-attention weights across tokens — each row shows which positions attend to which*

## Code & Commands
```python
# Scaled dot-product attention
def attention(Q, K, V):
    scores = Q @ K.T / math.sqrt(d_k)
    return softmax(scores) @ V
```

## Key Visuals

![Training loop](assets/clip_001.gif)
*[00:31:20] Loss curve during training — notice the sharp drop after warmup*

## Gotchas & Tradeoffs
...

## Open Questions
...
```

### Asset Folder Convention

```
~/notes/yt-notes/
├── 2026-05-24-understanding-transformers.md
└── 2026-05-24-understanding-transformers/    ← same name as .md file
    ├── frame_003.jpg
    ├── frame_011.jpg
    └── clip_001.gif
```

Obsidian auto-discovers attachments in the same-name subfolder when configured to "Same folder as current file."

---

## 10. Input Handling

### YouTube URL
- Standard: `https://youtube.com/watch?v=ID`
- Shortened: `https://youtu.be/ID`
- With timestamp: `https://youtube.com/watch?v=ID&t=240` (ignored for processing, preserved in frontmatter)
- Playlist: `https://youtube.com/playlist?list=ID` → yt-dlp extracts all video IDs, each processed sequentially through the full pipeline. One `.md` file and one `assets/` folder per video. Claude informs user of total video count and current position (`Video 3/12: Title...`) before processing each.

### Local Video File
- Accepted: `.mp4`, `.mkv`, `.mov`
- No download step — skip directly to scene detection
- Transcript: Whisper only (no YouTube captions available)
- Frontmatter `source:` set to absolute local path

---

## 11. Constraints & Non-Negotiables

1. **Zero external auth beyond Claude** — no HF tokens, no API keys, no signups
2. **No persistent server process** — plugin is stateless between runs
3. **User config never overwritten by updates**
4. **Whisper is lazy-downloaded** — users who only watch captioned videos never download 1.5GB
5. **All Claude calls go through user's own Claude Code session** — no separate API billing
6. **GPU is opt-in** — `device: cpu` is always a valid, fully-functional config
