import json
import sys
from pathlib import Path
from unittest.mock import patch, call
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import extract_frames


def test_build_ffmpeg_command(tmp_path):
    video = tmp_path / "video.mp4"
    output = tmp_path / "frame_001.jpg"
    cmd = extract_frames.build_ffmpeg_cmd(video, timestamp_ms=7100, output_path=output)
    assert "ffmpeg" in cmd[0]
    assert str(video) in cmd
    assert str(output) in cmd
    assert "7.1" in " ".join(cmd)  # 7100ms → 7.1s


def test_frame_record_schema(tmp_path):
    path = tmp_path / "frame_001.jpg"
    record = extract_frames.build_frame_record(index=1, path=path, timestamp_ms=7100)
    assert record["index"] == 1
    assert record["path"] == path.as_posix()
    assert record["timestamp_ms"] == 7100
    assert record["timestamp_ts"] == "00:00:07"


def test_emit_result_schema(capsys, tmp_path):
    frames = [extract_frames.build_frame_record(1, tmp_path / "f.jpg", 7100)]
    extract_frames.emit_result(frames, failed_extractions=0)
    data = json.loads(capsys.readouterr().out)
    assert data["ok"] is True
    assert "frames" in data
    assert data["frame_count"] == 1
    assert data["failed_extractions"] == 0


def test_ffmpeg_called_per_scene(tmp_path):
    scenes = [
        {"index": 1, "midpoint_ms": 7100, "start_ms": 0, "end_ms": 14200},
        {"index": 2, "midpoint_ms": 22600, "start_ms": 14200, "end_ms": 31000},
    ]
    video = tmp_path / "video.mp4"
    assets_dir = tmp_path / "assets"

    with patch("extract_frames.subprocess.run") as mock_run:
        mock_run.return_value.returncode = 0
        frames, failed = extract_frames.extract_all(video, scenes, assets_dir)

    assert mock_run.call_count == 2
    assert len(frames) == 2
    assert failed == 0


def test_frame_filename_padded():
    # Frame 3 of 61 → frame_003.jpg
    name = extract_frames.frame_filename(index=3, total=61)
    assert name == "frame_003.jpg"

    name = extract_frames.frame_filename(index=1, total=9)
    assert name == "frame_01.jpg"
