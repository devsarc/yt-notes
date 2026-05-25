#!/usr/bin/env python3
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from utils import out, err, get_video_cache_dir, load_config

DEVICE_PROFILES = {
    "cuda": {"device": "cuda", "compute_type": "float16"},
    "mps":  {"device": "mps",  "compute_type": "float32"},
    "cpu":  {"device": "cpu",  "compute_type": "int8"},
}

LANGUAGE_CODES: dict[str, str] = {
    "english": "en", "spanish": "es", "french": "fr", "german": "de",
    "italian": "it", "portuguese": "pt", "dutch": "nl", "russian": "ru",
    "japanese": "ja", "korean": "ko", "chinese": "zh", "arabic": "ar",
    "hindi": "hi", "turkish": "tr", "polish": "pl", "swedish": "sv",
}


def seconds_to_srt_ts(seconds: float) -> str:
    total_ms = int(round(seconds * 1000))
    h, rem = divmod(total_ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1_000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def segments_to_srt(segments: list[dict]) -> str:
    lines = []
    for i, seg in enumerate(segments, 1):
        start = seconds_to_srt_ts(seg["start"])
        end = seconds_to_srt_ts(seg["end"])
        lines.append(f"{i}\n{start} --> {end}\n{seg['text'].strip()}\n")
    return "\n".join(lines)


def normalize_api_segments(raw: list[dict]) -> list[dict]:
    return [
        {"start": s["start"], "end": s["start"] + s.get("duration", 0), "text": s["text"]}
        for s in raw
    ]


def get_whisper_profile(device: str) -> dict:
    return DEVICE_PROFILES.get(device, DEVICE_PROFILES["cpu"])


def emit_result(srt_path: Path, json_path: Path, segments: list[dict],
                duration_seconds: float, method: str, cached: bool,
                note_dir: Path | None = None) -> None:
    srt_path.write_text(segments_to_srt(segments), encoding="utf-8")
    json_path.write_text(json.dumps(segments), encoding="utf-8")
    result = {
        "ok": True,
        "transcript_path": srt_path.as_posix(),
        "segments_path": json_path.as_posix(),
        "segment_count": len(segments),
        "duration_seconds": duration_seconds,
        "method": method,
        "fallback_used": method == "whisper",
        "cached": cached,
    }
    if note_dir:
        import shutil
        note_dir.mkdir(parents=True, exist_ok=True)
        note_srt = note_dir / "transcript.srt"
        shutil.copy2(srt_path, note_srt)
        result["note_transcript_path"] = note_srt.as_posix()
    out(result)


def transcribe_youtube(video_id: str, language: str, cache_dir: Path) -> list[dict] | None:
    try:
        from youtube_transcript_api import YouTubeTranscriptApi
        raw = YouTubeTranscriptApi.get_transcript(video_id, languages=[language, "en"])
        return normalize_api_segments(raw)
    except Exception:
        return None


def transcribe_whisper(audio_path: Path, model_name: str, device: str) -> list[dict]:
    from faster_whisper import WhisperModel
    profile = get_whisper_profile(device)
    model = WhisperModel(model_name, **profile)
    segments, info = model.transcribe(str(audio_path), vad_filter=True, word_timestamps=False)
    return [{"start": s.start, "end": s.end, "text": s.text} for s in segments]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--video-id", required=True)
    parser.add_argument("--video-path", default=None)
    parser.add_argument("--language", default="english")
    parser.add_argument("--whisper-model", default="distil-large-v3")
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--cache-transcript", action="store_true")
    parser.add_argument("--note-dir", default=None,
                        help="If provided, copy transcript.srt into this directory")
    args = parser.parse_args()

    note_dir = Path(args.note_dir) if args.note_dir else None
    cache_dir = get_video_cache_dir(args.video_id)
    srt_path = cache_dir / "transcript.srt"
    json_path = cache_dir / "transcript.json"

    if args.cache_transcript and srt_path.exists() and json_path.exists():
        segments = json.loads(json_path.read_text())
        emit_result(srt_path, json_path, segments,
                    duration_seconds=segments[-1]["end"] if segments else 0,
                    method="cached", cached=True, note_dir=note_dir)
        return

    lang_lower = args.language.lower()
    lang_code = LANGUAGE_CODES.get(lang_lower, lang_lower[:2] if len(lang_lower) >= 2 else "en")
    segments = transcribe_youtube(args.video_id, lang_code, cache_dir)

    if segments:
        emit_result(srt_path, json_path, segments,
                    duration_seconds=segments[-1]["end"] if segments else 0,
                    method="youtube_captions", cached=False, note_dir=note_dir)
        return

    if not args.video_path:
        err("No YouTube captions and no video path provided for Whisper fallback",
            video_id=args.video_id)

    video_path = Path(args.video_path)
    if not video_path.exists():
        err(f"Video file not found: {video_path}")

    segments = transcribe_whisper(video_path, args.whisper_model, args.device)
    emit_result(srt_path, json_path, segments,
                duration_seconds=segments[-1]["end"] if segments else 0,
                method="whisper", cached=False, note_dir=note_dir)


if __name__ == "__main__":
    main()
