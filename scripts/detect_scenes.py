#!/usr/bin/env python3
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from utils import out, err, ms_to_timestamp

from scenedetect import detect, AdaptiveDetector


def build_scene_record(index: int, start_ms: int, end_ms: int) -> dict:
    return {
        "index": index,
        "start_ms": start_ms,
        "end_ms": end_ms,
        "midpoint_ms": (start_ms + end_ms) // 2,
        "start_ts": ms_to_timestamp(start_ms),
        "end_ts": ms_to_timestamp(end_ms),
    }


def emit_result(scenes: list[dict]) -> None:
    out({"ok": True, "scenes": scenes, "scene_count": len(scenes)})


def run_detection(video_path: Path) -> list[dict]:
    scene_list = detect(str(video_path), AdaptiveDetector())
    scenes = []
    for i, (start, end) in enumerate(scene_list, 1):
        start_ms = int(start.seconds * 1000)
        end_ms = int(end.seconds * 1000)
        scenes.append(build_scene_record(i, start_ms, end_ms))
    return scenes


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--video-path", required=True)
    args = parser.parse_args()

    video_path = Path(args.video_path)
    if not video_path.exists():
        err(f"Video file not found: {video_path}")

    scenes = run_detection(video_path)
    if not scenes:
        err("No scenes detected — video may be too short or uniform")

    emit_result(scenes)


if __name__ == "__main__":
    main()
