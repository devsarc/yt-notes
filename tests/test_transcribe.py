import json
import sys
from pathlib import Path
from unittest.mock import patch, MagicMock
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import transcribe


def test_format_srt_single_segment():
    segments = [{"start": 0.0, "end": 3.5, "text": "Hello world"}]
    srt = transcribe.segments_to_srt(segments)
    assert "00:00:00,000 --> 00:00:03,500" in srt
    assert "Hello world" in srt


def test_format_srt_multiple_segments():
    segments = [
        {"start": 0.0, "end": 2.0, "text": "First"},
        {"start": 2.0, "end": 5.0, "text": "Second"},
    ]
    srt = transcribe.segments_to_srt(segments)
    lines = srt.strip().split("\n")
    assert lines[0] == "1"
    assert "First" in srt
    assert "Second" in srt


def test_srt_timestamp_format():
    assert transcribe.seconds_to_srt_ts(3661.5) == "01:01:01,500"
    assert transcribe.seconds_to_srt_ts(0.0) == "00:00:00,000"
    assert transcribe.seconds_to_srt_ts(65.123) == "00:01:05,123"


def test_srt_timestamp_no_ms_overflow():
    # 1.9995 rounds to 2000ms, not ,000 with ms=1000 overflow
    result = transcribe.seconds_to_srt_ts(1.9995)
    h, rest = result.split(":")[:1][0], result.split(":")[1:]
    ms_part = int(result.split(",")[1])
    assert 0 <= ms_part <= 999, f"ms out of range: {result}"


def test_youtube_api_segments_normalized():
    raw = [{"start": 0.0, "duration": 3.2, "text": "Hello"}]
    normalized = transcribe.normalize_api_segments(raw)
    assert normalized[0]["start"] == 0.0
    assert normalized[0]["end"] == pytest.approx(3.2)
    assert normalized[0]["text"] == "Hello"


def test_output_schema_contains_required_fields(capsys, tmp_path):
    segments = [{"start": 0.0, "end": 5.0, "text": "Test"}]
    srt_path = tmp_path / "transcript.srt"
    json_path = tmp_path / "transcript.json"

    transcribe.emit_result(
        srt_path=srt_path,
        json_path=json_path,
        segments=segments,
        duration_seconds=5.0,
        method="youtube_captions",
        cached=False,
    )

    data = json.loads(capsys.readouterr().out)
    for field in ["ok", "transcript_path", "segments_path", "segment_count",
                  "duration_seconds", "method", "fallback_used", "cached"]:
        assert field in data


def test_fallback_used_true_when_whisper(capsys, tmp_path):
    segments = [{"start": 0.0, "end": 5.0, "text": "Test"}]
    transcribe.emit_result(
        srt_path=tmp_path / "t.srt",
        json_path=tmp_path / "t.json",
        segments=segments,
        duration_seconds=5.0,
        method="whisper",
        cached=False,
    )
    data = json.loads(capsys.readouterr().out)
    assert data["fallback_used"] is True


def test_whisper_device_profile_cpu():
    profile = transcribe.get_whisper_profile("cpu")
    assert profile == {"device": "cpu", "compute_type": "int8"}


def test_whisper_device_profile_cuda():
    profile = transcribe.get_whisper_profile("cuda")
    assert profile == {"device": "cuda", "compute_type": "float16"}


def test_whisper_device_profile_mps():
    profile = transcribe.get_whisper_profile("mps")
    assert profile == {"device": "mps", "compute_type": "float32"}


def test_language_codes_map():
    assert transcribe.LANGUAGE_CODES["english"] == "en"
    assert transcribe.LANGUAGE_CODES["german"] == "de"
    assert transcribe.LANGUAGE_CODES["spanish"] == "es"
    assert transcribe.LANGUAGE_CODES["japanese"] == "ja"
