import json
import sys
from pathlib import Path
from unittest.mock import patch, mock_open
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import utils


def test_yt_notes_dir_falls_back_to_dotclaude(monkeypatch):
    monkeypatch.delenv("YT_NOTES_DATA_DIR", raising=False)
    monkeypatch.delenv("CLAUDE_HOME", raising=False)
    monkeypatch.delenv("CLAUDE_PLUGIN_ROOT", raising=False)
    assert utils._resolve_yt_notes_dir() == Path.home() / ".claude" / "yt-notes"


def test_yt_notes_dir_uses_explicit_env_override(monkeypatch, tmp_path):
    monkeypatch.setenv("YT_NOTES_DATA_DIR", str(tmp_path / "custom"))
    monkeypatch.delenv("CLAUDE_HOME", raising=False)
    monkeypatch.delenv("CLAUDE_PLUGIN_ROOT", raising=False)
    assert utils._resolve_yt_notes_dir() == tmp_path / "custom"


def test_yt_notes_dir_uses_claude_home(monkeypatch, tmp_path):
    monkeypatch.delenv("YT_NOTES_DATA_DIR", raising=False)
    monkeypatch.setenv("CLAUDE_HOME", str(tmp_path / ".claude-ak"))
    monkeypatch.delenv("CLAUDE_PLUGIN_ROOT", raising=False)
    assert utils._resolve_yt_notes_dir() == tmp_path / ".claude-ak" / "yt-notes"


def test_yt_notes_dir_derives_from_plugin_root(monkeypatch, tmp_path):
    plugin_root = tmp_path / ".claude-ak" / "plugins" / "cache" / "yt-notes" / "1.0.0"
    monkeypatch.setenv("CLAUDE_PLUGIN_ROOT", str(plugin_root))
    monkeypatch.delenv("YT_NOTES_DATA_DIR", raising=False)
    monkeypatch.delenv("CLAUDE_HOME", raising=False)
    assert utils._resolve_yt_notes_dir() == tmp_path / ".claude-ak" / "yt-notes"


def test_sanitize_video_id_strips_traversal():
    # ../../../etc → slashes and dots replaced, leading underscores stripped → "etc" (safe)
    result = utils.sanitize_video_id("../../../etc")
    assert ".." not in result and "/" not in result and "\\" not in result
    assert result == "etc"
    assert utils.sanitize_video_id("BedAaB1RKgE") == "BedAaB1RKgE"
    assert utils.sanitize_video_id("dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert utils.sanitize_video_id("") == "unknown"


def test_parse_json_arg_valid():
    result = utils.parse_json_arg('[{"a": 1}]', "test")
    assert result == [{"a": 1}]


def test_parse_json_arg_invalid(capsys):
    with pytest.raises(SystemExit):
        utils.parse_json_arg("not-json", "test")
    data = json.loads(capsys.readouterr().out)
    assert data["ok"] is False
    assert "test" in data["error"]


def test_read_json_file_missing(tmp_path, capsys):
    with pytest.raises(SystemExit):
        utils.read_json_file(str(tmp_path / "nope.json"), "frames")
    data = json.loads(capsys.readouterr().out)
    assert data["ok"] is False


def test_load_config_returns_empty_dict_when_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(utils, "CONFIG_PATH", tmp_path / "nonexistent.yaml")
    assert utils.load_config() == {}


def test_load_config_parses_yaml(tmp_path, monkeypatch):
    cfg = tmp_path / "config.yaml"
    cfg.write_text("output:\n  folder: ~/test\n")
    monkeypatch.setattr(utils, "CONFIG_PATH", cfg)
    result = utils.load_config()
    assert result["output"]["folder"] == "~/test"


def test_out_prints_json(capsys):
    utils.out({"ok": True, "value": 42})
    captured = capsys.readouterr()
    assert json.loads(captured.out) == {"ok": True, "value": 42}


def test_err_prints_json_and_exits(capsys):
    with pytest.raises(SystemExit) as exc_info:
        utils.err("something broke", code="E001")
    assert exc_info.value.code == 1
    captured = capsys.readouterr()
    data = json.loads(captured.out)
    assert data["ok"] is False
    assert data["error"] == "something broke"
    assert data["code"] == "E001"


def test_get_video_cache_dir_creates_directory(tmp_path, monkeypatch):
    monkeypatch.setattr(utils, "CACHE_DIR", tmp_path / "cache")
    result = utils.get_video_cache_dir("abc123")
    assert result.exists()
    assert result == tmp_path / "cache" / "abc123"


def test_ms_to_timestamp():
    assert utils.ms_to_timestamp(0) == "00:00:00"
    assert utils.ms_to_timestamp(3661000) == "01:01:01"
    assert utils.ms_to_timestamp(65500) == "00:01:05"


def test_merge_configs_deep_merges():
    base = {"a": {"x": 1, "y": 2}, "b": 3}
    override = {"a": {"y": 99, "z": 0}}
    result = utils.merge_configs(base, override)
    assert result == {"a": {"x": 1, "y": 99, "z": 0}, "b": 3}


def test_resolve_device_returns_cpu_when_no_gpu():
    with patch("torch.cuda.is_available", return_value=False), \
         patch("torch.backends.mps.is_available", return_value=False):
        assert utils.resolve_device("auto") == "cpu"


def test_resolve_device_returns_cuda_when_available():
    with patch("torch.cuda.is_available", return_value=True):
        assert utils.resolve_device("auto") == "cuda"


def test_resolve_device_explicit_overrides_auto():
    assert utils.resolve_device("cpu") == "cpu"
