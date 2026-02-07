from __future__ import annotations

import logging
import subprocess
from functools import lru_cache
from dataclasses import dataclass
from pathlib import Path
from typing import List

from config import CONFIG
from select_clips import ClipWindow
from transcribe import Transcript

logger = logging.getLogger(__name__)

@dataclass(frozen=True)
class RenderedClip:
    clip_id: str
    path: Path
    start_s: float
    end_s: float
    title_overlay: str


def render_clips(
    video_id: str,
    media_path: Path,
    transcript: Transcript,
    windows: List[ClipWindow],
    renders_dir: Path,
) -> List[RenderedClip]:
    """
    ffmpeg-based edit pipeline: 9:16 crop, basic punch-in, burned captions,
    and a title overlay.
    """
    renders_dir.mkdir(parents=True, exist_ok=True)
    outputs: List[RenderedClip] = []

    for idx, window in enumerate(windows):
        clip_id = f"{video_id}_{idx:03d}_{int(window.start_s)}_{int(window.end_s)}"
        output_path = renders_dir / f"{clip_id}.mp4"
        srt_path = renders_dir / f"{clip_id}.srt"

        if not output_path.exists():
            logger.info(
                "Rendering %s from %.2fs to %.2fs",
                output_path,
                window.start_s,
                window.end_s,
            )
            _write_srt(transcript, window.start_s, window.end_s, srt_path)
            _run_ffmpeg(
                media_path=media_path,
                output_path=output_path,
                srt_path=srt_path,
                title=window.title,
                start_s=window.start_s,
                end_s=window.end_s,
            )

        outputs.append(
            RenderedClip(
                clip_id=clip_id,
                path=output_path,
                start_s=window.start_s,
                end_s=window.end_s,
                title_overlay=window.title,
            )
        )

    return outputs

def _format_srt_timestamp(seconds: float) -> str:
    ms = int(seconds * 1000)
    h = ms // 3_600_000
    m = (ms % 3_600_000) // 60_000
    s = (ms % 60_000) // 1000
    ms = ms % 1000
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

def _write_srt(transcript: Transcript, start_s: float, end_s: float, out_path: Path) -> None:
    lines: List[str] = []
    idx = 1
    for seg in transcript.segments:
        if seg.end <= start_s or seg.start >= end_s:
            continue
        s = max(seg.start, start_s) - start_s
        e = min(seg.end, end_s) - start_s
        if e <= s:
            continue
        lines.append(str(idx))
        lines.append(f"{_format_srt_timestamp(s)} --> {_format_srt_timestamp(e)}")
        lines.append(seg.text.strip())
        lines.append("")
        idx += 1
    out_path.write_text("\n".join(lines), encoding="utf-8")

def _ffmpeg_escape_filter_value(value: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace(",", "\\,")
        .replace("'", "\\'")
        .replace("[", "\\[")
        .replace("]", "\\]")
        .replace(" ", "\\ ")
    )

def _ffmpeg_escape_drawtext(value: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace(",", "\\,")
        .replace("'", "")
        .replace("\n", " ")
    )

def _run_ffmpeg(
    media_path: Path,
    output_path: Path,
    srt_path: Path,
    title: str,
    start_s: float,
    end_s: float,
) -> None:
    w = CONFIG.output_width
    h = CONFIG.output_height
    subtitles = _ffmpeg_escape_filter_value(str(srt_path))
    title_safe = _ffmpeg_escape_drawtext(title.strip())
    font_path = _ffmpeg_escape_filter_value(str(CONFIG.title_font_path))
    style = _ffmpeg_escape_filter_value(
        f"FontName=Arial,FontSize={CONFIG.caption_font_size},"
        f"PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,"
        f"Outline={CONFIG.caption_outline_width}"
    )

    base_chain = (
        f"scale={w}:{h}:force_original_aspect_ratio=increase,"
        f"crop={w}:{h},"
        f"setsar=1"
    )
    if _has_ffmpeg_filter("subtitles"):
        base_chain += f",subtitles=filename={subtitles}:force_style={style}"
    else:
        logger.warning("ffmpeg subtitles filter not available; skipping burned captions")

    if _has_ffmpeg_filter("drawtext"):
        filter_chain = (
            f"{base_chain},"
            f"drawtext=fontfile={font_path}:"
            f"text={title_safe}:x=(w-text_w)/2:y=40:"
            f"fontsize={CONFIG.title_font_size}:"
            f"fontcolor={CONFIG.title_font_color}:"
            f"box=1:boxcolor={CONFIG.title_box_color}:boxborderw=20"
        )
    else:
        logger.warning("ffmpeg drawtext filter not available; skipping title overlay")
        filter_chain = base_chain

    cmd = [
        "ffmpeg",
        "-y",
        "-ss",
        f"{start_s:.3f}",
        "-to",
        f"{end_s:.3f}",
        "-i",
        str(media_path),
        "-vf",
        filter_chain,
        "-c:v",
        "libx264",
        "-preset",
        "fast",
        "-crf",
        "20",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-pix_fmt",
        "yuv420p",
        str(output_path),
    ]
    subprocess.run(cmd, check=True)

@lru_cache(maxsize=1)
def _has_ffmpeg_filter(name: str) -> bool:
    try:
        result = subprocess.run(
            ["ffmpeg", "-hide_banner", "-filters"],
            check=True,
            capture_output=True,
            text=True,
        )
    except (subprocess.CalledProcessError, FileNotFoundError):
        return False
    return f" {name} " in result.stdout