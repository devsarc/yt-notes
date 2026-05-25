# yt-notes

A Claude Code plugin that turns YouTube videos (and local video files) into structured Markdown study notes — complete with key frames, GIFs, and a full transcript.

Just paste a URL in Claude and it handles everything.

---

## What it does

- Downloads the video and extracts audio
- Transcribes it (uses Whisper locally, falls back to YouTube captions)
- Detects scenes and picks the most relevant frames using CLIP
- Finds motion-heavy moments and turns them into GIFs
- Synthesizes everything into a clean `.md` note

**Output lives at:** `~/notes/yt-notes/<date-title>/`

---

## Requirements

- [Claude Code](https://claude.ai/code) installed and up to date
- Python 3.10+
- ~340 MB free for the CLIP model (downloaded automatically on first run)
- GPU optional — CPU works fine, just slower

---

## Installation

**1. Add this repo as a marketplace in Claude Code**

```
/plugin marketplace add devsarc/yt-notes
```

**2. Install the plugin**

```
/plugin install yt-notes@yt-notes
```

**3. Reload plugins**

```
/reload-plugins
```

That's it. On first use, the plugin automatically installs dependencies, sets up ffmpeg, and downloads the CLIP model (~340 MB, one time only).

> You can also browse and install via the UI: run `/plugin` → go to the **Discover** tab → search for `yt-notes`.

---

## Usage

Drop a YouTube URL anywhere in a Claude Code conversation:

```
https://www.youtube.com/watch?v=dQw4w9WgXcQ
```

Claude will confirm before starting. Or run it directly:

```
/yt-notes https://www.youtube.com/watch?v=dQw4w9WgXcQ
```

Local video files work too:

```
/yt-notes /path/to/lecture.mp4
```

Playlist URLs are supported — you'll be shown a list to pick from.

---

## Configuration

Your personal config lives in your Claude data directory — typically `~/.claude/yt-notes/config.yaml` (or `$CLAUDE_HOME/yt-notes/config.yaml` if `CLAUDE_HOME` is set). Edit it to change language, note style, number of sections, etc.

Notes themselves save to wherever `output.folder` points in your config (default: `~/yt-notes`).

---

## Notes

- Internet required for YouTube URLs; not needed for local files
- CLIP model is cached after the first run — no re-download on subsequent uses
- To check that everything is installed: run `/yt-notes` and Claude will run a health check automatically
