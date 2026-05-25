#!/usr/bin/env python3
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from utils import out, err, parse_json_arg

PSNR_THRESHOLD = 30.0  # dB — below this = significant motion


def parse_psnr_line(line: str) -> float | None:
    match = re.search(r"psnr_avg:([\d.]+)", line)
    if match:
        return float(match.group(1))
    return None


def psnr_to_intensity(avg_psnr: float) -> float:
    # Map PSNR to 0-1 intensity: lower PSNR → higher motion intensity
    # Typical range: 15 (extreme motion) to 50 (near-static)
    clamped = max(15.0, min(50.0, avg_psnr))
    return 1.0 - (clamped - 15.0) / 35.0


def is_motion_scene(avg_psnr: float, threshold: float = PSNR_THRESHOLD) -> bool:
    return avg_psnr < threshold


def build_gif_candidate(scene: dict, avg_psnr: float) -> dict:
    duration = (scene["end_ms"] - scene["start_ms"]) / 1000
    return {
        "start_ms": scene["start_ms"],
        "end_ms": scene["end_ms"],
        "duration_seconds": round(duration, 2),
        "intensity": round(psnr_to_intensity(avg_psnr), 4),
    }


def measure_scene_motion(video_path: Path, start_ms: int, end_ms: int) -> float:
    duration = (end_ms - start_ms) / 1000
    start_s = start_ms / 1000
    cmd = [
        "ffmpeg", "-y",
        "-ss", f"{start_s:.3f}",
        "-t", f"{duration:.3f}",
        "-i", str(video_path),
        "-vf", "psnr",
        "-f", "null", "-",
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"ffmpeg PSNR probe failed for scene {start_ms}-{end_ms}ms: "
              f"{result.stderr.strip()}", file=sys.stderr)
        return 50.0  # assume static on failure
    psnr_values = []
    for line in result.stderr.splitlines():
        val = parse_psnr_line(line)
        if val is not None:
            psnr_values.append(val)
    if not psnr_values:
        return 50.0  # assume static if no measurement
    return sum(psnr_values) / len(psnr_values)


def emit_result(candidates: list[dict]) -> None:
    out({"ok": True, "gif_candidates": candidates})


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--video-path", required=True)
    parser.add_argument("--scenes", required=True, help="JSON string of scene list")
    parser.add_argument("--threshold", type=float, default=PSNR_THRESHOLD)
    args = parser.parse_args()

    video_path = Path(args.video_path)
    scenes = parse_json_arg(args.scenes, "scenes")

    if not video_path.exists():
        err(f"Video not found: {video_path}")

    candidates = []
    for scene in scenes:
        avg_psnr = measure_scene_motion(video_path, scene["start_ms"], scene["end_ms"])
        if is_motion_scene(avg_psnr, args.threshold):
            candidates.append(build_gif_candidate(scene, avg_psnr))

    emit_result(candidates)


if __name__ == "__main__":
    main()
