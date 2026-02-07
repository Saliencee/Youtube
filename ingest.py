from __future__ import annotations

import hashlib
import json
import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Optional
from urllib.parse import parse_qs, urlparse

import requests

from config import CONFIG
from db import PipelineDB

logger = logging.getLogger(__name__)

@dataclass(frozen=True)
class IngestedVideo:
    video_id: str
    url: str
    title: str
    local_path: Path

def _stable_id(url: str) -> str:
    return hashlib.sha1(url.encode("utf-8")).hexdigest()

def _parse_youtube_id(url: str) -> Optional[str]:
    parsed = urlparse(url)
    if parsed.netloc in {"youtu.be"}:
        return parsed.path.lstrip("/") or None
    if parsed.netloc.endswith("youtube.com"):
        qs = parse_qs(parsed.query)
        return (qs.get("v") or [None])[0]
    return None

def _fetch_youtube_title(video_id: str) -> Optional[str]:
    api_key = os.getenv(CONFIG.youtube_api_key_env)
    if not api_key:
        return None
    url = "https://www.googleapis.com/youtube/v3/videos"
    params = {"part": "snippet", "id": video_id, "key": api_key}
    resp = requests.get(url, params=params, timeout=30)
    if resp.status_code != 200:
        logger.warning("YouTube API error: %s", resp.text)
        return None
    data = resp.json()
    items = data.get("items", [])
    if not items:
        return None
    return items[0]["snippet"]["title"]

def _load_ingest_map() -> dict:
    if not CONFIG.ingest_map_path.exists():
        return {}
    with CONFIG.ingest_map_path.open("r", encoding="utf-8") as f:
        return json.load(f)

def ingest_videos(urls: Iterable[str], media_dir: Path, db: PipelineDB) -> List[IngestedVideo]:
    """
    Placeholder ingest that expects files already available locally or
    downloadable via an official API or creator-provided files.
    """
    media_dir.mkdir(parents=True, exist_ok=True)
    results: List[IngestedVideo] = []

    ingest_map = _load_ingest_map()
    creator_media_dir = os.getenv(CONFIG.creator_media_dir_env)
    creator_media_dir_path = Path(creator_media_dir) if creator_media_dir else None

    for url in urls:
        url_video_id = _parse_youtube_id(url)
        stable_id = _stable_id(url)
        video_id = url_video_id or stable_id
        title = _fetch_youtube_title(video_id) or f"Video {video_id[:8]}"

        mapped_path = ingest_map.get(url) or ingest_map.get(video_id)
        if mapped_path:
            local_path = Path(mapped_path)
        elif creator_media_dir_path:
            local_path = creator_media_dir_path / f"{video_id}.mp4"
        else:
            local_path = media_dir / f"{video_id}.mp4"

        db.upsert_video(video_id, url, title)

        if not local_path.exists():
            logger.info("Media missing for %s (expected at %s)", url, local_path)
        results.append(IngestedVideo(video_id=video_id, url=url, title=title, local_path=local_path))

    return results