from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from typing import List

from config import CONFIG
from rate_limit import TokenBucket
from transcribe import Transcript

logger = logging.getLogger(__name__)

@dataclass(frozen=True)
class ClipWindow:
    start_s: float
    end_s: float
    title: str
    reason: str

def _title_from_text(text: str) -> str:
    words = [w.strip() for w in text.replace("\n", " ").split() if w.strip()]
    return " ".join(words[:8]) if words else "Highlight"

def _chunk_segments(transcript: Transcript, max_duration_s: int) -> List[List]:
    if not transcript.segments:
        return []
    chunks: List[List] = []
    current: List = []
    chunk_start = transcript.segments[0].start
    for seg in transcript.segments:
        if seg.end - chunk_start > max_duration_s and current:
            chunks.append(current)
            current = []
            chunk_start = seg.start
        current.append(seg)
    if current:
        chunks.append(current)
    return chunks

def _llm_windows(transcript: Transcript, min_s: int, max_s: int) -> List[ClipWindow]:
    api_key = os.getenv(CONFIG.openai_api_key_env)
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY missing; cannot run LLM clip selection.")
    try:
        from openai import OpenAI
    except ImportError:
        raise RuntimeError("OpenAI SDK not installed. Run: pip install openai")

    client = OpenAI(api_key=api_key)
    bucket = TokenBucket.per_minute(
        capacity=CONFIG.openai_requests_per_minute,
        per_minute=CONFIG.openai_requests_per_minute,
    )
    windows: List[ClipWindow] = []
    request_count = 0
    for chunk in _chunk_segments(transcript, max_duration_s=1800):
        if request_count >= CONFIG.openai_max_requests_per_run:
            logger.info("Reached max OpenAI requests per run; stopping selection")
            break
        bucket.take(cost=1.0)
        text = "\n".join(f"{s.start:.2f}-{s.end:.2f} {s.text}" for s in chunk)
        prompt = (
            "You are selecting short-form highlights from a podcast transcript.\n"
            f"Return 2-4 clip windows between {min_s}s and {max_s}s.\n"
            "Output strict JSON: [{\"start_s\":0.0,\"end_s\":0.0,\"title\":\"...\",\"reason\":\"...\"}, ...]\n"
            "Use transcript timestamps to choose engaging moments.\n\n"
            "Transcript:\n"
            f"{text}\n"
        )
        response = client.responses.create(
            model=CONFIG.openai_model,
            input=prompt,
            temperature=0.2,
        )
        content = response.output_text
        request_count += 1
        try:
            raw = json.loads(content)
        except json.JSONDecodeError:
            raise RuntimeError("LLM returned non-JSON output; aborting selection.")

        for item in raw:
            try:
                start_s = float(item["start_s"])
                end_s = float(item["end_s"])
                title = str(item.get("title") or "Highlight")
                reason = str(item.get("reason") or "llm")
            except (KeyError, ValueError, TypeError):
                continue
            if end_s <= start_s or end_s - start_s < min_s or end_s - start_s > max_s:
                continue
            windows.append(ClipWindow(start_s=start_s, end_s=end_s, title=title, reason=reason))
    return windows

def select_clips(transcript: Transcript, min_s: int, max_s: int) -> List[ClipWindow]:
    """
    LLM-based highlight selection using transcript timestamps.
    """
    if not transcript.segments:
        return []
    windows = _llm_windows(transcript, min_s, max_s)
    logger.info("Selected %d clip windows", len(windows))
    return windows