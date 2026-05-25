#!/usr/bin/env python3
"""Staged installer: runs only what is missing. Called by health_check on first run."""
import argparse
import json
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from utils import YT_NOTES_DIR, MODELS_DIR

PLUGIN_DIR = Path(__file__).parent.parent
FACTORY_CONFIG = PLUGIN_DIR / "config" / "yt-notes.config.yaml"
USER_CONFIG = YT_NOTES_DIR / "config.yaml"
REQUIREMENTS = PLUGIN_DIR / "requirements.txt"
CLIP_MODEL_ID = "ViT-B/32"
VENV_DIR = PLUGIN_DIR / ".venv"


def venv_python() -> str:
    """Return the path to the venv Python binary (platform-aware)."""
    if platform.system() == "Windows":
        return str(VENV_DIR / "Scripts" / "python.exe")
    return str(VENV_DIR / "bin" / "python")


def ensure_venv() -> None:
    """Create .venv at plugin root using the current interpreter, if absent."""
    if VENV_DIR.exists():
        return
    print("Creating virtual environment...")
    subprocess.run([sys.executable, "-m", "venv", str(VENV_DIR)], check=True)
    print(f"Virtual environment created at {VENV_DIR}")


def detect_device() -> str:
    try:
        import torch
        if torch.cuda.is_available():
            return "cuda"
        if torch.backends.mps.is_available():
            return "mps"
    except ImportError:
        pass
    return "cpu"


def init_user_config(factory_path: Path = FACTORY_CONFIG,
                     user_path: Path = USER_CONFIG) -> None:
    if user_path.exists():
        return
    user_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(factory_path, user_path)
    print(f"Config initialized at {user_path}")


def write_device_to_config(config_path: Path, device: str) -> None:
    content = config_path.read_text(encoding="utf-8")
    new_content = re.sub(r"(device:\s*)\S+", f"\\1{device}", content)
    config_path.write_text(new_content, encoding="utf-8")


def install_system_dep(name: str) -> None:
    if shutil.which(name):
        return
    system = platform.system()
    commands = {
        "ffmpeg": {
            "Darwin": ["brew", "install", "ffmpeg"],
            "Linux": ["apt-get", "install", "-y", "ffmpeg"],
            "Windows": ["winget", "install", "ffmpeg"],
        },
        "yt-dlp": {
            "Darwin": [venv_python(), "-m", "pip", "install", "yt-dlp"],
            "Linux": [venv_python(), "-m", "pip", "install", "yt-dlp"],
            "Windows": [venv_python(), "-m", "pip", "install", "yt-dlp"],
        },
    }
    cmd = commands.get(name, {}).get(system)
    if cmd:
        print(f"Installing {name}...")
        subprocess.run(cmd, check=True)
    else:
        print(f"Cannot auto-install {name} on {system}. Install manually.")


def install_python_deps() -> None:
    ensure_venv()
    print("Installing Python dependencies into .venv...")
    subprocess.run(
        [venv_python(), "-m", "pip", "install", "-r", str(REQUIREMENTS)],
        check=True
    )


def install_clip_model(models_dir: Path = MODELS_DIR) -> None:
    target = models_dir / "ViT-B-32.pt"
    if target.exists():
        return
    models_dir.mkdir(parents=True, exist_ok=True)
    print("Downloading CLIP model (~340MB)...")
    import clip
    clip.load(CLIP_MODEL_ID, download_root=str(models_dir))
    print("CLIP model downloaded.")


def run(missing: list[dict]) -> None:
    types = {m["type"] for m in missing}
    names = {m["name"] for m in missing}

    if "system" in types:
        for item in missing:
            if item["type"] == "system":
                install_system_dep(item["name"])

    if "python" in types:
        install_python_deps()

    if "model" in types:
        if "ViT-B-32.pt" in names:
            install_clip_model()

    if "config" in types:
        init_user_config()
        device = detect_device()
        write_device_to_config(USER_CONFIG, device)
        print(f"Device detected: {device}")

    print(json.dumps({"ok": True}), flush=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--missing", type=str, help="JSON list of missing items from health_check")
    parser.add_argument("--full", action="store_true", help="Run all setup stages")
    args = parser.parse_args()

    if args.full:
        missing = [
            {"name": "ffmpeg", "type": "system"},
            {"name": "yt-dlp", "type": "system"},
            {"name": "python-deps", "type": "python"},
            {"name": "ViT-B-32.pt", "type": "model"},
            {"name": "user-config", "type": "config"},
        ]
    elif args.missing:
        missing = json.loads(args.missing)
    else:
        missing = [{"name": "user-config", "type": "config"}]

    run(missing)


if __name__ == "__main__":
    main()
