#!/usr/bin/env python3
import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from utils import out, err, parse_json_arg

QUALITY_PALETTES = {
    "low": "paletteuse=dither=none",
    "medium": "paletteuse=dither=bayer:bayer_scale=3",
    "high": "paletteuse=dither=floyd_steinberg",
}


def within_duration_limit(candidate: dict, max_seconds: float) -> bool:
    return candidate["duration_seconds"] <= max_seconds


def gif_filename(index: int, total: int) -> str:
    width = len(str(total))
    return f"clip_{index:0{width}d}.gif"


def build_gif_cmd(video_path: Path, start_ms: int, end_ms: int,
                  output_path: Path, fps: int, width: int,
                  quality: str = "medium") -> list[str]:
    start_s = start_ms / 1000
    duration_s = (end_ms - start_ms) / 1000
    palette_filter = QUALITY_PALETTES.get(quality, QUALITY_PALETTES["medium"])
    vf = f"fps={fps},scale={width}:-1:flags=lanczos,split[s0][s1];[s0]palettegen[p];[s1][p]{palette_filter}"
    return [
        "ffmpeg", "-y",
        "-ss", f"{start_s:.3f}",
        "-t", f"{duration_s:.3f}",
        "-i", str(video_path),
        "-vf", vf,
        str(output_path),
    ]


def find_static_fallback(candidate: dict, frames: list[dict]) -> dict | None:
    mid_ms = (candidate["start_ms"] + candidate["end_ms"]) // 2
    best = min(
        frames,
        key=lambda f: abs(f["timestamp_ms"] - mid_ms),
        default=None,
    )
    return best


def emit_result(gifs: list[dict], static_fallbacks: list[dict]) -> None:
    out({"ok": True, "gifs": gifs, "static_fallbacks": static_fallbacks})


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--video-path", required=True)
    parser.add_argument("--candidates", required=True, help="JSON string of GIF candidates")
    parser.add_argument("--frames", required=True, help="JSON string of available frames")
    parser.add_argument("--assets-dir", required=True)
    parser.add_argument("--max-duration", type=float, default=8.0)
    parser.add_argument("--fps", type=int, default=10)
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--quality", default="medium")
    parser.add_argument("--delete-video", action="store_true",
                        help="Delete video file after GIF creation")
    args = parser.parse_args()

    video_path = Path(args.video_path)
    assets_dir = Path(args.assets_dir)
    candidates = parse_json_arg(args.candidates, "candidates")
    frames = parse_json_arg(args.frames, "frames")
    total = len(candidates)

    if not video_path.exists():
        err(f"Video not found: {video_path}")

    assets_dir.mkdir(parents=True, exist_ok=True)
    gifs = []
    static_fallbacks = []

    for i, candidate in enumerate(candidates, 1):
        if within_duration_limit(candidate, args.max_duration):
            fname = gif_filename(i, total)
            output = assets_dir / fname
            cmd = build_gif_cmd(video_path, candidate["start_ms"], candidate["end_ms"],
                                output, args.fps, args.width, args.quality)
            result = subprocess.run(cmd, capture_output=True, timeout=120)
            if result.returncode == 0:
                gifs.append({"path": output.as_posix(), "start_ms": candidate["start_ms"],
                             "end_ms": candidate["end_ms"]})
            else:
                print(f"GIF creation failed for candidate {i}: "
                      f"{result.stderr.decode(errors='replace').strip()}", file=sys.stderr)
        else:
            fallback = find_static_fallback(candidate, frames)
            if fallback:
                static_fallbacks.append({
                    "original_candidate": candidate,
                    "static_frame": fallback,
                })

    if args.delete_video:
        video_path.unlink(missing_ok=True)

    emit_result(gifs, static_fallbacks)


if __name__ == "__main__":
    main()
