#!/usr/bin/env python3
import argparse
import json
import sys
from pathlib import Path
from urllib.parse import urlparse, parse_qs

import yt_dlp

sys.path.insert(0, str(Path(__file__).parent))
from utils import out, err, get_video_cache_dir, load_config, CACHE_DIR, sanitize_video_id


def extract_video_id(url: str) -> str | None:
    parsed = urlparse(url)
    if parsed.hostname in ("youtu.be",):
        return parsed.path.lstrip("/").split("?")[0] or None
    if parsed.hostname in ("www.youtube.com", "youtube.com", "m.youtube.com"):
        qs = parse_qs(parsed.query)
        if "v" in qs:
            return qs["v"][0]
        if parsed.path.startswith("/shorts/"):
            return parsed.path.split("/")[2] or None
    return None


def is_playlist_url(url: str) -> bool:
    parsed = urlparse(url)
    qs = parse_qs(parsed.query)
    return "playlist" in parsed.path or ("list" in qs and "v" not in qs)


def extract_playlist_ids(url: str) -> list[str]:
    opts = {"quiet": True, "extract_flat": True, "skip_download": True}
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)
        return [e["id"] for e in (info.get("entries") or []) if "id" in e]


def build_ydl_opts(output_path: Path, max_height: int = 720) -> dict:
    return {
        "format": f"bv*[height<={max_height}][ext=mp4]+ba[ext=m4a]/b[height<={max_height}][ext=mp4]/b",
        "outtmpl": str(output_path),
        "quiet": True,
        "no_warnings": True,
    }


def copy_to_note_dir(video_path: Path, note_dir: Path) -> tuple[Path, Path]:
    """Copy video into note_dir and extract audio alongside it. Returns (video_dest, audio_dest)."""
    import shutil
    import subprocess
    note_dir.mkdir(parents=True, exist_ok=True)
    video_dest = note_dir / "video.mp4"
    audio_dest = note_dir / "audio.m4a"
    shutil.copy2(video_path, video_dest)
    result = subprocess.run(
        ["ffmpeg", "-i", str(video_dest), "-vn", "-acodec", "copy", str(audio_dest), "-y"],
        capture_output=True,
    )
    if result.returncode != 0:
        err(f"ffmpeg audio extraction failed: "
            f"{result.stderr.decode(errors='replace').strip()}")
    return video_dest, audio_dest


def emit_result(video_id: str, video_path: Path, info: dict, cached: bool,
                note_dir: Path | None = None) -> None:
    result = {
        "ok": True,
        "video_id": video_id,
        "video_path": video_path.as_posix(),
        "title": info.get("title", ""),
        "channel": info.get("uploader", ""),
        "duration_seconds": info.get("duration", 0),
        "webpage_url": info.get("webpage_url", ""),
        "cached": cached,
    }
    if note_dir:
        video_dest, audio_dest = copy_to_note_dir(video_path, note_dir)
        result["note_video_path"] = video_dest.as_posix()
        result["note_audio_path"] = audio_dest.as_posix()
    out(result)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("url", help="YouTube URL")
    parser.add_argument("--cache-video", action="store_true")
    parser.add_argument("--note-dir", default=None,
                        help="If provided, copy video and extract audio into this directory")
    args = parser.parse_args()

    video_id = extract_video_id(args.url)
    if not video_id:
        err("Could not extract video ID from URL", url=args.url)

    note_dir = Path(args.note_dir) if args.note_dir else None
    cache_dir = get_video_cache_dir(video_id)
    video_path = cache_dir / "video.mp4"

    if video_path.exists() and args.cache_video:
        emit_result(video_id, video_path, {"title": "", "uploader": "", "duration": 0,
                    "webpage_url": args.url}, cached=True, note_dir=note_dir)
        return

    opts = build_ydl_opts(output_path=video_path)
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(args.url, download=True)
        emit_result(video_id, video_path, info, cached=False, note_dir=note_dir)
    except yt_dlp.utils.DownloadError as e:
        err(f"Download failed: {e}", url=args.url)


if __name__ == "__main__":
    main()
