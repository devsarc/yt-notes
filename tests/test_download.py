import json
import sys
from pathlib import Path
from unittest.mock import patch, MagicMock
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import download


def test_extract_video_id_standard_url():
    assert download.extract_video_id("https://www.youtube.com/watch?v=dQw4w9WgXcQ") == "dQw4w9WgXcQ"


def test_extract_video_id_short_url():
    assert download.extract_video_id("https://youtu.be/dQw4w9WgXcQ") == "dQw4w9WgXcQ"


def test_extract_video_id_with_timestamp():
    assert download.extract_video_id("https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=120") == "dQw4w9WgXcQ"


def test_extract_video_id_playlist_url():
    vid = download.extract_video_id("https://www.youtube.com/playlist?list=PLxxx")
    assert vid is None  # playlists handled separately


def test_extract_video_id_mobile_url():
    assert download.extract_video_id("https://m.youtube.com/watch?v=dQw4w9WgXcQ") == "dQw4w9WgXcQ"


def test_extract_video_id_shorts_url():
    assert download.extract_video_id("https://www.youtube.com/shorts/dQw4w9WgXcQ") == "dQw4w9WgXcQ"


def test_build_ydl_opts_720p(tmp_path):
    opts = download.build_ydl_opts(output_path=tmp_path / "video.mp4", max_height=720)
    assert opts["format"] == "bv*[height<=720][ext=mp4]+ba[ext=m4a]/b[height<=720][ext=mp4]/b"
    assert "outtmpl" in opts


def test_output_schema_contains_required_fields(tmp_path, capsys):
    fake_info = {
        "id": "abc123",
        "title": "Test Video",
        "uploader": "Test Channel",
        "duration": 3600,
        "webpage_url": "https://youtube.com/watch?v=abc123",
    }
    video_path = tmp_path / "video.mp4"
    video_path.write_bytes(b"fake")

    download.emit_result(
        video_id="abc123",
        video_path=video_path,
        info=fake_info,
        cached=False
    )

    data = json.loads(capsys.readouterr().out)
    for field in ["ok", "video_id", "video_path", "title", "channel", "duration_seconds", "cached"]:
        assert field in data, f"missing field: {field}"


def test_is_playlist_url():
    assert download.is_playlist_url("https://youtube.com/playlist?list=PL123") is True
    assert download.is_playlist_url("https://youtube.com/watch?v=abc123") is False


def test_extract_playlist_ids_calls_ydl(tmp_path):
    fake_entries = [{"id": "vid1"}, {"id": "vid2"}]
    with patch("download.yt_dlp.YoutubeDL") as mock_ydl:
        instance = MagicMock()
        instance.__enter__ = MagicMock(return_value=instance)
        instance.__exit__ = MagicMock(return_value=False)
        instance.extract_info.return_value = {"entries": fake_entries}
        mock_ydl.return_value = instance
        ids = download.extract_playlist_ids("https://youtube.com/playlist?list=PL123")
    assert ids == ["vid1", "vid2"]
