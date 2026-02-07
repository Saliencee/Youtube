## YouTube Shorts Automation

This is a fully automated pipeline that turns long-form podcast episodes into
multiple vertical shorts (9:16) with captions and scheduled uploads.

### Modules
- `ingest.py` — ingest URLs via official APIs or creator-provided files
- `transcribe.py` — ASR using Whisper or other providers
- `select_clips.py` — LLM-based highlight selection
- `edit.py` — 9:16 crop, punch-ins, captions, title overlay (ffmpeg/moviepy)
- `upload.py` — YouTube Data API upload + scheduling
- `db.py` — SQLite tracking for idempotency

### Setup
1. Install dependencies:
   - `pip install -r requirements.txt`
2. Install `ffmpeg` (required for editing and Whisper).
3. Set environment variables:
   - `YOUTUBE_API_KEY` (metadata fetch)
   - `YOUTUBE_CLIENT_SECRETS` (OAuth client secrets JSON)
   - `OPENAI_API_KEY` (LLM-based clip selection)
   - `CREATOR_MEDIA_DIR` (optional path to creator-provided files)
4. Optionally create `workspace/ingest_map.json` to map URL or video ID to a local file.
5. Run:
   - `python main.py`

The pipeline will read URLs from `workspace/urls.txt` if present; otherwise it
uses two default Joe Rogan episode URLs in `main.py`.

### Notes
- Idempotent by design (no duplicate uploads on re-run)
- Rate-limit aware (token bucket)
- Single-machine first; see `ARCHITECTURE.md` for scale-out notes

