import json
import sys
import shutil
from pathlib import Path
from unittest.mock import patch, MagicMock, call
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import setup as setup_mod


def test_detect_device_cuda(monkeypatch):
    with patch("torch.cuda.is_available", return_value=True):
        assert setup_mod.detect_device() == "cuda"


def test_detect_device_mps(monkeypatch):
    with patch("torch.cuda.is_available", return_value=False), \
         patch("torch.backends.mps.is_available", return_value=True):
        assert setup_mod.detect_device() == "mps"


def test_detect_device_cpu_fallback():
    with patch("torch.cuda.is_available", return_value=False), \
         patch("torch.backends.mps.is_available", return_value=False):
        assert setup_mod.detect_device() == "cpu"


def test_init_user_config_copies_factory_if_missing(tmp_path):
    factory = tmp_path / "factory.yaml"
    factory.write_text("output:\n  folder: ~/notes\n")
    user_cfg = tmp_path / "user.yaml"

    setup_mod.init_user_config(factory_path=factory, user_path=user_cfg)

    assert user_cfg.exists()
    assert "folder: ~/notes" in user_cfg.read_text()


def test_init_user_config_skips_if_exists(tmp_path):
    factory = tmp_path / "factory.yaml"
    factory.write_text("output:\n  folder: ~/factory\n")
    user_cfg = tmp_path / "user.yaml"
    user_cfg.write_text("output:\n  folder: ~/existing\n")

    setup_mod.init_user_config(factory_path=factory, user_path=user_cfg)

    assert "existing" in user_cfg.read_text()


def test_write_device_to_config(tmp_path):
    cfg = tmp_path / "config.yaml"
    cfg.write_text("models:\n  device: auto\n  whisper_model: distil-large-v3\n")

    setup_mod.write_device_to_config(cfg, "cuda")

    import yaml
    data = yaml.safe_load(cfg.read_text())
    assert data["models"]["device"] == "cuda"


def test_install_clip_model_skips_if_exists(tmp_path, capsys):
    models_dir = tmp_path / "models"
    models_dir.mkdir(parents=True)
    (models_dir / "ViT-B-32.pt").write_bytes(b"")

    setup_mod.install_clip_model(models_dir=models_dir)

    captured = capsys.readouterr()
    assert captured.out == ""


def test_install_clip_model_downloads_when_missing(tmp_path):
    models_dir = tmp_path / "models"
    models_dir.mkdir()

    with patch("clip.load") as mock_load:
        mock_load.return_value = (MagicMock(), MagicMock())
        setup_mod.install_clip_model(models_dir=models_dir)
        mock_load.assert_called_once_with("ViT-B/32", download_root=str(models_dir))


def test_venv_python_windows(monkeypatch):
    monkeypatch.setattr("platform.system", lambda: "Windows")
    result = setup_mod.venv_python()
    assert result == str(setup_mod.VENV_DIR / "Scripts" / "python.exe")


def test_venv_python_unix(monkeypatch):
    monkeypatch.setattr("platform.system", lambda: "Linux")
    result = setup_mod.venv_python()
    assert result == str(setup_mod.VENV_DIR / "bin" / "python")


def test_ensure_venv_creates_when_missing(tmp_path, monkeypatch):
    venv_dir = tmp_path / ".venv"
    monkeypatch.setattr(setup_mod, "VENV_DIR", venv_dir)

    with patch("subprocess.run") as mock_run:
        setup_mod.ensure_venv()
        mock_run.assert_called_once_with(
            [sys.executable, "-m", "venv", str(venv_dir)], check=True
        )


def test_ensure_venv_skips_when_exists(tmp_path, monkeypatch):
    venv_dir = tmp_path / ".venv"
    venv_dir.mkdir()
    monkeypatch.setattr(setup_mod, "VENV_DIR", venv_dir)

    with patch("subprocess.run") as mock_run:
        setup_mod.ensure_venv()
        mock_run.assert_not_called()


def test_install_python_deps_uses_venv(tmp_path, monkeypatch):
    venv_dir = tmp_path / ".venv"
    venv_dir.mkdir()
    monkeypatch.setattr(setup_mod, "VENV_DIR", venv_dir)
    monkeypatch.setattr("platform.system", lambda: "Linux")
    expected_python = str(venv_dir / "bin" / "python")

    with patch("subprocess.run") as mock_run:
        setup_mod.install_python_deps()
        mock_run.assert_called_once_with(
            [expected_python, "-m", "pip", "install", "-r", str(setup_mod.REQUIREMENTS)],
            check=True,
        )
