#!/usr/bin/env python3
"""Helper CLI for the Antigravity `gemini-web-vision` skill.

Pure Python 3 standard-library utility (zero external packages required):
- inspect       : Check local image/video metadata and Gemini Web suitability.
- prompt        : Build a task-specific Gemini Web prompt (Markdown / JSON / Hybrid).
- stage         : Stage media safely into <artifact-dir>/browser_sandbox/uploads/<file>.
- validate      : Validate a saved Gemini Web response for completeness/schema.
- cache         : Fast fingerprint-based local cache (`list`, `lookup`, `save`, `clear`).
- prepare-video : Optional lightweight 720p copy via ffmpeg for huge videos (--dry-run supported).
- self-test     : Run safe local verification without network or real user data.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Ensure UTF-8 output on Windows PowerShell consoles
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

IMAGE_EXTENSIONS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".gif",
    ".bmp",
    ".heic",
    ".heif",
}

VIDEO_EXTENSIONS = {
    ".mp4",
    ".mov",
    ".webm",
    ".mkv",
    ".avi",
    ".m4v",
    ".mpeg",
    ".mpg",
    ".wmv",
}

PREFERRED_WEB_VIDEO_EXTS = {".mp4", ".mov", ".webm"}

MAX_RECOMMENDED_IMAGE_MB = 20
MAX_RECOMMENDED_VIDEO_MB = 250
HARD_WARNING_VIDEO_MB = 500
MAX_RECOMMENDED_VIDEO_MIN = 45

VALID_TASKS = (
    "video-summary",
    "video-edit-qa",
    "ui-bug",
    "image-analysis",
    "ocr-extract",
    "compare",
    "custom",
)

VALID_FORMATS = ("markdown", "json", "hybrid")

REQUIRED_JSON_KEYS = (
    "media_type",
    "summary",
    "task_answer",
    "timeline_or_regions",
    "key_findings",
    "extracted_text",
    "uncertainties_and_gaps",
    "confidence",
)


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def get_default_cache_root() -> Path:
    env_dir = os.environ.get("AI_VISION_CACHE_DIR")
    if env_dir:
        return Path(env_dir).expanduser().resolve()
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        return Path(local_app_data) / "AI-Vision" / "cache"
    return Path.home() / ".ai-vision" / "cache"


def human_size(size_bytes: int) -> str:
    units = ["B", "KB", "MB", "GB"]
    val = float(size_bytes)
    for unit in units:
        if val < 1024.0 or unit == units[-1]:
            return f"{val:.2f} {unit}" if unit != "B" else f"{int(val)} B"
        val /= 1024.0
    return f"{size_bytes} B"


def format_duration(seconds: float) -> str:
    total = max(0, int(round(seconds)))
    hrs, rem = divmod(total, 3600)
    mins, secs = divmod(rem, 60)
    if hrs > 0:
        return f"{hrs:02d}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


def fast_file_fingerprint(path: Path, chunk_size: int = 1024 * 1024) -> str:
    """Fast deterministic content fingerprint (size + first 1MB + last 1MB)."""
    resolved = path.expanduser().resolve()
    size = resolved.stat().st_size
    h = hashlib.sha256()
    h.update(str(size).encode("utf-8"))
    with resolved.open("rb") as f:
        head = f.read(chunk_size)
        h.update(head)
        if size > chunk_size:
            f.seek(max(0, size - chunk_size))
            tail = f.read(chunk_size)
            h.update(tail)
    return h.hexdigest()[:20]


def compute_cache_key(
    media_paths: list[Path],
    task: str,
    goal: str,
    fmt: str,
    lang: str,
) -> str:
    fps = sorted(fast_file_fingerprint(p) for p in media_paths)
    norm_goal = re.sub(r"\s+", " ", goal.strip().lower())
    payload = json.dumps(
        {
            "fps": fps,
            "task": task,
            "goal": norm_goal,
            "fmt": fmt,
            "lang": lang,
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:24]


def cache_entry_paths(cache_root: Path, cache_key: str) -> tuple[Path, Path]:
    return cache_root / f"{cache_key}.meta.json", cache_root / f"{cache_key}.txt"


def cache_lookup(cache_root: Path, cache_key: str) -> dict[str, Any]:
    meta_path, body_path = cache_entry_paths(cache_root, cache_key)
    if not meta_path.exists() or not body_path.exists():
        return {"hit": False, "cache_key": cache_key}
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    body = body_path.read_text(encoding="utf-8")
    return {
        "hit": True,
        "cache_key": cache_key,
        "meta": meta,
        "response_path": str(body_path),
        "response_text": body,
    }


def cache_save(
    cache_root: Path,
    cache_key: str,
    response_text: str,
    meta: dict[str, Any],
) -> dict[str, Any]:
    cache_root.mkdir(parents=True, exist_ok=True)
    meta_path, body_path = cache_entry_paths(cache_root, cache_key)
    enriched = dict(meta)
    enriched["cache_key"] = cache_key
    enriched["saved_at"] = now_iso()
    enriched["char_count"] = len(response_text)
    enriched["approx_tokens"] = max(1, len(response_text) // 4)
    body_path.write_text(response_text, encoding="utf-8")
    meta_path.write_text(json.dumps(enriched, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {
        "ok": True,
        "cache_key": cache_key,
        "meta_path": str(meta_path),
        "response_path": str(body_path),
    }


def cache_list(cache_root: Path) -> dict[str, Any]:
    if not cache_root.exists():
        return {"ok": True, "cache_root": str(cache_root), "count": 0, "entries": []}
    entries: list[dict[str, Any]] = []
    for meta_file in sorted(cache_root.glob("*.meta.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            meta = json.loads(meta_file.read_text(encoding="utf-8"))
            entries.append(meta)
        except Exception:
            continue
    return {
        "ok": True,
        "cache_root": str(cache_root),
        "count": len(entries),
        "entries": entries,
    }


def cache_clear(cache_root: Path) -> dict[str, Any]:
    if not cache_root.exists():
        return {"ok": True, "removed_files": 0}
    removed = 0
    for item in cache_root.iterdir():
        if item.is_file() and (item.name.endswith(".meta.json") or item.name.endswith(".txt")):
            item.unlink()
            removed += 1
    return {"ok": True, "cache_root": str(cache_root), "removed_files": removed}


def probe_with_ffprobe(path: Path) -> dict[str, Any] | None:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return None
    try:
        proc = subprocess.run(
            [
                ffprobe,
                "-v",
                "error",
                "-show_entries",
                "format=duration,bit_rate:stream=codec_type,codec_name,width,height,r_frame_rate",
                "-of",
                "json",
                str(path),
            ],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            return None
        data = json.loads(proc.stdout)
        fmt = data.get("format") or {}
        streams = data.get("streams") or []
        video_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
        audio_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
        duration_sec = float(fmt["duration"]) if fmt.get("duration") else None
        result: dict[str, Any] = {
            "ffprobe_available": True,
            "has_audio": audio_stream is not None,
        }
        if duration_sec is not None:
            result["duration_seconds"] = round(duration_sec, 2)
            result["duration_formatted"] = format_duration(duration_sec)
        if video_stream:
            result["width"] = video_stream.get("width")
            result["height"] = video_stream.get("height")
            result["video_codec"] = video_stream.get("codec_name")
        if audio_stream:
            result["audio_codec"] = audio_stream.get("codec_name")
        return result
    except Exception:
        return None


def inspect_media(file_path: Path) -> dict[str, Any]:
    resolved = file_path.expanduser().resolve()
    if not resolved.exists():
        return {"ok": False, "error": f"File not found: {resolved}"}
    if not resolved.is_file():
        return {"ok": False, "error": f"Path is not a file: {resolved}"}

    ext = resolved.suffix.lower()
    size_bytes = resolved.stat().st_size
    size_mb = size_bytes / (1024 * 1024)
    mime, _ = mimetypes.guess_type(str(resolved))

    if ext in IMAGE_EXTENSIONS:
        media_type = "image"
    elif ext in VIDEO_EXTENSIONS:
        media_type = "video"
    else:
        media_type = "unsupported"

    warnings: list[str] = []
    recommend_prepare = False
    if size_bytes == 0:
        warnings.append("File is empty (0 bytes).")
    if media_type == "unsupported":
        warnings.append(
            f"Extension '{ext or '(none)'}' is not in standard image/video lists; Gemini Web may reject it."
        )
    elif media_type == "image" and size_mb > MAX_RECOMMENDED_IMAGE_MB:
        warnings.append(
            f"Image is {size_mb:.1f} MB (> {MAX_RECOMMENDED_IMAGE_MB} MB); consider resizing before upload."
        )
    elif media_type == "video":
        if size_mb > HARD_WARNING_VIDEO_MB:
            warnings.append(
                f"Video is {size_mb:.1f} MB (> {HARD_WARNING_VIDEO_MB} MB); use `prepare-video` to create a lightweight 720p copy before uploading."
            )
            recommend_prepare = True
        elif size_mb > MAX_RECOMMENDED_VIDEO_MB:
            warnings.append(
                f"Video is {size_mb:.1f} MB (> {MAX_RECOMMENDED_VIDEO_MB} MB); creating a lightweight copy via `prepare-video` can speed up upload significantly."
            )
            recommend_prepare = True
        if ext not in PREFERRED_WEB_VIDEO_EXTS:
            warnings.append(
                f"Container '{ext}' may have lower compatibility on Gemini Web; MP4/MOV/WebM are preferred."
            )
            recommend_prepare = True

    probe = probe_with_ffprobe(resolved) if media_type in ("video", "image") and size_bytes > 0 else None
    if probe and probe.get("duration_seconds"):
        if probe["duration_seconds"] > MAX_RECOMMENDED_VIDEO_MIN * 60:
            warnings.append(
                f"Video duration is {probe['duration_formatted']} (> {MAX_RECOMMENDED_VIDEO_MIN} min); "
                "Gemini Web may summarize coarsely or require follow-up prompts by time range."
            )

    fingerprint = fast_file_fingerprint(resolved) if size_bytes > 0 else None

    return {
        "ok": True,
        "path": str(resolved),
        "filename": resolved.name,
        "extension": ext,
        "media_type": media_type,
        "mime_type": mime or "application/octet-stream",
        "size_bytes": size_bytes,
        "size_human": human_size(size_bytes),
        "fingerprint": fingerprint,
        "probe": probe,
        "recommend_prepare_video": recommend_prepare,
        "warnings": warnings,
        "recommended_default_format": "markdown",
    }


def prepare_lightweight_video(
    file_path: Path,
    output_path: Path,
    max_height: int = 720,
    crf: int = 28,
    fps: int | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Create a smaller MP4 copy for faster Gemini Web upload without modifying the original."""
    resolved_src = file_path.expanduser().resolve()
    if not resolved_src.exists() or not resolved_src.is_file():
        return {"ok": False, "error": f"Source video not found: {resolved_src}"}

    resolved_out = output_path.expanduser().resolve()
    if resolved_out == resolved_src:
        return {"ok": False, "error": "Output path must be different from source path (never overwrite original)."}

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return {"ok": False, "error": "ffmpeg is not installed or not in PATH."}

    vf_parts = [f"scale=-2:'min({max_height},ih)'"]
    if fps:
        vf_parts.append(f"fps={fps}")

    cmd = [
        ffmpeg,
        "-y",
        "-i",
        str(resolved_src),
        "-vf",
        ",".join(vf_parts),
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        str(crf),
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "96k",
        "-movflags",
        "+faststart",
        str(resolved_out),
    ]

    if dry_run:
        return {
            "ok": True,
            "dry_run": True,
            "source_path": str(resolved_src),
            "output_path": str(resolved_out),
            "command": cmd,
            "note": "Dry-run only: ffmpeg was NOT executed.",
        }

    resolved_out.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0 or not resolved_out.exists():
        return {
            "ok": False,
            "error": f"ffmpeg failed (code {proc.returncode}): {proc.stderr[-500:]}",
        }

    src_size = resolved_src.stat().st_size
    out_size = resolved_out.stat().st_size
    ratio = round((out_size / src_size) * 100, 1) if src_size > 0 else 100.0
    return {
        "ok": True,
        "dry_run": False,
        "source_path": str(resolved_src),
        "output_path": str(resolved_out),
        "source_size_human": human_size(src_size),
        "output_size_human": human_size(out_size),
        "size_percent_of_original": ratio,
    }


def sanitize_single_segment_filename(source_path: Path) -> str:
    """Create a safe single-segment ASCII filename suitable for browser_sandbox/uploads."""
    stem = source_path.stem
    ext = source_path.suffix.lower()

    stem = stem.replace("Đ", "D").replace("đ", "d")
    normalized = unicodedata.normalize("NFKD", stem)
    ascii_stem = normalized.encode("ascii", "ignore").decode("ascii")
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "_", ascii_stem).strip("_-")
    if not cleaned:
        cleaned = "media"
    cleaned = cleaned[:48]

    stat = source_path.stat()
    digest = hashlib.sha256(
        f"{source_path.resolve()}|{stat.st_size}|{stat.st_mtime_ns}".encode("utf-8")
    ).hexdigest()[:6]

    safe_ext = re.sub(r"[^a-z0-9.]", "", ext)
    return f"{cleaned}_{digest}{safe_ext}"


def stage_media(file_path: Path, artifact_dir: Path, dry_run: bool = False) -> dict[str, Any]:
    resolved_src = file_path.expanduser().resolve()
    if not resolved_src.exists() or not resolved_src.is_file():
        return {"ok": False, "error": f"Source file not found: {resolved_src}"}

    resolved_artifact = artifact_dir.expanduser().resolve()
    uploads_dir = resolved_artifact / "browser_sandbox" / "uploads"
    bare_filename = sanitize_single_segment_filename(resolved_src)
    dest_path = uploads_dir / bare_filename

    if "/" in bare_filename or "\\" in bare_filename or ".." in bare_filename:
        return {"ok": False, "error": f"Unsafe generated filename: {bare_filename}"}

    if not dry_run:
        uploads_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(resolved_src, dest_path)

    return {
        "ok": True,
        "dry_run": dry_run,
        "source_path": str(resolved_src),
        "staged_path": str(dest_path),
        "bare_filename": bare_filename,
        "size_bytes": resolved_src.stat().st_size,
        "size_human": human_size(resolved_src.stat().st_size),
        "note": (
            "Pass ONLY 'bare_filename' to the Antigravity browser subagent for "
            "setInputFiles / fileChooser.setFiles."
        ),
    }


def build_prompt(
    task: str,
    goal: str,
    fmt: str = "markdown",
    lang: str = "vi",
    media_type: str = "auto",
    file_count: int = 1,
) -> str:
    if task not in VALID_TASKS:
        raise ValueError(f"Unsupported task '{task}'. Choose from: {', '.join(VALID_TASKS)}")
    if fmt not in VALID_FORMATS:
        raise ValueError(f"Unsupported format '{fmt}'. Choose from: {', '.join(VALID_FORMATS)}")

    task_guides_vi = {
        "video-summary": (
            "Phân tích toàn bộ video theo trình tự thời gian (MM:SS - MM:SS). "
            "Với mỗi phân đoạn, ghi rõ cảnh quay/hành động chính, lời nói/âm thanh quan trọng, "
            "chữ xuất hiện trên màn hình và ý nghĩa đối với mục tiêu."
        ),
        "video-edit-qa": (
            "Đóng vai chuyên viên QC dựng phim/hậu kỳ. Soát từng phân đoạn (MM:SS) để phát hiện: "
            "lỗi cắt ghép (jump cut lỗi, khung đen, khung thừa), nhịp độ, lệch màu, chữ/phụ đề sai chính tả "
            "hoặc tràn lề/bị che, vấn đề âm thanh (nếu có). Phân loại danh sách cần sửa theo mức độ Cao/Trung bình/Thấp."
        ),
        "ui-bug": (
            "Phân tích video quay màn hình / giao diện để tái hiện lỗi phần mềm. "
            "Ghi rõ chuỗi thao tác theo mốc thời gian (MM:SS), ghi NGUYÊN VĂN mọi thông báo lỗi, toast, "
            "URL, tên nút/trường dữ liệu và trạng thái UI bất thường. Phân biệt rõ hành vi quan sát được và thời điểm lỗi xảy ra."
        ),
        "image-analysis": (
            "Phân tích chi tiết hình ảnh theo bố cục/vùng (Trên, Giữa, Dưới, Trái, Phải). "
            "Mô tả chính xác đối tượng, bố cục, màu sắc/trạng thái hiển thị, đọc nguyên văn chữ/nhãn/số liệu quan trọng "
            "và đánh giá trực tiếp theo mục tiêu."
        ),
        "ocr-extract": (
            "Trích xuất đầy đủ và chính xác văn bản, bảng biểu, slide, hóa đơn hoặc số liệu trong tệp đính kèm. "
            "Giữ nguyên cấu trúc (tiêu đề, gạch đầu dòng, bảng Markdown). Với video nhiều slide, ghi mốc MM:SS cho từng trang. "
            "Ghi `[Không rõ]` tại vị trí chữ/số bị mờ, tuyệt đối không tự đoán."
        ),
        "compare": (
            "So sánh trực tiếp các tệp đính kèm (Trước/Sau hoặc Phương án 1 vs 2...). "
            "Lập bảng đối chiếu rõ từng điểm khác biệt về bố cục, nội dung chữ, màu sắc, trạng thái UI hoặc khung hình; "
            "nêu rõ điểm cải thiện, lỗi mới phát sinh và kết luận."
        ),
        "custom": (
            "Tập trung giải quyết chính xác mục tiêu của người dùng dựa hoàn toàn trên bằng chứng trực quan "
            "và âm thanh (nếu là video) trong tệp đính kèm."
        ),
    }

    task_guides_en = {
        "video-summary": (
            "Analyze the video chronologically using MM:SS - MM:SS segments. "
            "For each segment, describe key visuals/actions, important speech/audio, on-screen text, and relevance to the goal."
        ),
        "video-edit-qa": (
            "Act as a post-production QC reviewer. Inspect segments (MM:SS) for bad cuts, black/stray frames, "
            "pacing issues, color mismatches, caption typos/safe-zone overlaps, and audio issues. "
            "List actionable fixes with High/Medium/Low priority and exact timestamps."
        ),
        "ui-bug": (
            "Analyze the screen recording / UI media to reproduce a software issue. "
            "Log user actions chronologically (MM:SS), transcribe error messages, toasts, URLs, labels verbatim, "
            "and pinpoint the exact timestamp and observable symptom."
        ),
        "image-analysis": (
            "Inspect the image systematically by region (Top, Center, Bottom, Left, Right). "
            "Describe visible elements, layout/visual states, transcribe key text/numbers verbatim, and answer the goal directly."
        ),
        "ocr-extract": (
            "Faithfully extract all visible text, tables, slides, or chart values while preserving structure. "
            "For multi-slide videos, include MM:SS timestamps per slide. Mark unreadable text as `[Unclear]` instead of guessing."
        ),
        "compare": (
            "Compare the attached files directly (Before/After or Variant A vs B). "
            "List every concrete difference in layout, text, visual state, or frames in a structured comparison table and summarize regressions/improvements."
        ),
        "custom": (
            "Focus directly on the user's goal using only verifiable visual and audio evidence from the attached media."
        ),
    }

    multi_note_vi = f" (gồm {file_count} tệp đính kèm)" if file_count > 1 else ""
    multi_note_en = f" ({file_count} attached files)" if file_count > 1 else ""

    media_hint_vi = {
        "video": f"Tệp đính kèm là VIDEO{multi_note_vi}.",
        "image": f"Tệp đính kèm là HÌNH ẢNH{multi_note_vi}.",
        "auto": f"Hãy tự xác định loại tệp đính kèm (VIDEO/HÌNH ẢNH){multi_note_vi}.",
    }.get(media_type, f"Hãy tự xác định loại tệp đính kèm{multi_note_vi}.")

    media_hint_en = {
        "video": f"Attached media is VIDEO{multi_note_en}.",
        "image": f"Attached media is IMAGE{multi_note_en}.",
        "auto": f"Identify the attached media type (VIDEO/IMAGE){multi_note_en}.",
    }.get(media_type, f"Identify the attached media type{multi_note_en}.")

    if lang == "en":
        guardrails = (
            "MANDATORY RULES:\n"
            "1. Report ONLY what is directly visible or audible in the attached media.\n"
            "2. NEVER guess or fabricate blurry text, numbers, or unheard speech; write `[Unclear]` with timestamp/region.\n"
            "3. For videos, always cite exact timestamps as `MM:SS` (e.g., `00:14 - 00:28`).\n"
            "4. Be concise, dense with factual evidence, and skip greetings or filler."
        )
        markdown_schema = (
            "OUTPUT FORMAT (Structured Markdown - keep these exact H2 headings):\n"
            "## 1. Executive Summary\n"
            "- Media type, brief context (2-4 sentences), and direct answer to the goal.\n\n"
            "## 2. Timeline / Visual Layout\n"
            "| Timestamp / Region | Observed Visuals | Audio / Speech / On-screen Text | Task Relevance |\n"
            "| :--- | :--- | :--- | :--- |\n"
            "| ... | ... | ... | ... |\n\n"
            "## 3. Extracted Text & Data (OCR / Key Transcript)\n"
            "- Verbatim text, errors, labels, numbers (or `No significant text.`).\n\n"
            "## 4. Task-Specific Findings\n"
            "- Detailed findings, repro steps, issues, or recommendations directly serving the goal.\n\n"
            "## 5. Uncertainties & Gaps\n"
            "- Clarity level (High/Medium/Low), blurry/missing details with timestamp/region, and suggested follow-up focus."
        )
        json_schema = (
            "OUTPUT FORMAT (Strict JSON ONLY):\n"
            "Return ONLY ONE valid ```json code block with NO extra prose outside the fence, using this exact schema:\n"
            "```json\n"
            "{\n"
            '  "media_type": "video | image",\n'
            '  "summary": "2-4 sentence summary",\n'
            '  "task_answer": "Direct answer to the user goal",\n'
            '  "timeline_or_regions": [\n'
            '    {"range_or_region": "00:00-00:12 or Top", "visual": "...", "audio_or_speech": null, "on_screen_text": [], "task_relevance": "..."}\n'
            "  ],\n"
            '  "key_findings": [\n'
            '    {"category": "bug|edit_note|insight|data|object", "timestamp_or_region": "00:15", "severity": "high|medium|low|info", "detail": "...", "evidence": "..."}\n'
            "  ],\n"
            '  "extracted_text": [],\n'
            '  "uncertainties_and_gaps": [],\n'
            '  "confidence": "high | medium | low"\n'
            "}\n"
            "```"
        )
        hybrid_suffix = (
            "\n\nAdditionally, append ONE compact ```json code block at the very end containing ONLY machine-actionable "
            "fields (`media_type`, `summary`, `task_answer`, `timeline_or_regions`, `key_findings`, `extracted_text`, `uncertainties_and_gaps`, `confidence`)."
        )
        format_block = (
            markdown_schema
            if fmt == "markdown"
            else (json_schema if fmt == "json" else markdown_schema + hybrid_suffix)
        )
        return (
            f"TASK GOAL: {goal.strip()}\n"
            f"MEDIA: {media_hint_en}\n"
            f"ANALYSIS FOCUS: {task_guides_en[task]}\n\n"
            f"{guardrails}\n\n"
            f"{format_block}"
        )

    guardrails_vi = (
        "QUY TẮC BẮT BUỘC:\n"
        "1. Chỉ báo cáo những gì thực sự nhìn thấy hoặc nghe thấy trong tệp đính kèm.\n"
        "2. Tuyệt đối KHÔNG suy đoán hoặc bịa đặt chữ, số liệu, lời thoại bị mờ/nhanh; ghi `[Không rõ]` kèm mốc thời gian/vùng.\n"
        "3. Với video, luôn ghi mốc thời gian chính xác dạng `MM:SS` (ví dụ `00:14 - 00:28`).\n"
        "4. Trình bày súc tích, giàu bằng chứng thực tế để cả người dùng và AI agent tiếp theo sử dụng ngay; bỏ lời mở đầu/kết thúc xã giao."
    )
    markdown_schema_vi = (
        "ĐỊNH DẠNG ĐẦU RA (Structured Markdown — giữ nguyên 5 tiêu đề H2 sau):\n"
        "## 1. Tóm tắt ngắn (Executive Summary)\n"
        "- Loại nội dung, bối cảnh chính (2-4 câu) và kết luận trực tiếp cho mục tiêu.\n\n"
        "## 2. Diễn biến theo mốc thời gian (Timeline) / Bố cục trực quan\n"
        "| Mốc thời gian / Vùng | Hình ảnh quan sát được | Âm thanh / Lời nói / Chữ trên màn hình | Ghi chú liên quan tác vụ |\n"
        "| :--- | :--- | :--- | :--- |\n"
        "| ... | ... | ... | ... |\n\n"
        "## 3. Văn bản & Dữ liệu trích xuất (OCR / Transcript trọng yếu)\n"
        "- Trích nguyên văn chữ, thông báo lỗi, nút bấm, số liệu quan trọng (nếu không có ghi `Không có văn bản trọng yếu.`).\n\n"
        "## 4. Phân tích chuyên sâu theo tác vụ\n"
        "- Các phát hiện chính, bước tái hiện, lỗi cần sửa hoặc khuyến nghị bám sát mục tiêu.\n\n"
        "## 5. Độ tin cậy & Khoảng trống thông tin (Uncertainties & Gaps)\n"
        "- Độ rõ nét (Cao/Trung bình/Thấp), chi tiết bị mờ/thiếu kèm mốc thời gian hoặc vùng, gợi ý kiểm tra thêm nếu cần."
    )
    json_schema_vi = (
        "ĐỊNH DẠNG ĐẦU RA (Chỉ trả về JSON hợp lệ):\n"
        "Chỉ trả về DUY NHẤT 1 khối code ```json hợp lệ, KHÔNG kèm lời dẫn bên ngoài, theo đúng schema sau:\n"
        "```json\n"
        "{\n"
        '  "media_type": "video | image",\n'
        '  "summary": "Tóm tắt ngắn 2-4 câu",\n'
        '  "task_answer": "Kết luận trực tiếp cho mục tiêu người dùng",\n'
        '  "timeline_or_regions": [\n'
        '    {"range_or_region": "00:00-00:12 hoặc Vùng trên", "visual": "...", "audio_or_speech": null, "on_screen_text": [], "task_relevance": "..."}\n'
        "  ],\n"
        '  "key_findings": [\n'
        '    {"category": "bug|edit_note|insight|data|object", "timestamp_or_region": "00:15", "severity": "high|medium|low|info", "detail": "...", "evidence": "..."}\n'
        "  ],\n"
        '  "extracted_text": [],\n'
        '  "uncertainties_and_gaps": [],\n'
        '  "confidence": "high | medium | low"\n'
        "}\n"
        "```"
    )
    hybrid_suffix_vi = (
        "\n\nNgoài ra, thêm DUY NHẤT 1 khối ```json gọn ở cuối cùng chứa các trường máy đọc được "
        "(`media_type`, `summary`, `task_answer`, `timeline_or_regions`, `key_findings`, `extracted_text`, `uncertainties_and_gaps`, `confidence`)."
    )
    format_block_vi = (
        markdown_schema_vi
        if fmt == "markdown"
        else (json_schema_vi if fmt == "json" else markdown_schema_vi + hybrid_suffix_vi)
    )
    return (
        f"MỤC TIÊU TÁC VỤ: {goal.strip()}\n"
        f"THÔNG TIN TỆP: {media_hint_vi}\n"
        f"TRỌNG TÂM PHÂN TÍCH: {task_guides_vi[task]}\n\n"
        f"{guardrails_vi}\n\n"
        f"{format_block_vi}"
    )


def extract_json_block(text: str) -> str | None:
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL | re.IGNORECASE)
    if fence:
        return fence.group(1).strip()
    stripped = text.strip()
    if stripped.startswith("{") and stripped.endswith("}"):
        return stripped
    return None


def validate_response_text(text: str, fmt: str = "markdown") -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []

    stripped = text.strip()
    if not stripped:
        return {"ok": False, "format": fmt, "errors": ["Response text is empty."], "warnings": []}

    lower_sample = stripped[:400].lower()
    if any(
        marker in lower_sample
        for marker in ("sign in to continue", "choose an account", "verify it's you", "đăng nhập để tiếp tục")
    ):
        errors.append("Captured text looks like a Google Sign-In / verification page instead of a Gemini analysis.")

    fence_count = len(re.findall(r"^```", stripped, flags=re.MULTILINE))
    if fence_count % 2 != 0:
        warnings.append("Detected an unclosed fenced code block (```); Gemini Web response may have been truncated.")

    if fmt in ("markdown", "hybrid"):
        section_patterns = [
            ("summary", r"^##\s+(?:1\.\s*)?(?:Tóm tắt|Executive Summary)"),
            ("timeline_or_layout", r"^##\s+(?:2\.\s*)?(?:Diễn biến|Timeline|Bố cục)"),
            ("extracted_text", r"^##\s+(?:3\.\s*)?(?:Văn bản|Extracted Text|OCR)"),
            ("task_findings", r"^##\s+(?:4\.\s*)?(?:Phân tích|Task-Specific Findings)"),
            ("uncertainties", r"^##\s+(?:5\.\s*)?(?:Độ tin cậy|Uncertainties|Khoảng trống)"),
        ]
        missing_sections = [
            label
            for label, pattern in section_patterns
            if not re.search(pattern, stripped, flags=re.MULTILINE | re.IGNORECASE)
        ]
        if missing_sections:
            errors.append(f"Missing required Markdown sections: {', '.join(missing_sections)}")
        if len(stripped) < 120:
            warnings.append("Markdown response is very short (< 120 chars); check if Gemini Web returned a refusal or stub.")

    parsed_json: dict[str, Any] | None = None
    if fmt in ("json", "hybrid"):
        raw_json = extract_json_block(stripped)
        if raw_json is None:
            errors.append("Could not locate a JSON object or ```json``` code block.")
        else:
            try:
                loaded = json.loads(raw_json)
                if not isinstance(loaded, dict):
                    errors.append("Top-level JSON value must be an object.")
                else:
                    parsed_json = loaded
                    missing_keys = [k for k in REQUIRED_JSON_KEYS if k not in loaded]
                    if missing_keys:
                        errors.append(f"Missing required JSON keys: {', '.join(missing_keys)}")
                    if loaded.get("media_type") not in ("video", "image"):
                        warnings.append(f"Unexpected media_type value: {loaded.get('media_type')!r}")
                    if loaded.get("confidence") not in ("high", "medium", "low"):
                        warnings.append(f"Unexpected confidence value: {loaded.get('confidence')!r}")
            except json.JSONDecodeError as exc:
                errors.append(f"Invalid JSON syntax: {exc}")

    return {
        "ok": len(errors) == 0,
        "format": fmt,
        "char_count": len(stripped),
        "approx_tokens": max(1, len(stripped) // 4),
        "errors": errors,
        "warnings": warnings,
        "json_keys": sorted(parsed_json.keys()) if parsed_json else None,
    }


def run_self_test() -> dict[str, Any]:
    skill_dir = Path(__file__).resolve().parent.parent
    skill_md = skill_dir / "SKILL.md"
    checks: list[dict[str, Any]] = []

    def record(name: str, passed: bool, detail: str = "") -> None:
        checks.append({"check": name, "passed": passed, "detail": detail})

    if not skill_md.exists():
        record("skill_md_exists", False, f"Missing {skill_md}")
    else:
        content = skill_md.read_text(encoding="utf-8")
        fm_match = re.match(r"^---\r?\n(.*?)\r?\n---\r?\n", content, flags=re.DOTALL)
        if not fm_match:
            record("frontmatter_present", False, "SKILL.md missing YAML frontmatter block")
        else:
            fm = fm_match.group(1)
            name_m = re.search(r"^name:\s*([a-z0-9-]+)\s*$", fm, flags=re.MULTILINE)
            desc_m = re.search(r"^description:\s*(.+)", fm, flags=re.MULTILINE)
            name_ok = bool(name_m and name_m.group(1) == skill_dir.name)
            record(
                "frontmatter_name_matches_dir",
                name_ok,
                f"name={name_m.group(1) if name_m else None}, dir={skill_dir.name}",
            )
            record("frontmatter_description_present", bool(desc_m), "description field found" if desc_m else "missing")

        rel_links = re.findall(r"\[[^\]]+\]\((\./[^)]+)\)", content)
        missing_links = [lnk for lnk in rel_links if not (skill_dir / lnk).exists()]
        record(
            "relative_links_valid",
            len(missing_links) == 0 and len(rel_links) > 0,
            f"checked={len(rel_links)}, missing={missing_links}",
        )

    prompt_ok = True
    prompt_count = 0
    for t in VALID_TASKS:
        for f in VALID_FORMATS:
            p = build_prompt(task=t, goal="Kiểm tra nội dung minh họa", fmt=f, lang="vi", file_count=2 if t == "compare" else 1)
            if not p or "MỤC TIÊU TÁC VỤ" not in p:
                prompt_ok = False
            prompt_count += 1
    record("prompt_generation_matrix", prompt_ok, f"generated {prompt_count} prompts (tasks x formats)")

    with tempfile.TemporaryDirectory(prefix="gwv_test_") as tmp:
        tmp_path = Path(tmp)
        sample_vid = tmp_path / "Bản quay thử lỗi ĐN 01.mp4"
        sample_vid.write_bytes(b"synthetic-mp4-placeholder-bytes")

        insp = inspect_media(sample_vid)
        record(
            "inspect_synthetic_video",
            bool(insp.get("ok") and insp.get("media_type") == "video" and insp.get("fingerprint")),
            f"media_type={insp.get('media_type')}, fp={insp.get('fingerprint')}",
        )

        # Cache round-trip test
        cache_dir = tmp_path / "cache"
        key = compute_cache_key([sample_vid], "ui-bug", "Tìm lỗi lưu", "markdown", "vi")
        miss = cache_lookup(cache_dir, key)
        cache_save(cache_dir, key, "## 1. Tóm tắt ngắn\nOK", {"task": "ui-bug"})
        hit = cache_lookup(cache_dir, key)
        listed = cache_list(cache_dir)
        cleared = cache_clear(cache_dir)
        record(
            "cache_roundtrip_lookup_save_clear",
            bool(not miss["hit"] and hit["hit"] and listed["count"] == 1 and cleared["removed_files"] == 2),
            f"key={key}",
        )

        # Prepare-video dry-run test
        prep = prepare_lightweight_video(sample_vid, tmp_path / "light.mp4", dry_run=True)
        record(
            "prepare_video_dry_run",
            bool(prep.get("ok") and prep.get("dry_run") and not (tmp_path / "light.mp4").exists()),
            f"cmd_len={len(prep.get('command', []))}",
        )

        fake_artifact = tmp_path / "artifact_dir"
        dry = stage_media(sample_vid, fake_artifact, dry_run=True)
        dry_ok = (
            bool(dry.get("ok"))
            and dry.get("dry_run") is True
            and not Path(dry["staged_path"]).exists()
            and "/" not in dry["bare_filename"]
            and "\\" not in dry["bare_filename"]
            and dry["bare_filename"].isascii()
        )
        record("stage_dry_run_safe_ascii_name", dry_ok, f"bare_filename={dry.get('bare_filename')}")

        real_stage = stage_media(sample_vid, fake_artifact, dry_run=False)
        real_ok = bool(real_stage.get("ok")) and Path(real_stage["staged_path"]).exists()
        record("stage_copy_into_browser_sandbox", real_ok, f"staged_path={real_stage.get('staged_path')}")

    sample_md_path = skill_dir / "examples" / "sample-analysis.md"
    if sample_md_path.exists():
        res_md = validate_response_text(sample_md_path.read_text(encoding="utf-8"), fmt="markdown")
        record("validate_sample_markdown", bool(res_md["ok"]), f"errors={res_md['errors']}")
    else:
        record("validate_sample_markdown", False, "examples/sample-analysis.md missing")

    sample_json = json.dumps(
        {
            "media_type": "video",
            "summary": "Video demo quy trình đăng nhập.",
            "task_answer": "Không thấy lỗi trên màn hình.",
            "timeline_or_regions": [
                {
                    "range_or_region": "00:00-00:05",
                    "visual": "Màn hình chính",
                    "audio_or_speech": None,
                    "on_screen_text": ["Login"],
                    "task_relevance": "Bước bắt đầu",
                }
            ],
            "key_findings": [],
            "extracted_text": ["Login"],
            "uncertainties_and_gaps": [],
            "confidence": "high",
        },
        ensure_ascii=False,
    )
    res_json = validate_response_text(f"```json\n{sample_json}\n```", fmt="json")
    record("validate_valid_json", bool(res_json["ok"]), f"errors={res_json['errors']}")

    bad_json = validate_response_text('```json\n{"media_type": "video", "summary": "cut off...', fmt="json")
    record("validate_catches_truncated_json", not bad_json["ok"], f"errors={bad_json['errors']}")

    login_wall = validate_response_text("Sign in to continue to Google Gemini", fmt="markdown")
    record("validate_catches_login_wall", not login_wall["ok"], f"errors={login_wall['errors']}")

    all_passed = all(c["passed"] for c in checks)
    return {
        "ok": all_passed,
        "total": len(checks),
        "passed": sum(1 for c in checks if c["passed"]),
        "failed": sum(1 for c in checks if not c["passed"]),
        "checks": checks,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Helper CLI for the gemini-web-vision Antigravity skill.")
    parser.add_argument("--cache-dir", help="Override local cache directory.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_inspect = sub.add_parser("inspect", help="Inspect local media metadata without uploading.")
    p_inspect.add_argument("file", help="Path to local video or image file.")

    p_prompt = sub.add_parser("prompt", help="Generate a task-specific Gemini Web prompt.")
    p_prompt.add_argument("--task", choices=VALID_TASKS, default="custom", help="Analysis task profile.")
    p_prompt.add_argument("--goal", required=True, help="Exact goal or question from the user.")
    p_prompt.add_argument("--format", choices=VALID_FORMATS, default="markdown", help="Output format.")
    p_prompt.add_argument("--lang", choices=("vi", "en"), default="vi", help="Prompt language.")
    p_prompt.add_argument("--media-type", choices=("auto", "video", "image"), default="auto")
    p_prompt.add_argument("--file-count", type=int, default=1)
    p_prompt.add_argument("--out", help="Optional path to save the generated prompt.")

    p_stage = sub.add_parser("stage", help="Stage a file into <artifact-dir>/browser_sandbox/uploads/.")
    p_stage.add_argument("file", help="Path to local video or image file.")
    p_stage.add_argument("--artifact-dir", required=True, help="Conversation Artifact Directory Path.")
    p_stage.add_argument("--dry-run", action="store_true", help="Compute target path without copying.")

    p_val = sub.add_parser("validate", help="Validate a saved Gemini Web response.")
    p_val.add_argument("file", help="Path to saved response text file.")
    p_val.add_argument("--format", choices=VALID_FORMATS, default="markdown")

    p_prep = sub.add_parser("prepare-video", help="Create a lightweight 720p MP4 copy via ffmpeg.")
    p_prep.add_argument("file", help="Source video file.")
    p_prep.add_argument("--out", required=True, help="Destination path for lightweight MP4.")
    p_prep.add_argument("--max-height", type=int, default=720)
    p_prep.add_argument("--crf", type=int, default=28)
    p_prep.add_argument("--fps", type=int, default=None)
    p_prep.add_argument("--dry-run", action="store_true")

    p_cache = sub.add_parser("cache", help="Inspect or clear the local analysis cache.")
    p_cache_sub = p_cache.add_subparsers(dest="cache_action", required=True)
    p_cache_sub.add_parser("list", help="List cached analyses.")
    p_cache_sub.add_parser("clear", help="Clear all cached analyses.")
    p_cache_lookup = p_cache_sub.add_parser("lookup", help="Look up cached analysis for media + task + goal.")
    p_cache_lookup.add_argument("--file", action="append", required=True)
    p_cache_lookup.add_argument("--task", choices=VALID_TASKS, default="custom")
    p_cache_lookup.add_argument("--goal", required=True)
    p_cache_lookup.add_argument("--format", choices=VALID_FORMATS, default="markdown")
    p_cache_lookup.add_argument("--lang", choices=("vi", "en"), default="vi")

    sub.add_parser("self-test", help="Run safe offline self-tests for this skill.")

    args = parser.parse_args(argv)
    cache_root = Path(args.cache_dir).expanduser().resolve() if args.cache_dir else get_default_cache_root()

    if args.command == "inspect":
        result = inspect_media(Path(args.file))
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result.get("ok") else 1

    if args.command == "prompt":
        prompt_text = build_prompt(
            task=args.task,
            goal=args.goal,
            fmt=args.format,
            lang=args.lang,
            media_type=args.media_type,
            file_count=args.file_count,
        )
        if args.out:
            out_path = Path(args.out)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(prompt_text, encoding="utf-8")
        print(prompt_text)
        return 0

    if args.command == "stage":
        result = stage_media(Path(args.file), Path(args.artifact_dir), dry_run=args.dry_run)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result.get("ok") else 1

    if args.command == "validate":
        p = Path(args.file)
        if not p.exists():
            print(json.dumps({"ok": False, "error": f"File not found: {p}"}, ensure_ascii=False, indent=2))
            return 1
        result = validate_response_text(p.read_text(encoding="utf-8"), fmt=args.format)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result.get("ok") else 1

    if args.command == "prepare-video":
        result = prepare_lightweight_video(
            Path(args.file),
            Path(args.out),
            max_height=args.max_height,
            crf=args.crf,
            fps=args.fps,
            dry_run=args.dry_run,
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result.get("ok") else 1

    if args.command == "cache":
        if args.cache_action == "list":
            result = cache_list(cache_root)
        elif args.cache_action == "clear":
            result = cache_clear(cache_root)
        elif args.cache_action == "lookup":
            paths = [Path(f) for f in args.file]
            key = compute_cache_key(paths, args.task, args.goal, args.format, args.lang)
            result = cache_lookup(cache_root, key)
        else:
            return 1
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    if args.command == "self-test":
        result = run_self_test()
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result.get("ok") else 1

    return 1


if __name__ == "__main__":
    sys.exit(main())
