import json
import sys
from pathlib import Path
from unittest.mock import patch, MagicMock
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import detect_scenes


def test_build_scene_record():
    record = detect_scenes.build_scene_record(
        index=1, start_ms=0, end_ms=14200
    )
    assert record["index"] == 1
    assert record["start_ms"] == 0
    assert record["end_ms"] == 14200
    assert record["midpoint_ms"] == 7100
    assert record["start_ts"] == "00:00:00"
    assert record["end_ts"] == "00:00:14"


def test_build_scene_record_midpoint():
    record = detect_scenes.build_scene_record(index=2, start_ms=10000, end_ms=30000)
    assert record["midpoint_ms"] == 20000


def test_output_schema_contains_required_fields(capsys):
    scenes = [detect_scenes.build_scene_record(1, 0, 5000)]
    detect_scenes.emit_result(scenes)
    data = json.loads(capsys.readouterr().out)
    assert data["ok"] is True
    assert "scenes" in data
    assert "scene_count" in data
    assert data["scene_count"] == 1


def test_scene_record_has_all_fields():
    record = detect_scenes.build_scene_record(1, 0, 5000)
    for field in ["index", "start_ms", "end_ms", "midpoint_ms", "start_ts", "end_ts"]:
        assert field in record, f"missing field: {field}"


def test_detect_scenes_called_with_adaptive_detector(tmp_path):
    fake_video = tmp_path / "video.mp4"
    fake_video.write_bytes(b"fake")

    fake_scenes = [
        (MagicMock(get_timecode=lambda x: "00:00:00.000",
                   get_seconds=lambda: 0.0,
                   frame_num=0),
         MagicMock(get_timecode=lambda x: "00:00:14.200",
                   get_seconds=lambda: 14.2,
                   frame_num=355)),
    ]

    with patch("detect_scenes.detect") as mock_detect, \
         patch("detect_scenes.AdaptiveDetector") as mock_detector:
        mock_detect.return_value = fake_scenes
        detect_scenes.run_detection(fake_video)
        mock_detector.assert_called_once()
        mock_detect.assert_called_once()
