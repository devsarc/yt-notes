import json
import sys
from pathlib import Path
from unittest.mock import patch
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import make_gif


def test_candidate_within_duration_limit():
    candidate = {"start_ms": 0, "end_ms": 5000, "duration_seconds": 5.0, "intensity": 0.8}
    assert make_gif.within_duration_limit(candidate, max_seconds=8) is True


def test_candidate_exceeds_duration_limit():
    candidate = {"start_ms": 0, "end_ms": 12000, "duration_seconds": 12.0, "intensity": 0.8}
    assert make_gif.within_duration_limit(candidate, max_seconds=8) is False


def test_build_ffmpeg_gif_cmd(tmp_path):
    video = tmp_path / "video.mp4"
    output = tmp_path / "clip_001.gif"
    cmd = make_gif.build_gif_cmd(
        video_path=video,
        start_ms=5000,
        end_ms=11000,
        output_path=output,
        fps=10,
        width=640,
    )
    assert "ffmpeg" in cmd[0]
    assert "5.000" in " ".join(cmd)
    assert "6.000" in " ".join(cmd)  # duration = 6s
    assert "fps=10" in " ".join(cmd)
    assert "640" in " ".join(cmd)


def test_gif_filename_padded():
    assert make_gif.gif_filename(1, 10) == "clip_01.gif"
    assert make_gif.gif_filename(3, 100) == "clip_003.gif"


def test_static_fallback_picks_midpoint(tmp_path):
    frames = [
        {"path": str(tmp_path / "frame_001.jpg"), "timestamp_ms": 1000},
        {"path": str(tmp_path / "frame_002.jpg"), "timestamp_ms": 5000},
        {"path": str(tmp_path / "frame_003.jpg"), "timestamp_ms": 9000},
    ]
    candidate = {"start_ms": 3000, "end_ms": 7000}
    result = make_gif.find_static_fallback(candidate, frames)
    assert result["timestamp_ms"] == 5000


def test_emit_result_schema(capsys):
    gifs = [{"path": "clip_001.gif", "start_ms": 0, "end_ms": 5000}]
    fallbacks = [{"original_candidate": {"start_ms": 10000, "end_ms": 25000},
                  "static_frame": {"path": "frame_003.jpg", "timestamp_ms": 15000}}]
    make_gif.emit_result(gifs, fallbacks)
    data = json.loads(capsys.readouterr().out)
    assert data["ok"] is True
    assert "gifs" in data
    assert "static_fallbacks" in data
