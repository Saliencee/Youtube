from __future__ import annotations

import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Iterable, List

from dotenv import load_dotenv

from config import CONFIG
from db import ClipRecord, PipelineDB
from edit import render_clips
from ingest import ingest_videos
from logging_setup import configure_logging
from rate_limit import TokenBucket
from select_clips import select_clips
from transcribe import transcribe
from upload import UploadRequest, YouTubeUploader

logger = logging.getLogger(__name__)

def run_pipeline(urls: Iterable[str]) -> None:
    load_dotenv()
    configure_logging(CONFIG.log_path)
    db = PipelineDB(CONFIG.db_path)
    rate_limiter = TokenBucket.per_minute(capacity=60, per_minute=60)
    uploader = YouTubeUploader(db=db, bucket=rate_limiter)

    ingested = ingest_videos(urls, CONFIG.media_dir, db)

    for video in ingested:
        try:
            if not video.local_path.exists():
                logger.warning("Skipping %s; media file missing", video.url)
                continue

            transcript = transcribe(video.video_id, video.local_path, CONFIG.transcripts_dir)
            windows = select_clips(transcript, CONFIG.clip_min_seconds, CONFIG.clip_max_seconds)
            clips = render_clips(
                video.video_id, video.local_path, transcript, windows, CONFIG.renders_dir
            )

            transcript_hash = transcript.stable_hash()
            for clip_idx, clip in enumerate(clips):
                db.insert_clip(
                    ClipRecord(
                        clip_id=clip.clip_id,
                        video_id=video.video_id,
                        start_s=clip.start_s,
                        end_s=clip.end_s,
                        transcript_hash=transcript_hash,
                        status="rendered",
                    )
                )

                schedule_time = datetime.utcnow() + timedelta(
                    minutes=CONFIG.schedule_first_offset_minutes
                    + clip_idx * CONFIG.schedule_spacing_minutes
                )
                uploader.upload(
                    UploadRequest(
                        clip_id=clip.clip_id,
                        video_path=str(clip.path),
                        title=f"{clip.title_overlay} | {video.title}",
                        description="Auto-generated highlight.",
                        scheduled_at=schedule_time,
                    )
                )

            db.mark_video_processed(video.video_id, datetime.utcnow().isoformat())
        except Exception:
            logger.exception("Failed processing %s", video.url)

if __name__ == "__main__":
    default_urls: List[str] = [
        "https://www.youtube.com/watch?v=2MA2ayvx_So",
        "https://www.youtube.com/watch?v=ycPr5-27vSI",
    ]
    urls_path = Path("workspace/urls.txt")
    if urls_path.exists():
        urls = [line.strip() for line in urls_path.read_text().splitlines() if line.strip()]
    else:
        urls = default_urls
    run_pipeline(urls)