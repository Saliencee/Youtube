from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

@dataclass(frozen=True)
class Config:
    workspace: Path = Path("workspace")
    media_dir: Path = Path("workspace/media")
    transcripts_dir: Path = Path("workspace/transcripts")
    clips_dir: Path = Path("workspace/clips")
    renders_dir: Path = Path("workspace/renders")
    db_path: Path = Path("workspace/pipeline.db")
    log_path: Path = Path("workspace/pipeline.log")

    # Clip settings
    clip_min_seconds: int = 30
    clip_max_seconds: int = 90
    target_aspect: str = "9:16"
    output_width: int = 1080
    output_height: int = 1920
    title_font_path: Path = Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf")
    caption_font_path: Path = Path("/System/Library/Fonts/Supplemental/Arial.ttf")
    caption_font_size: int = 36
    title_font_size: int = 64
    title_box_color: str = "black@0.6"
    title_font_color: str = "white"
    caption_font_color: str = "white"
    caption_outline_color: str = "black"
    caption_outline_width: int = 2

    # External APIs (fill via env vars or config file)
    youtube_api_key_env: str = "YOUTUBE_API_KEY"
    youtube_client_secrets_env: str = "YOUTUBE_CLIENT_SECRETS"
    openai_api_key_env: str = "OPENAI_API_KEY"
    openai_model: str = "gpt-4o-mini"
    openai_requests_per_minute: int = 10
    openai_max_requests_per_run: int = 6
    whisper_model: str = "medium"
    creator_media_dir_env: str = "CREATOR_MEDIA_DIR"
    ingest_map_path: Path = Path("workspace/ingest_map.json")

    # Upload scheduling
    schedule_first_offset_minutes: int = 60
    schedule_spacing_minutes: int = 120
    upload_privacy_status: str = "private"
    upload_category_id: str = "22"


CONFIG = Config()