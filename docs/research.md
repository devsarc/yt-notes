# yt-notes Plugin — Research Document

## 1. Problem Statement

Goal: turn YouTube videos and local video files into high-quality, styled Markdown study notes — with embedded screenshots, GIFs, timestamps, and full customization — as a distributable Claude Code plugin.

Target user: technically strong CS student / software engineer working in full-stack, AI/ML, cloud, automation. Prefers concise high-signal output, Markdown, Obsidian-style notes, developer workflows. Wants automation and reproducibility. Free or low-cost options preferred.

---

## 2. Existing Tool Landscape (Research Findings)

### Off-the-Shelf Tools — Evaluated & Rejected for Full Pipeline

| Tool | Type | Markdown | Images | Customization | Why Rejected |
|---|---|---|---|---|---|
| HoverNotes | Chrome extension | ✅ | ✅ (timestamped) | ❌ | No CLI/API, cannot automate, manual only |
| Fabric (danielmiessler) | CLI/Go | ✅ | ❌ (OCR text only) | ✅ High | No image embedding — `--visual` discards frames |
| Merlin | Browser extension | ❌ | ❌ | ❌ | $15-19/mo, browser-only, no file output |
| Eightify | Mobile app | ❌ | ❌ | ❌ | Mobile-focused, no export API |
| NoteGPT | Web app | ❌ | ❌ | ❌ | Flashcard/quiz focus, no structured file output |
| Glasp | Web app | Partial | ❌ | ❌ | Highlight exporter only, not full notes |
| Recall.ai | Web app | ❌ | ❌ | ❌ | Knowledge graph, no CLI |

**Conclusion:** No off-the-shelf tool satisfies transcript + frames + Markdown + timestamps + scriptable customization simultaneously.

### GitHub Repositories — Evaluated

| Repo | Stars | What It Does | Markdown | Images | Fit |
|---|---|---|---|---|---|
| specstoryai/keyframe-blogger | 13 | SRT + MP4 → Markdown + embedded keyframes via Gemini | ✅ | ✅ | Best reference — fork candidate |
| danielmiessler/fabric | 41.8k | Transcript → styled Markdown via patterns | ✅ | ❌ | Use for pattern/skill design inspiration |
| jdepoix/youtube-transcript-api | 7.6k | Python lib for YouTube captions | ❌ | ❌ | Layer 1 component |
| Breakthrough/PySceneDetect | High | Content-aware scene/frame detection | ❌ | ❌ | Core frame extraction component |
| BayramAnnakov/youtube-playlist-to-markdown | 15 | Playlist → Markdown, Whisper fallback | ✅ | ❌ | Reference for playlist batching |
| SYSTRAN/faster-whisper | High | Fast Whisper reimplementation | ❌ | ❌ | Transcription fallback component |

### Key Insight from specstoryai/keyframe-blogger
The design that matters: use the LLM to *select* which extracted frames are worth referencing, rather than embedding all frames. Frame selection by the model (not brute-force) is what separates useful output from noise. This repo is the closest existing implementation to the full pipeline — but uses Gemini API and lacks Obsidian frontmatter.

---

## 3. Clarification Q&A — Full Record

**Q: What kind of Claude Code plugin?**
A: A distributable Claude Code plugin package — collection of skills, commands, scripts, hooks. Installable like a marketplace plugin, invokable via `/yt-notes` slash commands.

**Q: Valid input sources?**
A: YouTube URL + local video file (mp4, mkv, mov).

**Q: Where does output land?**
A: Single `.md` file in a configured output folder. Images and GIFs in sibling `assets/` subfolder.

**Q: What should frame/image analysis do in deep mode?**
A: Only analyze pre-selected frames (from pipeline). Based on complexity and preferences: simple frames get a text description, complex ones (code, diagrams, dense slides) get embedded as images. Not every frame — only pipeline-filtered candidates.

**Q: When does a GIF get created vs static frame?**
A: Automatically for motion-critical content — when the pipeline detects a sequence showing a process, animation, terminal scrolling, or UI interaction that a static image would miss.

**Q: How should user preferences be managed?**
A: Both — a config file sets defaults, per-run flags override specific settings, conversational overrides work mid-session without editing the file.

**Q: What separates fast vs deep mode?**
A: User-defined spectrum — config lets you toggle each pipeline stage independently (frames, vision_analysis, gifs, etc.). Fast and deep are just named presets on that spectrum.

**Q: Default note structure?**
A: Fully custom — user defines section template in config (list of name + instruction pairs). Pre-filled with sensible defaults.

**Q: How to invoke the plugin?**
A: Both slash command (`/yt-notes <url>`) and conversational detection (pasted URL or file path triggers the skill automatically with a confirmation step).

**Q: How should long videos be handled?**
A: Chunked output — process in segments, stream partial notes as each chunk finishes. User watches the file fill in real-time.

**Q: Should the plugin cache intermediate artifacts?**
A: Configurable — `cache: [transcript, frames, video]` in config. Defaults: transcript cached, video and frames not.

**Q: First-run setup?**
A: On every run, automatically run health_check.py. If anything is missing, run setup.py for that specific item. User confirms before installation. Then proceed with task.

---

## 4. HuggingFace Model Audit

### Research Findings

#### Transcript Fallback
- **distil-whisper/distil-large-v3** via faster-whisper: 6x faster than Whisper large-v3, 756M params vs 1.55B, within 1% WER. English-only. GPU-adaptive (float16/int8). No auth. Lazy-downloaded (only when captions unavailable).
- **faster-whisper large-v3**: fallback for multilingual content.

#### Frame Pre-Selection
- **openai/clip-vit-base-patch32**: ~340MB, no auth, CPU/GPU. Single embedding pass per frame produces both:
  1. Frame type classification (slide, code, terminal, diagram, talking_head) via zero-shot text prompts
  2. Relevance score (cosine similarity vs nearest transcript segment text)
- CVPR 2025 research (AKS, KeyScore, FOCUS) shows CLIP-based frame scoring is state of the art for keyframe selection.

#### Scene Detection
- **PySceneDetect AdaptiveDetector**: best for gradual transitions in tutorial/lecture content. Not HF — local CLI. Produces semantically meaningful cuts (typically 30-80 frames for a 1-hour video).

#### Considered and Rejected
| Model | Reason Rejected |
|---|---|
| Silero VAD | faster-whisper has `vad_filter=True` built in — redundant |
| sentence-transformers | Claude reads full transcript and segments sections with better language understanding |
| PaddleOCR-VL-0.9B | Claude vision reads code/slides/terminals in the same analysis pass — redundant |
| Separate CLIP classification model | Not rejected — frame type classification IS included, but as a free second output of the same CLIP relevance-scoring pass (one embedding, two uses). No separate model needed. |
| pyannote speaker diarization | Requires HF auth token — disqualified |
| MEMFOF optical flow | HF Space only, not local — disqualified |
| VidEoMT | PySceneDetect + ffmpeg pixel diff handles motion detection sufficiently |

### Key Decision Rationale: CLIP vs Claude for Frame Pre-selection

**If Claude does pre-selection:** 60 frames × ~1,568 vision tokens = ~94,000 tokens consumed, plus extra API round-trip, plus half the session context window gone before synthesis starts.

**If CLIP does pre-selection:** 0 tokens, 3-6 seconds local (CPU), 0.3-0.6 seconds (GPU). Passes Claude top N frames + metadata (~50 tokens total).

**Verdict:** CLIP protects Claude's context window for the work only Claude can do. This is not O(n) vs O(2n) — this is the difference between using context for thinking vs burning it on bookkeeping.

### Final HF Layer (Minimal, Purposeful)
1. **distil-whisper/distil-large-v3** — transcription when no captions exist
2. **openai/clip-vit-base-patch32** — frame pre-selection (relevance + type classification, one pass)
3. **PySceneDetect** — scene boundary detection (local, not HF)

---

## 5. Architecture Decision

### Approach Selected: Script Pipeline + Skill Playbook (No Server)

Three approaches were evaluated:

**A. Script Pipeline + Skill Orchestration** — Simple, no server. Claude calls scripts via bash, reads JSON outputs, synthesizes Markdown. Limitation: less dynamic mid-pipeline decision making.

**B. MCP Server as Brain** — MCP server exposes every pipeline stage as a tool. Maximum composability. Rejected: requires persistent server process, heavier for simple runs, complex packaging.

**C. Hybrid Script Pipeline + MCP Facade + Skill Playbook** — Initially proposed. User revised: no MCP server at all. Claude Code already has bash access, making Claude the orchestrator directly.

**Final: Approach C revised — Script Pipeline + Skill Playbook, no MCP server.**

- Python scripts = discrete, testable pipeline stages (each outputs JSON to stdout)
- Skill = Claude's instruction playbook for orchestration, config resolution, chunked synthesis
- Claude = runtime intelligence (reads JSON, decides which frames to analyze, runs vision, writes Markdown)
- Bash tool = bridge between Claude and scripts

---

## 6. Plugin Structure (per plugin-dev:plugin-structure spec)

```
yt-notes/
├── .claude-plugin/
│   └── plugin.json           # Plugin manifest (MUST be here)
├── commands/
│   └── yt-notes.md           # /yt-notes slash command
├── skills/
│   └── yt-notes/
│       └── SKILL.md          # Conversational trigger + orchestration playbook
├── scripts/
│   ├── health_check.py       # Runs on every invocation (<2s)
│   ├── setup.py              # First-run + repair installer
│   ├── download.py           # yt-dlp wrapper
│   ├── transcribe.py         # youtube-transcript-api + faster-whisper fallback
│   ├── detect_scenes.py      # PySceneDetect AdaptiveDetector
│   ├── extract_frames.py     # ffmpeg frame extraction
│   ├── clip_score.py         # CLIP relevance + type classification
│   ├── detect_motion.py      # ffmpeg pixel diff for GIF candidates
│   └── make_gif.py           # ffmpeg GIF creation
└── config/
    └── yt-notes.config.yaml  # Bundled factory defaults (never overwritten)
```

User data lives at `~/.yt-notes/` (created on first setup, never touched by updates):
```
~/.yt-notes/
├── config.yaml               # User's config (copied from bundled defaults on first run)
├── models/                   # Downloaded models (CLIP, distil-whisper)
└── cache/                    # Transcript/video/frame cache per video ID
```

---

## 7. Sources

- [specstoryai/keyframe-blogger](https://github.com/specstoryai/keyframe-blogger)
- [danielmiessler/fabric](https://github.com/danielmiessler/fabric)
- [jdepoix/youtube-transcript-api](https://github.com/jdepoix/youtube-transcript-api)
- [Breakthrough/PySceneDetect](https://github.com/Breakthrough/PySceneDetect)
- [SYSTRAN/faster-whisper](https://github.com/SYSTRAN/faster-whisper)
- [huggingface/distil-whisper](https://github.com/huggingface/distil-whisper)
- [deepghs/silero-vad-onnx](https://huggingface.co/deepghs/silero-vad-onnx)
- [HuggingFace OCR blog — PP-OCRv5](https://huggingface.co/blog/baidu/ppocrv5)
- [AKS: Adaptive Keyframe Sampling CVPR 2025](https://github.com/ncTimTang/AKS)
- [KeyScore: Caption-aware Frame Scoring](https://arxiv.org/html/2510.06509v1)
- [FOCUS: Efficient Keyframe Selection](https://arxiv.org/html/2510.27280v1)
- [distil-whisper benchmarks — Salad Cloud](https://blog.salad.com/distil-whisper-large-v2/)
- [faster-whisper vs whisper.cpp 2026](https://www.promptquorum.com/power-local-llm/local-whisper-stt-comparison-2026)
- [HoverNotes Chrome Extension](https://hovernotes.io/chrome-extension)
