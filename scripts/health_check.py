#!/usr/bin/env python3
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from utils import YT_NOTES_DIR

REQUIRED_COMMANDS = ["ffmpeg", "yt-dlp"]
REQUIRED_IMPORTS = ["faster_whisper", "scenedetect", "clip", "torch", "yt_dlp", "PIL", "yaml"]
REQUIRED_MODELS = ["ViT-B-32.pt"]


def _check_import(module: str) -> bool:
    try:
        __import__(module)
        return True
    except ImportError:
        return False


def main() -> None:
    missing = []

    for cmd in REQUIRED_COMMANDS:
        if not shutil.which(cmd):
            missing.append({"name": cmd, "type": "system"})

    for mod in REQUIRED_IMPORTS:
        if not _check_import(mod):
            missing.append({"name": mod, "type": "python"})

    for model in REQUIRED_MODELS:
        if not (YT_NOTES_DIR / "models" / model).exists():
            missing.append({"name": model, "type": "model"})

    if not (YT_NOTES_DIR / "config.yaml").exists():
        missing.append({"name": "user-config", "type": "config"})

    if missing:
        print(json.dumps({"ok": False, "missing": missing}), flush=True)
        sys.exit(1)

    print(json.dumps({"ok": True}), flush=True)


if __name__ == "__main__":
    main()
