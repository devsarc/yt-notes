#!/usr/bin/env python3
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from utils import out, err, load_config, MODELS_DIR, parse_json_arg, read_json_file

FRAME_TYPE_PROMPTS = [
    "a presentation slide with text and bullet points",
    "a code editor or IDE showing source code",
    "a terminal or command line with text output",
    "an architecture or system diagram",
    "a person talking to the camera",
    "a whiteboard with handwritten content",
    "other video content",
]
FRAME_TYPES = [
    "presentation_slide", "code_editor", "terminal_output",
    "architecture_diagram", "talking_head", "whiteboard", "other",
]

# Frame types that are worth embedding in the note — visually rich content
EMBED_TYPES = {"presentation_slide", "code_editor", "terminal_output",
               "architecture_diagram", "whiteboard"}


def cosine_similarity(a: list[float], b: list[float]) -> float:
    a_arr = np.array(a, dtype=np.float32)
    b_arr = np.array(b, dtype=np.float32)
    denom = np.linalg.norm(a_arr) * np.linalg.norm(b_arr)
    if denom == 0:
        return 0.0
    return float(np.dot(a_arr, b_arr) / denom)


def pick_type_from_probs(probs: list[float], types: list[str]) -> str:
    return types[int(np.argmax(probs))]


def build_frame_result(frame: dict, frame_type: str, relevance: float,
                       nearest_segment: str, skip_types: list[str],
                       min_relevance: float, embed_min_relevance: float) -> dict:
    keep = True
    reason = None

    if frame_type in skip_types:
        keep = False
        reason = f"skip_type:{frame_type}"
    elif relevance < min_relevance:
        keep = False
        reason = "below_threshold"

    embed = (keep
             and frame_type in EMBED_TYPES
             and relevance >= embed_min_relevance)

    return {
        "path": frame["path"],
        "timestamp_ms": frame["timestamp_ms"],
        "timestamp_ts": frame.get("timestamp_ts", ""),
        "type": frame_type,
        "relevance": round(relevance, 4),
        "keep": keep,
        "embed": embed,
        "reason": reason,
        "nearest_segment": nearest_segment,
    }


def select_diverse_top_n(frames: list[dict], embeddings: dict[str, list[float]],
                         n: int, min_diversity: float) -> list[dict]:
    """Greedy diversity selection: sort by relevance, keep a frame only if its
    image embedding is sufficiently different from all already-kept frames."""
    candidates = sorted(
        [f for f in frames if f["keep"]],
        key=lambda f: f["relevance"],
        reverse=True,
    )
    selected: list[dict] = []
    selected_vecs: list[np.ndarray] = []

    for frame in candidates:
        vec = np.array(embeddings[frame["path"]], dtype=np.float32)
        if selected_vecs:
            sims = [float(np.dot(vec, sv)) for sv in selected_vecs]
            if max(sims) > (1.0 - min_diversity):
                continue  # too similar to an already-kept frame
        selected.append(frame)
        selected_vecs.append(vec)
        if len(selected) >= n:
            break

    return selected


def write_metadata(frames: list[dict], params: dict) -> None:
    """Write frames_metadata.json into the assets directory alongside the frames."""
    paths = [Path(f["path"]) for f in frames if f.get("path")]
    if not paths:
        return
    assets_dir = paths[0].parent
    metadata = {
        "scored_at": datetime.now(timezone.utc).isoformat(),
        "clip_model": params["clip_model"],
        "device": params["device"],
        "min_relevance": params["min_relevance"],
        "min_diversity": params["min_diversity"],
        "max_frames": params["max_frames"],
        "frames": [
            {
                "filename": Path(f["path"]).name,
                "timestamp_ms": f["timestamp_ms"],
                "timestamp_ts": f.get("timestamp_ts", ""),
                "type": f["type"],
                "relevance": f["relevance"],
                "keep": f["keep"],
                "embed": f.get("embed", False),
                "reason": f["reason"],
                "nearest_segment": f["nearest_segment"],
            }
            for f in frames
        ],
    }
    out_path = assets_dir / "frames_metadata.json"
    out_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print(f"Metadata written to {out_path}", file=sys.stderr)


def emit_result(frames: list[dict]) -> None:
    kept = sum(1 for f in frames if f["keep"])
    out({
        "ok": True,
        "frames": frames,
        "kept": kept,
        "dropped": len(frames) - kept,
    })


def load_clip_model(clip_model_id: str, device: str):
    import clip
    import torch
    if device == "mps":
        print("CLIP: MPS not supported, falling back to CPU", file=sys.stderr)
        device = "cpu"
    dev = torch.device(device)
    model, preprocess = clip.load(clip_model_id, device=dev, download_root=str(MODELS_DIR))
    return model, preprocess, dev


def score_frames(frames: list[dict], segments: list[dict], clip_model_id: str,
                 device: str, skip_types: list[str], min_relevance: float,
                 max_frames: int, min_diversity: float,
                 embed_min_relevance: float = 0.30) -> list[dict]:
    import clip
    import torch
    from PIL import Image

    model, preprocess, dev = load_clip_model(clip_model_id, device)

    type_tokens = clip.tokenize(FRAME_TYPE_PROMPTS).to(dev)
    segment_texts = [s["text"][:77] for s in segments]
    seg_tokens = clip.tokenize(segment_texts).to(dev)

    with torch.no_grad():
        type_feats = model.encode_text(type_tokens)
        seg_feats = model.encode_text(seg_tokens)
        type_feats /= type_feats.norm(dim=-1, keepdim=True)
        seg_feats /= seg_feats.norm(dim=-1, keepdim=True)

    results = []
    embeddings: dict[str, list[float]] = {}
    for frame in frames:
        img = preprocess(Image.open(frame["path"])).unsqueeze(0).to(dev)
        with torch.no_grad():
            img_feat = model.encode_image(img)
            img_feat /= img_feat.norm(dim=-1, keepdim=True)

        vec = img_feat.squeeze(0).cpu().numpy()
        embeddings[frame["path"]] = vec.tolist()

        type_sims = (img_feat @ type_feats.T).squeeze(0).cpu().numpy().tolist()
        frame_type = pick_type_from_probs(type_sims, FRAME_TYPES)

        seg_sims = (img_feat @ seg_feats.T).squeeze(0).cpu().numpy().tolist()
        best_seg_idx = int(np.argmax(seg_sims))
        relevance = float(seg_sims[best_seg_idx])
        nearest_segment = segments[best_seg_idx]["text"] if segments else ""

        results.append(build_frame_result(
            frame, frame_type, relevance, nearest_segment, skip_types,
            min_relevance, embed_min_relevance
        ))

    # Diversity-aware top-N selection
    top = select_diverse_top_n(results, embeddings, max_frames, min_diversity)
    top_paths = {f["path"] for f in top}
    for f in results:
        if f["keep"] and f["path"] not in top_paths:
            f["keep"] = False
            f["embed"] = False
            f["reason"] = "too_similar"

    return results


def _load_json_arg(inline: str | None, file_path: str | None, name: str) -> list:
    if file_path:
        return read_json_file(file_path, name)
    if inline:
        return parse_json_arg(inline, name)
    err(f"Must provide --{name} or --{name}-file")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--frames", help="JSON string of frame list")
    parser.add_argument("--frames-file", help="Path to JSON file of frame list")
    parser.add_argument("--segments", help="JSON string of transcript segments")
    parser.add_argument("--segments-file", help="Path to JSON file of transcript segments")
    parser.add_argument("--clip-model", default="ViT-B/32")
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--skip-types", default="talking_head,black_frame,duplicate")
    parser.add_argument("--min-relevance", type=float, default=0.25)
    parser.add_argument("--max-frames", type=int, default=20)
    parser.add_argument("--min-diversity", type=float, default=0.12,
                        help="Min cosine distance between kept frames (0=off, 0.12=default)")
    parser.add_argument("--embed-min-relevance", type=float, default=0.30,
                        help="Min relevance for a frame to be embedded in the note (must also be a visually rich type)")
    args = parser.parse_args()

    frames = _load_json_arg(args.frames, args.frames_file, "frames")
    segments = _load_json_arg(args.segments, args.segments_file, "segments")
    skip_types = [t.strip() for t in args.skip_types.split(",")]

    if not frames:
        err("No frames provided")

    results = score_frames(frames, segments, args.clip_model, args.device,
                           skip_types, args.min_relevance, args.max_frames,
                           args.min_diversity, args.embed_min_relevance)
    write_metadata(results, {
        "clip_model": args.clip_model,
        "device": args.device,
        "min_relevance": args.min_relevance,
        "min_diversity": args.min_diversity,
        "max_frames": args.max_frames,
        "embed_min_relevance": args.embed_min_relevance,
    })
    emit_result(results)


if __name__ == "__main__":
    main()
