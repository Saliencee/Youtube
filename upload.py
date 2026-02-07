from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from config import CONFIG
from db import PipelineDB, UploadRecord
from rate_limit import TokenBucket

logger = logging.getLogger(__name__)

@dataclass(frozen=True)
class UploadRequest:
    clip_id: str
    video_path: str
    title: str
    description: str
    scheduled_at: Optional[datetime]

class YouTubeUploader:
    def __init__(self, db: PipelineDB, bucket: TokenBucket) -> None:
        self.db = db
        self.bucket = bucket
        self.token_path = CONFIG.workspace / "youtube_token.json"

    def upload(self, req: UploadRequest) -> UploadRecord:
        existing = self.db.get_upload(req.clip_id)
        if existing and existing.status in {"uploaded", "scheduled"}:
            logger.info("Upload already exists for %s", req.clip_id)
            return existing

        self.bucket.take(cost=1.0)
        youtube_video_id = _upload_to_youtube(req, token_path=self.token_path)
        scheduled_at = req.scheduled_at.isoformat() if req.scheduled_at else None
        status = "scheduled" if req.scheduled_at else "uploaded"
        record = UploadRecord(
            clip_id=req.clip_id,
            youtube_video_id=youtube_video_id,
            scheduled_at=scheduled_at,
            status=status,
        )
        self.db.upsert_upload(record)
        logger.info("Uploaded %s as %s", req.clip_id, youtube_video_id)
        return record

def _get_credentials(token_path: Path):
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
    except ImportError as exc:
        raise RuntimeError(
            "Google API client not installed. Run: pip install google-api-python-client "
            "google-auth google-auth-oauthlib"
        ) from exc

    client_secrets = os.getenv(CONFIG.youtube_client_secrets_env)
    if not client_secrets:
        raise RuntimeError("Missing client secrets. Set YOUTUBE_CLIENT_SECRETS env var.")

    scopes = ["https://www.googleapis.com/auth/youtube.upload"]
    creds = None
    if token_path.exists():
        creds = Credentials.from_authorized_user_file(str(token_path), scopes=scopes)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(client_secrets, scopes=scopes)
            creds = flow.run_local_server(port=0)
        token_path.parent.mkdir(parents=True, exist_ok=True)
        token_path.write_text(creds.to_json(), encoding="utf-8")
    return creds

def _upload_to_youtube(req: UploadRequest, token_path: Path) -> str:
    try:
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaFileUpload
    except ImportError as exc:
        raise RuntimeError(
            "Google API client not installed. Run: pip install google-api-python-client"
        ) from exc

    creds = _get_credentials(token_path)
    youtube = build("youtube", "v3", credentials=creds)

    status = {
        "privacyStatus": CONFIG.upload_privacy_status,
    }
    if req.scheduled_at:
        publish_at = req.scheduled_at
        if publish_at.tzinfo is None:
            publish_at = publish_at.replace(tzinfo=timezone.utc)
        status["privacyStatus"] = "private"
        status["publishAt"] = publish_at.isoformat()

    body = {
        "snippet": {
            "title": req.title,
            "description": req.description,
            "categoryId": CONFIG.upload_category_id,
        },
        "status": status,
    }

    media = MediaFileUpload(req.video_path, resumable=True, chunksize=-1)
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    response = None
    while response is None:
        _, response = request.next_chunk()
    return response["id"]