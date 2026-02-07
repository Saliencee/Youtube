from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Optional

@dataclass(frozen=True)
class VideoRecord:
    video_id: str
    url: str
    title: str
    processed_at: Optional[str]

@dataclass(frozen=True)
class ClipRecord:
    clip_id: str
    video_id: str
    start_s: float
    end_s: float
    transcript_hash: str
    status: str

@dataclass(frozen=True)
class UploadRecord:
    clip_id: str
    youtube_video_id: Optional[str]
    scheduled_at: Optional[str]
    status: str

class PipelineDB:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path)

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS videos (
                    video_id TEXT PRIMARY KEY,
                    url TEXT NOT NULL,
                    title TEXT NOT NULL,
                    processed_at TEXT
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS clips (
                    clip_id TEXT PRIMARY KEY,
                    video_id TEXT NOT NULL,
                    start_s REAL NOT NULL,
                    end_s REAL NOT NULL,
                    transcript_hash TEXT NOT NULL,
                    status TEXT NOT NULL,
                    UNIQUE(video_id, start_s, end_s, transcript_hash)
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS uploads (
                    clip_id TEXT PRIMARY KEY,
                    youtube_video_id TEXT,
                    scheduled_at TEXT,
                    status TEXT NOT NULL
                )
                """
            )

    def upsert_video(self, video_id: str, url: str, title: str) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO videos (video_id, url, title, processed_at)
                VALUES (?, ?, ?, NULL)
                ON CONFLICT(video_id) DO UPDATE SET url=excluded.url, title=excluded.title
                """,
                (video_id, url, title),
            )

    def mark_video_processed(self, video_id: str, processed_at: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE videos SET processed_at=? WHERE video_id=?",
                (processed_at, video_id),
            )

    def get_video(self, video_id: str) -> Optional[VideoRecord]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT video_id, url, title, processed_at FROM videos WHERE video_id=?",
                (video_id,),
            ).fetchone()
            if not row:
                return None
            return VideoRecord(*row)

    def insert_clip(self, clip: ClipRecord) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO clips
                (clip_id, video_id, start_s, end_s, transcript_hash, status)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    clip.clip_id,
                    clip.video_id,
                    clip.start_s,
                    clip.end_s,
                    clip.transcript_hash,
                    clip.status,
                ),
            )

    def update_clip_status(self, clip_id: str, status: str) -> None:
        with self._connect() as conn:
            conn.execute("UPDATE clips SET status=? WHERE clip_id=?", (status, clip_id))

    def list_pending_clips(self, video_id: str) -> Iterable[ClipRecord]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT clip_id, video_id, start_s, end_s, transcript_hash, status
                FROM clips
                WHERE video_id=? AND status IN ('new', 'rendered')
                """,
                (video_id,),
            ).fetchall()
            return [ClipRecord(*row) for row in rows]

    def upsert_upload(self, upload: UploadRecord) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO uploads (clip_id, youtube_video_id, scheduled_at, status)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(clip_id) DO UPDATE SET
                    youtube_video_id=excluded.youtube_video_id,
                    scheduled_at=excluded.scheduled_at,
                    status=excluded.status
                """,
                (
                    upload.clip_id,
                    upload.youtube_video_id,
                    upload.scheduled_at,
                    upload.status,
                ),
            )

    def get_upload(self, clip_id: str) -> Optional[UploadRecord]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT clip_id, youtube_video_id, scheduled_at, status FROM uploads WHERE clip_id=?",
                (clip_id,),
            ).fetchone()
            if not row:
                return None
            return UploadRecord(*row)