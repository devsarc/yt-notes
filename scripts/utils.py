import json
import os
import re
import sys
from pathlib import Path
from typing import Any
import yaml


def _resolve_yt_notes_dir() -> Path:
    # Explicit override wins (useful for custom Claude dir names or CI)
    if env := os.environ.get("YT_NOTES_DATA_DIR"):
        return Path(env)
    # CLAUDE_HOME is the canonical env var for the Claude data directory
    if claude_home := os.environ.get("CLAUDE_HOME"):
        return Path(claude_home) / "yt-notes"
    # Auto-detect: CLAUDE_PLUGIN_ROOT is set by Claude Code at runtime.
    # Installed layout: <claude-dir>/plugins/cache/<plugin-name>/<version>/
    # Walk up 4 levels to reach the Claude data dir, whatever it's named.
    if plugin_root := os.environ.get("CLAUDE_PLUGIN_ROOT"):
        return Path(plugin_root).parents[3] / "yt-notes"
    # Fallback for standalone use / tests
    return Path.home() / ".claude" / "yt-notes"


YT_NOTES_DIR = _resolve_yt_notes_dir()
CONFIG_PATH = YT_NOTES_DIR / "config.yaml"
MODELS_DIR = YT_NOTES_DIR / "models"
CACHE_DIR = YT_NOTES_DIR / "cache"


def load_config() -> dict:
    if not CONFIG_PATH.exists():
        return {}
    with open(CONFIG_PATH, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def out(data: dict) -> None:
    print(json.dumps(data), flush=True)


def err(message: str, **kwargs: Any) -> None:
    print(json.dumps({"ok": False, "error": message, **kwargs}), flush=True)
    sys.exit(1)


def sanitize_video_id(video_id: str) -> str:
    """Strip path separators and dangerous characters from a video ID."""
    sanitized = re.sub(r"[^a-zA-Z0-9_\-]", "_", video_id).strip("_")
    return sanitized or "unknown"


def get_video_cache_dir(video_id: str) -> Path:
    safe_id = sanitize_video_id(video_id)
    d = CACHE_DIR / safe_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def parse_json_arg(value: str, name: str) -> Any:
    """Parse a JSON CLI argument, calling err() on malformed input."""
    try:
        return json.loads(value)
    except json.JSONDecodeError as e:
        err(f"Invalid JSON for --{name}: {e}")


def read_json_file(path: str, name: str) -> Any:
    """Read and parse a JSON file, calling err() if missing or malformed."""
    p = Path(path)
    if not p.exists():
        err(f"File not found for --{name}: {path}")
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        err(f"Invalid JSON in {path} for --{name}: {e}")


def ms_to_timestamp(ms: int) -> str:
    total_seconds = ms // 1000
    h = total_seconds // 3600
    m = (total_seconds % 3600) // 60
    s = total_seconds % 60
    return f"{h:02d}:{m:02d}:{s:02d}"


def merge_configs(base: dict, override: dict) -> dict:
    result = dict(base)
    for key, value in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = merge_configs(result[key], value)
        else:
            result[key] = value
    return result


def resolve_device(device: str) -> str:
    if device != "auto":
        return device
    try:
        import torch
        if torch.cuda.is_available():
            return "cuda"
        if torch.backends.mps.is_available():
            return "mps"
    except ImportError:
        pass
    return "cpu"
