import json
import sys
from pathlib import Path
from unittest.mock import patch, MagicMock
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import detect_motion


def test_parse_ffmpeg_psnr_high_diff_is_motion():
    line = "psnr_avg:18.5"
    score = detect_motion.parse_psnr_line(line)
    assert score == pytest.approx(18.5)


def test_is_motion_scene_above_threshold():
    assert detect_motion.is_motion_scene(avg_psnr=20.0, threshold=30.0) is True


def test_is_motion_scene_below_threshold():
    assert detect_motion.is_motion_scene(avg_psnr=45.0, threshold=30.0) is False


def test_build_gif_candidate():
    scene = {"start_ms": 10000, "end_ms": 16000}
    candidate = detect_motion.build_gif_candidate(scene, avg_psnr=20.0)
    assert candidate["start_ms"] == 10000
    assert candidate["end_ms"] == 16000
    assert candidate["duration_seconds"] == pytest.approx(6.0)
    assert "intensity" in candidate


def test_psnr_to_intensity_low_psnr_high_intensity():
    score = detect_motion.psnr_to_intensity(20.0)
    assert score > 0.5


def test_psnr_to_intensity_high_psnr_low_intensity():
    score = detect_motion.psnr_to_intensity(50.0)
    assert score < 0.5


def test_emit_result_schema(capsys):
    candidates = [{"start_ms": 0, "end_ms": 5000, "duration_seconds": 5.0, "intensity": 0.8}]
    detect_motion.emit_result(candidates)
    data = json.loads(capsys.readouterr().out)
    assert data["ok"] is True
    assert "gif_candidates" in data
    assert len(data["gif_candidates"]) == 1
