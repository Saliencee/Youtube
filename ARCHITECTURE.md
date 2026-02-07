## Architecture Overview

This pipeline turns long-form podcast episodes into multiple short-form vertical clips
with captions and scheduled uploads.

### Components
- **Ingest**: Fetch video metadata + media using official APIs or creator-provided files.
- **Transcribe**: ASR to produce timestamped transcript segments.
- **Select Clips**: LLM-based highlight selection on transcript timestamps.
- **Edit**: 9:16 vertical crop, punch-ins, captions, title overlay, and export.
- **Upload/Schedule**: YouTube Data API upload with scheduling.
- **DB**: Tracks processed videos, clips, and uploads for idempotency.
- **Orchestrator**: Runs the stages and handles retries, logging, and rate limits.

### Data Flow
`URLs -> ingest -> transcript -> clip selection -> edit -> upload/schedule -> db`

### Idempotency
- Stable `video_id` derived from URL.
- Unique clip signature uses `(video_id, start_s, end_s, transcript_hash)`.
- Upload records keyed by `clip_id` to avoid duplicate uploads.

### Rate Limiting
- Token bucket per API client.
- Retries should use exponential backoff and jitter.

### Scaling Later
- Extract each stage into a worker and queue (e.g., Redis/SQS).
- Store media/transcripts in object storage (S3/GCS).
- Move DB to Postgres and add distributed locks for clip creation.
