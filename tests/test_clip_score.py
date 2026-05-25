import json
import sys
from pathlib import Path
from unittest.mock import patch, MagicMock
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import clip_score


FRAME_TYPES = ["presentation_slide", "code_editor", "terminal_output",
               "architecture_diagram", "talking_head", "whiteboard", "other"]


def test_classify_frame_returns_known_type():
    fake_probs = [0.1, 0.8, 0.05, 0.01, 0.01, 0.01, 0.02]
    result = clip_score.pick_type_from_probs(fake_probs, FRAME_TYPES)
    assert result == "code_editor"


def test_relevance_score_is_cosine_similarity():
    import numpy as np
    a = [1.0, 0.0, 0.0]
    b = [1.0, 0.0, 0.0]
    score = clip_score.cosine_similarity(a, b)
    assert score == pytest.approx(1.0)


def test_relevance_score_orthogonal():
    score = clip_score.cosine_similarity([1.0, 0.0], [0.0, 1.0])
    assert score == pytest.approx(0.0)


def test_build_frame_result_keep_and_embed_true():
    result = clip_score.build_frame_result(
        frame={"path": "f.jpg", "timestamp_ms": 1000, "timestamp_ts": "00:00:01"},
        frame_type="code_editor",
        relevance=0.82,
        nearest_segment="look at the code",
        skip_types=["talking_head"],
        min_relevance=0.25,
        embed_min_relevance=0.30,
    )
    assert result["keep"] is True
    assert result["embed"] is True
    assert result["type"] == "code_editor"
    assert result["relevance"] == pytest.approx(0.82)


def test_build_frame_result_keep_but_no_embed_low_relevance():
    # Passes keep threshold but not embed threshold
    result = clip_score.build_frame_result(
        frame={"path": "f.jpg", "timestamp_ms": 1000, "timestamp_ts": "00:00:01"},
        frame_type="architecture_diagram",
        relevance=0.27,
        nearest_segment="hello",
        skip_types=["talking_head"],
        min_relevance=0.25,
        embed_min_relevance=0.30,
    )
    assert result["keep"] is True
    assert result["embed"] is False


def test_build_frame_result_no_embed_non_visual_type():
    # "other" type is not in EMBED_TYPES even at high relevance
    result = clip_score.build_frame_result(
        frame={"path": "f.jpg", "timestamp_ms": 1000, "timestamp_ts": "00:00:01"},
        frame_type="other",
        relevance=0.90,
        nearest_segment="hello",
        skip_types=["talking_head"],
        min_relevance=0.25,
        embed_min_relevance=0.30,
    )
    assert result["keep"] is True
    assert result["embed"] is False


def test_build_frame_result_drop_below_threshold():
    result = clip_score.build_frame_result(
        frame={"path": "f.jpg", "timestamp_ms": 1000, "timestamp_ts": "00:00:01"},
        frame_type="other",
        relevance=0.10,
        nearest_segment="hello",
        skip_types=["talking_head"],
        min_relevance=0.25,
        embed_min_relevance=0.30,
    )
    assert result["keep"] is False
    assert result["embed"] is False
    assert result["reason"] == "below_threshold"


def test_build_frame_result_drop_skip_type():
    result = clip_score.build_frame_result(
        frame={"path": "f.jpg", "timestamp_ms": 1000, "timestamp_ts": "00:00:01"},
        frame_type="talking_head",
        relevance=0.80,
        nearest_segment="hello",
        skip_types=["talking_head"],
        min_relevance=0.25,
        embed_min_relevance=0.30,
    )
    assert result["keep"] is False
    assert result["embed"] is False
    assert result["reason"] == "skip_type:talking_head"


def test_select_top_n_by_relevance():
    frames = [
        {"keep": True, "relevance": 0.9, "path": "a.jpg"},
        {"keep": True, "relevance": 0.5, "path": "b.jpg"},
        {"keep": True, "relevance": 0.7, "path": "c.jpg"},
    ]
    # Orthogonal embeddings — all maximally diverse, so diversity filter won't drop any
    import numpy as np
    embeddings = {
        "a.jpg": [1.0, 0.0, 0.0],
        "b.jpg": [0.0, 1.0, 0.0],
        "c.jpg": [0.0, 0.0, 1.0],
    }
    top = clip_score.select_diverse_top_n(frames, embeddings, n=2, min_diversity=0.12)
    assert len(top) == 2
    paths = [f["path"] for f in top]
    assert "a.jpg" in paths
    assert "c.jpg" in paths


def test_emit_result_schema(capsys):
    frames = [
        {"path": "a.jpg", "timestamp_ms": 1000, "keep": True, "embed": True,
         "type": "code_editor", "relevance": 0.8, "reason": None, "nearest_segment": "test"},
        {"path": "b.jpg", "timestamp_ms": 2000, "keep": False, "embed": False,
         "type": "talking_head", "relevance": 0.1, "reason": "skip_type:talking_head",
         "nearest_segment": "hi"},
    ]
    clip_score.emit_result(frames)
    data = json.loads(capsys.readouterr().out)
    assert data["ok"] is True
    assert "frames" in data
    assert "kept" in data
    assert "dropped" in data
    assert data["kept"] == 1
    assert data["dropped"] == 1
