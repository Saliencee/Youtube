from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import List

from config import CONFIG

logger = logging.getLogger(__name__)

@dataclass(frozen=True)
class TranscriptSegment:
    start: float
    end: float
    text: str

@dataclass(frozen=True)
class Transcript:
    video_id: str
    segments: List[TranscriptSegment]

    def stable_hash(self) -> str:
        payload = "|".join(f"{s.start:.2f}-{s.end:.2f}:{s.text}" for s in self.segments)
        return hashlib.sha1(payload.encode("utf-8")).hexdigest()

def transcribe(video_id: str, media_path: Path, transcripts_dir: Path) -> Transcript:
    """
    Whisper ASR transcription with caching to disk.
    """
    transcripts_dir.mkdir(parents=True, exist_ok=True)
    transcript_path = transcripts_dir / f"{video_id}.json"

    if transcript_path.exists():
        with transcript_path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        segments = [TranscriptSegment(**seg) for seg in data["segments"]]
        return Transcript(video_id=video_id, segments=segments)

    logger.info("Transcribing %s with Whisper model %s", media_path, CONFIG.whisper_model)
    try:
        import whisper
    except ImportError as exc:
        raise RuntimeError("Whisper not installed. Run: pip install openai-whisper") from exc

    model = whisper.load_model(CONFIG.whisper_model)
    result = model.transcribe(str(media_path), fp16=False)
    segments = [
        TranscriptSegment(start=seg["start"], end=seg["end"], text=seg["text"].strip())
        for seg in result.get("segments", [])
    ]
    transcript = Transcript(video_id=video_id, segments=segments)
    with transcript_path.open("w", encoding="utf-8") as f:
        json.dump(
            {"video_id": video_id, "segments": [s.__dict__ for s in transcript.segments]},
            f,
            ensure_ascii=True,
            indent=2,
        )
    return transcript