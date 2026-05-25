---
name: yt-notes
description: Orchestrates the full yt-notes pipeline when a YouTube URL or video file is detected in conversation, or when /yt-notes is invoked. Handles config resolution, script execution, CLIP-based frame selection, chunked synthesis, and Markdown output.
version: 1.0.0
---

# yt-notes Orchestration Skill

Activate when:
- A YouTube URL appears in the conversation (youtube.com, youtu.be)
- A local file path ending in .mp4, .mkv, or .mov appears
- Natural language like "take notes on this", "summarize this video", "process this lecture" appears with a URL or path
- `/yt-notes` is invoked

---

## Step 0: Detect Input & Confirm (conversational trigger only)

On conversational trigger, confirm before starting:

```
Detected: <url-or-path>

Using your default config (<mode>, <tone> tone, <N> sections).
<duration-note if long video>

Start? Or any quick overrides first?
```

On `/yt-notes` slash command: skip confirmation, start immediately.

### Step 0b: Playlist Detection

If the input URL is a playlist (contains `list=` without `v=`, or path starts with `/playlist`):

```bash
$PYTHON "$CLAUDE_PLUGIN_ROOT/scripts/download.py" "<url>" --cache-video
```

Read `entries` from the output. Inform user:
```
Playlist detected — <N> videos. Processing sequentially...
```

For each video, repeat Steps 3–7, prefixing all status messages with `Video <M>/<N>: <title>...`. Create one note file per video.

---

## Step 1: Health Check

First, determine the Python executable to use for all subsequent script invocations:

- **Windows**: check if `$CLAUDE_PLUGIN_ROOT/.venv/Scripts/python.exe` exists → use it; otherwise fall back to `python`
- **macOS / Linux**: check if `$CLAUDE_PLUGIN_ROOT/.venv/bin/python` exists → use it; otherwise fall back to `python`

Store this as `PYTHON` and use it for every `python` call below.

Run:
```bash
$PYTHON "$CLAUDE_PLUGIN_ROOT/scripts/health_check.py"
```

Read JSON output.

If `ok: false`:
- Show user exactly what is missing
- Ask: "I need to install the following before proceeding: [list]. OK to install?"
- On approval, run (always with system `python` so the venv can be created from scratch):
  ```bash
  python "$CLAUDE_PLUGIN_ROOT/scripts/setup.py" --missing '<missing-json>'
  ```
- Re-detect `PYTHON` (the venv now exists after setup installs python deps)
- Re-run health_check.py with the updated `$PYTHON` — proceed only on `ok: true`

---

## Step 2: Resolve Config

Load the user config (path resolved by the plugin: `$CLAUDE_HOME/yt-notes/config.yaml`, or `~/.claude/yt-notes/config.yaml` by default). Apply in strict priority order:

1. Base config from the resolved user config path
2. Preset (`--profile fast` or `--profile deep`) — merge preset keys over base
3. Explicit CLI flags (`--no-frames` → `pipeline.frames: false`, `--tone casual` → `notes.tone: casual`, etc.)
4. Conversational overrides detected from message:
   - "keep it short" / "quick summary" → `notes.detail: concise`
   - "skip the code section" → remove "Code & Commands" from sections
   - "no screenshots" / "no images" → `pipeline.frames: false`
   - "just the summary" → `sections: [Summary only]`
   - "explain simply" / "for beginners" → append "Explain concepts simply, assume no prior knowledge." to `user.profile`
   - "comprehensive" / "detailed" → `notes.detail: comprehensive`

Print resolved config one-liner:
```
Running: <mode> | frames <✓/✗> | gifs <✓/✗> | vision <✓/✗> | tone: <tone> | sections: <N>
```

---

## Step 3: Transcribe

Determine if input is a YouTube URL or local file.

**For YouTube URL**, extract video ID. First attempt to get YouTube captions (fast, no download needed):
```bash
$PYTHON "$CLAUDE_PLUGIN_ROOT/scripts/transcribe.py" \
  --video-id "<video_id>" \
  --language "<config.notes.language>" \
  --whisper-model "<config.models.whisper_model>" \
  --device "<resolved_device>" \
  --note-dir "<note_folder>" \
  [--cache-transcript if config.cache.transcript is true]
```

If this succeeds (`ok: true`), store the result and continue to Step 4.

If it fails with "No YouTube captions and no video path provided" → captions are unavailable. **Do NOT re-attempt yet.** Proceed to Step 4a to download the video first, then re-run transcription with `--video-path` pointing to the downloaded video file:
```bash
$PYTHON "$CLAUDE_PLUGIN_ROOT/scripts/transcribe.py" \
  --video-id "<video_id>" \
  --video-path "<video_path>" \
  --language "<config.notes.language>" \
  --whisper-model "<config.models.whisper_model>" \
  --device "<resolved_device>" \
  --note-dir "<note_folder>"
```

**For local file**, run with `--video-id` set to filename stem and `--video-path` set to the file:
```bash
$PYTHON "$CLAUDE_PLUGIN_ROOT/scripts/transcribe.py" \
  --video-id "<filename_stem>" \
  --video-path "<local_file_path>" \
  --language "<config.notes.language>" \
  --whisper-model "<config.models.whisper_model>" \
  --device "<resolved_device>" \
  --note-dir "<note_folder>"
```

Read JSON output. If `fallback_used: true`, inform user: "No YouTube captions found — transcribed via Whisper."

If error (not the "no video path" case), surface it and suggest checking if video is private, geo-blocked, or age-restricted.

Store: `transcript_path`, `segments_path`, `segment_count`, `duration_seconds`, `video_id`.

---

## Step 4: Frame Pipeline (skip entirely if pipeline.frames is false)

### 4a: Download (YouTube URL only — skip for local files)

**Note:** If Step 3 already ran download to resolve a Whisper fallback, skip this step (video is already downloaded — use the stored `video_path`).

```bash
$PYTHON "$CLAUDE_PLUGIN_ROOT/scripts/download.py" \
  "<url>" \
  --note-dir "<note_folder>" \
  [--cache-video if config.cache.video is true]
```

Store: `video_path`, `note_video_path`, `note_audio_path`, `title`, `channel`, `duration_seconds`, `webpage_url`.

Inform user: `[N/TOTAL] Video downloaded — <quality>, <size>`

### 4b: Detect Scenes

```bash
$PYTHON "$CLAUDE_PLUGIN_ROOT/scripts/detect_scenes.py" \
  --video-path "<video_path>"
```

Store: `scenes` list. Inform user: `[N/TOTAL] Scene detection — <count> scenes detected`

### 4c: Extract Frames

```bash
$PYTHON "$CLAUDE_PLUGIN_ROOT/scripts/extract_frames.py" \
  --video-path "<video_path>" \
  --scenes '<scenes_json>' \
  --assets-dir "<note_folder>/assets"
```

Store: `frames` list.

### 4d: CLIP Scoring

Load `segments` from `segments_path`. Run:

```bash
$PYTHON "$CLAUDE_PLUGIN_ROOT/scripts/clip_score.py" \
  --frames '<frames_json>' \
  --segments '<segments_json>' \
  --clip-model "<config.models.clip_model>" \
  --device "<resolved_device>" \
  --skip-types "<config.frame_selection.skip_types joined by comma>" \
  --min-relevance <config.frame_selection.min_relevance_score> \
  --embed-min-relevance <config.frame_selection.embed_min_relevance> \
  --max-frames <config.frame_selection.max_frames_to_claude>
```

Read output. If `kept < 3`: warn user "Only <N> frames passed the relevance threshold — notes will be mostly text-based. Adjust `frame_selection.min_relevance_score` in config to capture more."

Inform user: `[N/TOTAL] CLIP scoring — <kept> frames kept, <dropped> dropped`

Store: scored `frames` list (only `keep: true` entries sent to Claude vision).

### 4e: Motion Detection & GIF Creation (skip if pipeline.gifs is false)

```bash
$PYTHON "$CLAUDE_PLUGIN_ROOT/scripts/detect_motion.py" \
  --video-path "<video_path>" \
  --scenes '<scenes_json>'
```

If candidates found:
```bash
$PYTHON "$CLAUDE_PLUGIN_ROOT/scripts/make_gif.py" \
  --video-path "<video_path>" \
  --candidates '<candidates_json>' \
  --frames '<frames_json>' \
  --assets-dir "<assets_dir>" \
  --max-duration <config.gif.max_duration_seconds> \
  --fps <config.gif.fps> \
  --width <config.gif.width> \
  --quality <config.gif.quality> \
  [--delete-video if config.cache.video is false]
```

Inform user: `[N/TOTAL] <count> GIFs created, <count> static fallbacks used`

---

## Step 5: Determine Output Paths

Apply `config.output.filename_template`:
- `{date}` → today's date as YYYY-MM-DD
- `{title}` → video title (slugified: lowercase, spaces→hyphens, remove special chars)
- `{video_id}` → YouTube video ID or filename stem
- `{channel}` → channel name (slugified)

Output directory: `config.output.folder` (expand `~`)
Note folder: `<output_dir>/<note_stem>/`
Note path: `<output_dir>/<note_stem>/<note_stem>.md`
Assets path: `<output_dir>/<note_stem>/assets/`

The note folder contains everything for this video:
```
<note_stem>/
  <note_stem>.md       ← the note
  transcript.srt       ← written by transcribe.py --note-dir
  video.mp4            ← copied by download.py --note-dir
  audio.m4a            ← extracted by download.py --note-dir
  assets/
    frame_*.jpg        ← written by extract_frames.py --assets-dir
    frames_metadata.json ← written by clip_score.py
```

Create the note folder and assets subfolder (use `mkdir -p`, not PowerShell cmdlets — Claude Code runs bash). Write YAML frontmatter + placeholder section headers immediately so user can open the file:

```markdown
---
title: "<title>"
source: "<url_or_local_path>"
channel: "<channel>"
date: <today>
duration: "<HH:MM:SS>"
tags: [video-notes<, additional tags from config>]
---

<!-- yt-notes processing... open this file to watch it populate -->

## Summary
<!-- generating... -->

## Prerequisites
<!-- generating... -->

[... one placeholder per configured section ...]
```

Inform user: `[N/TOTAL] Synthesis starting — <note_path> is open now`

---

## Step 6: Chunked Synthesis

Group scenes into synthesis chunks. Consecutive scenes sharing a coherent topic form one chunk. Aim for 3–8 chunks total regardless of scene count. Use transcript content to identify natural topic boundaries — a new chunk starts when the subject matter clearly shifts.

For each chunk:

1. Tell user: `Writing: <start_ts> – <end_ts> (<inferred topic name>)...`
2. Build Claude input:
   - Transcript segments covering this chunk's time range
   - Frames assigned to this chunk (`embed: true` only), each as a base64 image
   - Frame metadata: type, relevance, timestamp
   - Resolved config sections (name + instruction for each)
   - User profile from config
   - Whether `read_frame_text` is enabled
3. Generate notes for this chunk's sections using the section instructions
4. Write output directly to note file, appending to the appropriate section placeholders
5. Mark chunk done: `Writing: <time range>... ✓`

**System prompt to use for each chunk synthesis:**

```
You are generating section content for a Markdown study note from a video transcript and key frames.

User profile (apply throughout):
<user.profile from config>

Pipeline config:
- vision_analysis: <true/false>
- read_frame_text: <true/false> — if true, actively transcribe any text visible in frames (code, slides, terminal output)
- include_timestamps: <true/false> — format as [HH:MM:SS] linked to <source_url>&t=<seconds> if timestamp_link is true
- tone: <tone>
- detail: <detail>
- code_first: <true/false> — lead with code/commands before explanations

For each section listed below, generate the section content based on the transcript and frames provided.
Only generate content for sections relevant to this chunk's time range.
If a section has no relevant content in this chunk, output nothing for it.
Only embed frames where `embed: true` in the metadata — these are visually informative frames (slides, diagrams, code, terminal output) above the embed relevance threshold. Do not embed frames where `embed: false`.
Embed frames using: ![<one-line caption>](<relative_assets_path>/<filename>)
GIF fallback note: "[Motion sequence — see video at <timestamp>]"

Sections to generate:
<list of sections with name + instruction, excluding Summary and Open Questions>
```

**After all chunks — final pass:**

Generate Summary and Open Questions with full awareness of the complete note content:

System prompt addition:
```
You have just finished generating all section content for the note.
Now write:
1. The Summary section: 3-5 sentences covering what the full video was about and why it matters
2. The Open Questions section: gaps left unexplained, follow-up topics the viewer should explore

Base these on the full note content you just produced.
```

Replace the `<!-- generating... -->` placeholders in Summary and Open Questions.

---

## Step 7: Finalize

1. Remove all `<!-- generating... -->` placeholder comments from the file
2. Count final assets: images + GIFs
3. Print completion:
   ```
   Done. 1 file, <N> images, <M> GIFs → <note_path>
   ```

---

## Config Subcommands

When `/yt-notes --config show` is invoked:
- Read the resolved user config path and display it as a formatted YAML block

When `/yt-notes --config set <key> <value>`:
- Read the resolved user config path
- Update the specified key (support dot notation: `notes.tone`, `gif.fps`)
- Write the file using the Edit tool
- Confirm: "Updated `<key>` to `<value>` in <config_path>"

When `/yt-notes --config reset`:
- Confirm with user before overwriting
- Copy `$CLAUDE_PLUGIN_ROOT/config/yt-notes.config.yaml` to the resolved user config path
- Confirm: "Config reset to factory defaults."

When `/yt-notes --setup`:
- Run `python "$CLAUDE_PLUGIN_ROOT/scripts/setup.py" --full` (always use system `python` so the venv can be created from scratch)
- Re-detect `$PYTHON` (venv now exists)
- Run health_check.py with `$PYTHON` to confirm everything is installed
