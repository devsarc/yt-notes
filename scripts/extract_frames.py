#!/usr/bin/env python3
import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from utils import out, err, ms_to_timestamp, parse_json_arg


def frame_filename(index: int, total: int) -> str:
    width = len(str(total)) + 1
    return f"frame_{index:0{width}d}.jpg"


def build_ffmpeg_cmd(video_path: Path, timestamp_ms: int, output_path: Path) -> list[str]:
    ts_seconds = timestamp_ms / 1000
    return [
        "ffmpeg", "-y",
        "-ss", f"{ts_seconds:.3f}",
        "-i", str(video_path),
        "-frames:v", "1",
        "-q:v", "2",
        str(output_path),
    ]


def build_frame_record(index: int, path: Path, timestamp_ms: int) -> dict:
    return {
        "index": index,
        "path": path.as_posix(),
        "timestamp_ms": timestamp_ms,
        "timestamp_ts": ms_to_timestamp(timestamp_ms),
    }


def extract_all(video_path: Path, scenes: list[dict], assets_dir: Path) -> tuple[list[dict], int]:
    assets_dir.mkdir(parents=True, exist_ok=True)
    total = len(scenes)
    frames = []
    failed = 0
    for scene in scenes:
        fname = frame_filename(scene["index"], total)
        output_path = assets_dir / fname
        cmd = build_ffmpeg_cmd(video_path, scene["midpoint_ms"], output_path)
        result = subprocess.run(cmd, capture_output=True)
        if result.returncode == 0:
            frames.append(build_frame_record(scene["index"], output_path, scene["midpoint_ms"]))
        else:
            failed += 1
            print(f"ffmpeg failed for scene {scene['index']}: "
                  f"{result.stderr.decode(errors='replace').strip()}", file=sys.stderr)
    return frames, failed


def emit_result(frames: list[dict], failed_extractions: int = 0) -> None:
    out({"ok": True, "frames": frames, "frame_count": len(frames),
         "failed_extractions": failed_extractions})


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--video-path", required=True)
    parser.add_argument("--scenes", required=True, help="JSON string of scene list")
    parser.add_argument("--assets-dir", required=True)
    args = parser.parse_args()

    video_path = Path(args.video_path)
    assets_dir = Path(args.assets_dir)
    scenes = parse_json_arg(args.scenes, "scenes")

    if not video_path.exists():
        err(f"Video file not found: {video_path}")

    frames, failed = extract_all(video_path, scenes, assets_dir)
    emit_result(frames, failed)


if __name__ == "__main__":
    main()
