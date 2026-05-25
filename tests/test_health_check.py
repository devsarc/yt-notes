import json
import sys
from pathlib import Path
from unittest.mock import patch
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import health_check


def test_all_present_returns_ok(capsys, monkeypatch, tmp_path):
    monkeypatch.setattr("health_check.YT_NOTES_DIR", tmp_path)
    (tmp_path / "models").mkdir(parents=True)
    (tmp_path / "models" / "ViT-B-32.pt").write_bytes(b"")
    (tmp_path / "config.yaml").write_text("ok: true")

    with patch("health_check.shutil.which", return_value="/usr/bin/ffmpeg"), \
         patch("health_check._check_import", return_value=True):
        health_check.main()

    data = json.loads(capsys.readouterr().out)
    assert data == {"ok": True}


def test_missing_ffmpeg_reported(capsys, monkeypatch, tmp_path):
    monkeypatch.setattr("health_check.YT_NOTES_DIR", tmp_path)
    (tmp_path / "models").mkdir(parents=True)
    (tmp_path / "models" / "ViT-B-32.pt").write_bytes(b"")
    (tmp_path / "config.yaml").write_text("ok: true")

    def fake_which(cmd):
        return None if cmd == "ffmpeg" else "/usr/bin/" + cmd

    with patch("health_check.shutil.which", side_effect=fake_which), \
         patch("health_check._check_import", return_value=True), \
         pytest.raises(SystemExit):
        health_check.main()

    data = json.loads(capsys.readouterr().out)
    assert data["ok"] is False
    assert any(m["name"] == "ffmpeg" for m in data["missing"])


def test_missing_python_dep_reported(capsys, monkeypatch, tmp_path):
    monkeypatch.setattr("health_check.YT_NOTES_DIR", tmp_path)
    (tmp_path / "models").mkdir(parents=True)
    (tmp_path / "models" / "ViT-B-32.pt").write_bytes(b"")
    (tmp_path / "config.yaml").write_text("ok: true")

    with patch("health_check.shutil.which", return_value="/usr/bin/tool"), \
         patch("health_check._check_import", side_effect=lambda m: m != "torch"), \
         pytest.raises(SystemExit):
        health_check.main()

    data = json.loads(capsys.readouterr().out)
    assert data["ok"] is False
    assert any(m["name"] == "torch" for m in data["missing"])


def test_missing_clip_model_reported(capsys, monkeypatch, tmp_path):
    monkeypatch.setattr("health_check.YT_NOTES_DIR", tmp_path)
    (tmp_path / "config.yaml").write_text("ok: true")
    # CLIP model file NOT created

    with patch("health_check.shutil.which", return_value="/usr/bin/tool"), \
         patch("health_check._check_import", return_value=True), \
         pytest.raises(SystemExit):
        health_check.main()

    data = json.loads(capsys.readouterr().out)
    assert data["ok"] is False
    assert any(m["name"] == "ViT-B-32.pt" for m in data["missing"])


def test_missing_config_reported(capsys, monkeypatch, tmp_path):
    monkeypatch.setattr("health_check.YT_NOTES_DIR", tmp_path)
    (tmp_path / "models").mkdir(parents=True)
    (tmp_path / "models" / "ViT-B-32.pt").write_bytes(b"")
    # config.yaml NOT created

    with patch("health_check.shutil.which", return_value="/usr/bin/tool"), \
         patch("health_check._check_import", return_value=True), \
         pytest.raises(SystemExit):
        health_check.main()

    data = json.loads(capsys.readouterr().out)
    assert data["ok"] is False
    assert any(m["name"] == "user-config" for m in data["missing"])
