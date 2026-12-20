#!/usr/bin/env python3
"""Git-portable Social Research Vault manager for `social-research-vault`.

Architecture for multi-machine Git sync:
- Git-tracked source of truth (100% UTF-8 text, zero binary merge conflicts):
    vault/index.jsonl
    vault/items/<platform>/<YYYY-MM>/<id>_<slug>.md
- Local rebuildable SQLite FTS5 search index (gitignored):
    .local/social_vault.db
  Automatically rebuilt from `vault/` after `git clone` / `git pull` on any machine.
- Optional Excel export (`.xlsx`) via already-installed `openpyxl`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
import sys
import tempfile
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

SUPPORTED_PLATFORMS = (
    "tiktok",
    "facebook",
    "youtube",
    "x",
    "threads",
    "instagram",
    "douyin",
    "xiaohongshu",
    "bilibili",
    "other",
)

VALID_STATUSES = ("to_review", "reference", "in_progress", "used", "archived")

TRACKING_QUERY_PARAMS = {
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "fbclid",
    "igshid",
    "si",
    "s",
    "t",
    "is_from_webapp",
    "sender_device",
    "web_id",
    "spm_id_from",
    "vd_source",
    "share_source",
    "app_platform",
    "xsec_source",
}


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def default_workspace_root() -> Path:
    # scripts -> social-research-vault -> skills -> .agents -> <workspace>
    return Path(__file__).resolve().parents[4]


def detect_platform_from_url(url: str) -> str:
    host = (urlparse(url.strip()).netloc or "").lower()
    if host.startswith("www."):
        host = host[4:]
    if host.startswith("m."):
        host = host[2:]

    if any(d in host for d in ("youtube.com", "youtu.be")):
        return "youtube"
    if any(d in host for d in ("tiktok.com", "vt.tiktok.com", "vm.tiktok.com")):
        return "tiktok"
    if any(d in host for d in ("facebook.com", "fb.com", "fb.watch")):
        return "facebook"
    if any(d in host for d in ("instagram.com", "instagr.am")):
        return "instagram"
    if "threads.net" in host or "threads.com" in host:
        return "threads"
    if host in ("x.com", "twitter.com") or host.endswith(".x.com") or host.endswith(".twitter.com"):
        return "x"
    if any(d in host for d in ("douyin.com", "iesdouyin.com")):
        return "douyin"
    if any(d in host for d in ("xiaohongshu.com", "xhslink.com")):
        return "xiaohongshu"
    if any(d in host for d in ("bilibili.com", "b23.tv")):
        return "bilibili"
    return "other"


def canonicalize_url(url: str) -> str:
    raw = url.strip()
    parsed = urlparse(raw)
    scheme = (parsed.scheme or "https").lower()
    netloc = parsed.netloc.lower()
    if netloc.startswith("www."):
        netloc = netloc[4:]
    path = parsed.path.rstrip("/") or "/"
    kept_query = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if k.lower() not in TRACKING_QUERY_PARAMS
    ]
    kept_query.sort()
    query_str = urlencode(kept_query)
    return urlunparse((scheme, netloc, path, "", query_str, ""))


def make_item_id(canonical_url: str) -> str:
    return hashlib.sha256(canonical_url.encode("utf-8")).hexdigest()[:12]


def slugify(text: str, max_len: int = 44) -> str:
    s = (text or "").replace("Đ", "D").replace("đ", "d")
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")
    s = re.sub(r"[^a-zA-Z0-9]+", "-", s).strip("-").lower()
    if not s:
        s = "item"
    return s[:max_len].strip("-") or "item"


def vault_paths(workspace_root: Path) -> tuple[Path, Path, Path]:
    vault_dir = workspace_root / "vault"
    index_jsonl = vault_dir / "index.jsonl"
    sqlite_db = workspace_root / ".local" / "social_vault.db"
    return vault_dir, index_jsonl, sqlite_db


def load_index_jsonl(index_jsonl: Path) -> dict[str, dict[str, Any]]:
    records: dict[str, dict[str, Any]] = {}
    if not index_jsonl.exists():
        return records
    for line in index_jsonl.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        obj = json.loads(line)
        if obj.get("id"):
            records[obj["id"]] = obj
    return records


def write_index_jsonl(index_jsonl: Path, records: dict[str, dict[str, Any]]) -> None:
    index_jsonl.parent.mkdir(parents=True, exist_ok=True)
    ordered = sorted(records.values(), key=lambda r: (r.get("saved_at", ""), r.get("id", "")))
    content = "\n".join(json.dumps(r, ensure_ascii=False, sort_keys=True) for r in ordered)
    if content:
        content += "\n"
    index_jsonl.write_text(content, encoding="utf-8")


def yaml_escape(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def render_item_markdown(meta: dict[str, Any], body_text: str, vision_text: str) -> str:
    tags_yaml = json.dumps(meta.get("tags", []), ensure_ascii=False)
    lines = [
        "---",
        f"id: {yaml_escape(meta['id'])}",
        f"platform: {yaml_escape(meta['platform'])}",
        f"title: {yaml_escape(meta['title'])}",
        f"url: {yaml_escape(meta['url'])}",
        f"canonical_url: {yaml_escape(meta['canonical_url'])}",
        f"author: {yaml_escape(meta.get('author') or '')}",
        f"publish_date: {yaml_escape(meta.get('publish_date') or '')}",
        f"status: {yaml_escape(meta.get('status') or 'to_review')}",
        f"tags: {tags_yaml}",
        f"gemini_chat_url: {yaml_escape(meta.get('gemini_chat_url') or '')}",
        f"saved_at: {yaml_escape(meta['saved_at'])}",
        f"updated_at: {yaml_escape(meta['updated_at'])}",
        "---",
        "",
        f"# {meta['title']}",
        "",
        f"- **Nền tảng**: `{meta['platform']}`",
        f"- **Link gốc**: {meta['url']}",
        f"- **Tác giả / Kênh**: {meta.get('author') or 'Không rõ'}",
        f"- **Ngày đăng**: {meta.get('publish_date') or 'Không rõ'}",
        f"- **Trạng thái**: `{meta.get('status') or 'to_review'}`",
        f"- **Tags**: {', '.join(meta.get('tags', [])) or '(chưa gắn tag)'}",
    ]
    if meta.get("gemini_chat_url"):
        lines.append(f"- **Gemini Web Thread**: {meta['gemini_chat_url']}")

    lines += [
        "",
        "## Tóm tắt nhanh",
        "",
        (meta.get("summary") or "(Chưa có tóm tắt)").strip(),
        "",
        "## Nội dung trích xuất (Text / Transcript / Caption)",
        "",
        (body_text or "(Chưa có nội dung trích xuất)").strip(),
        "",
        "## Phân tích hình ảnh / video (Gemini Web Vision)",
        "",
        (vision_text or "(Chưa chạy phân tích hình ảnh/video)").strip(),
        "",
    ]
    return "\n".join(lines)


def extract_existing_sections(md_path: Path) -> tuple[str, str]:
    """Preserve previously saved body and vision sections when updating metadata only."""
    if not md_path.exists():
        return "", ""
    text = md_path.read_text(encoding="utf-8")
    body_m = re.search(
        r"## Nội dung trích xuất \(Text / Transcript / Caption\)\r?\n\r?\n(.*?)\r?\n\r?\n## Phân tích hình ảnh / video \(Gemini Web Vision\)",
        text,
        flags=re.DOTALL,
    )
    vision_m = re.search(
        r"## Phân tích hình ảnh / video \(Gemini Web Vision\)\r?\n\r?\n(.*?)\Z",
        text,
        flags=re.DOTALL,
    )
    body = body_m.group(1).strip() if body_m else ""
    vision = vision_m.group(1).strip() if vision_m else ""
    if body == "(Chưa có nội dung trích xuất)":
        body = ""
    if vision == "(Chưa chạy phân tích hình ảnh/video)":
        vision = ""
    return body, vision


def ensure_sqlite_schema(conn: sqlite3.Connection) -> bool:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS items (
            id TEXT PRIMARY KEY,
            platform TEXT NOT NULL,
            title TEXT NOT NULL,
            url TEXT NOT NULL,
            canonical_url TEXT NOT NULL UNIQUE,
            author TEXT,
            publish_date TEXT,
            status TEXT NOT NULL,
            tags TEXT,
            summary TEXT,
            gemini_chat_url TEXT,
            note_relpath TEXT NOT NULL,
            full_markdown TEXT,
            saved_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    fts_enabled = True
    try:
        conn.execute(
            """
            CREATE VIRTUAL TABLE IF NOT EXISTS items_fts USING fts5(
                id UNINDEXED,
                platform,
                title,
                author,
                tags,
                summary,
                full_markdown,
                tokenize='unicode61'
            )
            """
        )
    except sqlite3.OperationalError:
        fts_enabled = False
    conn.commit()
    return fts_enabled


def rebuild_sqlite_index(workspace_root: Path) -> dict[str, Any]:
    vault_dir, index_jsonl, sqlite_db = vault_paths(workspace_root)
    records = load_index_jsonl(index_jsonl)

    sqlite_db.parent.mkdir(parents=True, exist_ok=True)
    if sqlite_db.exists():
        sqlite_db.unlink()

    conn = sqlite3.connect(str(sqlite_db))
    try:
        fts_enabled = ensure_sqlite_schema(conn)
        indexed = 0
        missing_notes: list[str] = []
        for rec in records.values():
            note_path = workspace_root / rec["note_relpath"]
            full_md = ""
            if note_path.exists():
                full_md = note_path.read_text(encoding="utf-8")
            else:
                missing_notes.append(rec["note_relpath"])

            tags_str = ", ".join(rec.get("tags", []))
            conn.execute(
                """
                INSERT OR REPLACE INTO items (
                    id, platform, title, url, canonical_url, author, publish_date,
                    status, tags, summary, gemini_chat_url, note_relpath, full_markdown, saved_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rec["id"],
                    rec["platform"],
                    rec["title"],
                    rec["url"],
                    rec["canonical_url"],
                    rec.get("author") or "",
                    rec.get("publish_date") or "",
                    rec.get("status") or "to_review",
                    tags_str,
                    rec.get("summary") or "",
                    rec.get("gemini_chat_url") or "",
                    rec["note_relpath"],
                    full_md,
                    rec["saved_at"],
                    rec["updated_at"],
                ),
            )
            if fts_enabled:
                conn.execute(
                    """
                    INSERT INTO items_fts (id, platform, title, author, tags, summary, full_markdown)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        rec["id"],
                        rec["platform"],
                        rec["title"],
                        rec.get("author") or "",
                        tags_str,
                        rec.get("summary") or "",
                        full_md,
                    ),
                )
            indexed += 1
        conn.commit()
    finally:
        conn.close()

    return {
        "ok": True,
        "sqlite_db": str(sqlite_db),
        "fts5_enabled": fts_enabled,
        "indexed_count": indexed,
        "missing_notes": missing_notes,
    }


def ensure_sqlite_fresh(workspace_root: Path) -> Path:
    _, index_jsonl, sqlite_db = vault_paths(workspace_root)
    needs_rebuild = not sqlite_db.exists()
    if not needs_rebuild and index_jsonl.exists():
        if index_jsonl.stat().st_mtime > sqlite_db.stat().st_mtime:
            needs_rebuild = True
    if needs_rebuild:
        rebuild_sqlite_index(workspace_root)
    return sqlite_db


def cmd_save(
    workspace_root: Path,
    url: str,
    title: str,
    platform: str = "auto",
    author: str = "",
    publish_date: str = "",
    tags: list[str] | None = None,
    status: str = "to_review",
    summary: str = "",
    body_text: str = "",
    vision_text: str = "",
    gemini_chat_url: str = "",
) -> dict[str, Any]:
    if not url.strip():
        return {"ok": False, "error": "URL is required."}
    if status not in VALID_STATUSES:
        return {"ok": False, "error": f"Invalid status {status!r}. Choose from: {', '.join(VALID_STATUSES)}"}

    resolved_platform = detect_platform_from_url(url) if platform == "auto" else platform.strip().lower()
    if resolved_platform not in SUPPORTED_PLATFORMS:
        resolved_platform = "other"

    canon = canonicalize_url(url)
    item_id = make_item_id(canon)
    vault_dir, index_jsonl, _ = vault_paths(workspace_root)
    records = load_index_jsonl(index_jsonl)

    existing = records.get(item_id)
    now = now_iso()
    is_update = existing is not None

    clean_tags = sorted({t.strip().lower() for t in (tags or []) if t.strip()})
    if existing and not clean_tags:
        clean_tags = existing.get("tags", [])

    if existing:
        note_relpath = existing["note_relpath"]
        saved_at = existing["saved_at"]
    else:
        ym = (publish_date[:7] if re.match(r"^\d{4}-\d{2}", publish_date or "") else now[:7])
        filename = f"{item_id}_{slugify(title)}.md"
        note_relpath = (Path("vault") / "items" / resolved_platform / ym / filename).as_posix()
        saved_at = now

    meta = {
        "id": item_id,
        "platform": resolved_platform,
        "title": title.strip() or f"{resolved_platform} item {item_id}",
        "url": url.strip(),
        "canonical_url": canon,
        "author": (author or (existing.get("author") if existing else "") or "").strip(),
        "publish_date": (publish_date or (existing.get("publish_date") if existing else "") or "").strip(),
        "status": status,
        "tags": clean_tags,
        "summary": (summary or (existing.get("summary") if existing else "") or "").strip(),
        "gemini_chat_url": (gemini_chat_url or (existing.get("gemini_chat_url") if existing else "") or "").strip(),
        "note_relpath": note_relpath,
        "saved_at": saved_at,
        "updated_at": now,
    }

    note_abs = workspace_root / note_relpath
    if is_update and (not body_text.strip() or not vision_text.strip()):
        prev_body, prev_vision = extract_existing_sections(note_abs)
        if not body_text.strip():
            body_text = prev_body
        if not vision_text.strip():
            vision_text = prev_vision

    note_abs.parent.mkdir(parents=True, exist_ok=True)
    note_abs.write_text(render_item_markdown(meta, body_text, vision_text), encoding="utf-8")

    records[item_id] = meta
    write_index_jsonl(index_jsonl, records)
    rebuild_sqlite_index(workspace_root)

    return {
        "ok": True,
        "action": "updated" if is_update else "created",
        "id": item_id,
        "platform": resolved_platform,
        "note_relpath": note_relpath,
        "note_path": str(note_abs),
        "index_jsonl": str(index_jsonl),
    }


def cmd_find_by_url(workspace_root: Path, url: str) -> dict[str, Any]:
    canon = canonicalize_url(url)
    item_id = make_item_id(canon)
    _, index_jsonl, _ = vault_paths(workspace_root)
    records = load_index_jsonl(index_jsonl)
    item = records.get(item_id)
    return {
        "ok": True,
        "found": item is not None,
        "canonical_url": canon,
        "id": item_id,
        "item": item,
    }


def cmd_search(
    workspace_root: Path,
    query: str = "",
    platform: str | None = None,
    tag: str | None = None,
    status: str | None = None,
    limit: int = 20,
) -> dict[str, Any]:
    sqlite_db = ensure_sqlite_fresh(workspace_root)
    conn = sqlite3.connect(str(sqlite_db))
    conn.row_factory = sqlite3.Row
    try:
        where_clauses: list[str] = []
        params: list[Any] = []

        if platform:
            where_clauses.append("i.platform = ?")
            params.append(platform.strip().lower())
        if status:
            where_clauses.append("i.status = ?")
            params.append(status.strip().lower())
        if tag:
            where_clauses.append("LOWER(i.tags) LIKE ?")
            params.append(f"%{tag.strip().lower()}%")

        q = query.strip()
        rows: list[sqlite3.Row] = []
        if q:
            # Try FTS5 first; fall back to case-insensitive substring LIKE (handles partial CJK Chinese phrases cleanly)
            safe_tokens = [f'"{tok.replace(chr(34), "")}"' for tok in re.split(r"\s+", q) if tok]
            fts_query = " AND ".join(safe_tokens)
            try:
                sql = (
                    "SELECT i.* FROM items i JOIN items_fts f ON i.id = f.id "
                    "WHERE items_fts MATCH ?"
                )
                run_params: list[Any] = [fts_query]
                if where_clauses:
                    sql += " AND " + " AND ".join(where_clauses)
                    run_params.extend(params)
                sql += " ORDER BY bm25(items_fts), i.updated_at DESC LIMIT ?"
                run_params.append(limit)
                rows = conn.execute(sql, run_params).fetchall()
            except sqlite3.OperationalError:
                rows = []

            if not rows:
                like = f"%{q.lower()}%"
                sql = (
                    "SELECT i.* FROM items i WHERE ("
                    "LOWER(i.title) LIKE ? OR LOWER(i.summary) LIKE ? OR LOWER(i.tags) LIKE ? "
                    "OR LOWER(i.author) LIKE ? OR LOWER(i.full_markdown) LIKE ?"
                    ")"
                )
                run_params = [like, like, like, like, like]
                if where_clauses:
                    sql += " AND " + " AND ".join(where_clauses)
                    run_params.extend(params)
                sql += " ORDER BY i.updated_at DESC LIMIT ?"
                run_params.append(limit)
                rows = conn.execute(sql, run_params).fetchall()
        else:
            sql = "SELECT i.* FROM items i"
            if where_clauses:
                sql += " WHERE " + " AND ".join(where_clauses)
            sql += " ORDER BY i.updated_at DESC LIMIT ?"
            params.append(limit)
            rows = conn.execute(sql, params).fetchall()

        results = []
        for r in rows:
            item_dict = dict(r)
            item_dict.pop("full_markdown", None)
            results.append(item_dict)
        return {"ok": True, "count": len(results), "results": results}
    finally:
        conn.close()


def cmd_stats(workspace_root: Path) -> dict[str, Any]:
    _, index_jsonl, sqlite_db = vault_paths(workspace_root)
    records = load_index_jsonl(index_jsonl)
    by_platform: dict[str, int] = {}
    by_status: dict[str, int] = {}
    for rec in records.values():
        p = rec.get("platform", "other")
        s = rec.get("status", "to_review")
        by_platform[p] = by_platform.get(p, 0) + 1
        by_status[s] = by_status.get(s, 0) + 1
    return {
        "ok": True,
        "total_items": len(records),
        "by_platform": dict(sorted(by_platform.items())),
        "by_status": dict(sorted(by_status.items())),
        "index_jsonl": str(index_jsonl),
        "sqlite_db": str(sqlite_db),
        "sqlite_exists": sqlite_db.exists(),
    }


def cmd_export_excel(workspace_root: Path, out_path: Path) -> dict[str, Any]:
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
    except ImportError:
        return {"ok": False, "error": "Python `openpyxl` package is required for Excel export."}

    _, index_jsonl, _ = vault_paths(workspace_root)
    records = sorted(
        load_index_jsonl(index_jsonl).values(),
        key=lambda r: r.get("updated_at", ""),
        reverse=True,
    )

    wb = Workbook()
    ws = wb.active
    ws.title = "Social Vault"

    headers = [
        "ID",
        "Platform",
        "Title",
        "Author",
        "Publish Date",
        "Status",
        "Tags",
        "Summary",
        "URL",
        "Gemini Chat URL",
        "Note Path",
        "Updated At",
    ]
    ws.append(headers)

    header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(vertical="center")

    for rec in records:
        ws.append(
            [
                rec.get("id", ""),
                rec.get("platform", ""),
                rec.get("title", ""),
                rec.get("author", ""),
                rec.get("publish_date", ""),
                rec.get("status", ""),
                ", ".join(rec.get("tags", [])),
                rec.get("summary", ""),
                rec.get("url", ""),
                rec.get("gemini_chat_url", ""),
                rec.get("note_relpath", ""),
                rec.get("updated_at", ""),
            ]
        )

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    widths = [14, 13, 36, 20, 14, 13, 24, 48, 40, 34, 38, 22]
    for idx, w in enumerate(widths, start=1):
        col_letter = ws.cell(row=1, column=idx).column_letter
        ws.column_dimensions[col_letter].width = w

    resolved_out = out_path.expanduser().resolve()
    resolved_out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(str(resolved_out))

    return {
        "ok": True,
        "exported_count": len(records),
        "output_path": str(resolved_out),
    }


def run_self_test() -> dict[str, Any]:
    checks: list[dict[str, Any]] = []

    def record(name: str, passed: bool, detail: str = "") -> None:
        checks.append({"check": name, "passed": passed, "detail": detail})

    with tempfile.TemporaryDirectory(prefix="srv_vault_test_") as tmp:
        ws = Path(tmp)

        s1 = cmd_save(
            ws,
            url="https://www.xiaohongshu.com/explore/65abc123?utm_source=copy&xsec_source=pc",
            title="Cấu trúc hook 3 giây trên Tiểu Hồng Thư",
            author="RedCreator",
            publish_date="2026-12-19",
            tags=["hook", "xiaohongshu", "editing"],
            status="reference",
            summary="Mở đầu bằng cảnh so sánh trước/sau và phụ đề lớn ở 3 giây đầu.",
            body_text="小红书爆款封面公式：高对比度 + 痛点标题",
            vision_text="## 1. Tóm tắt ngắn\nNhịp cắt nhanh 1.2 giây/shot.",
            gemini_chat_url="https://gemini.google.com/app/test123",
        )
        record(
            "save_xiaohongshu_item",
            bool(s1.get("ok") and s1.get("platform") == "xiaohongshu" and Path(s1["note_path"]).exists()),
            f"relpath={s1.get('note_relpath')}",
        )

        # Deduplication test with tracking params changed
        s1_dup = cmd_save(
            ws,
            url="https://xiaohongshu.com/explore/65abc123/?utm_medium=share",
            title="Cấu trúc hook 3 giây trên Tiểu Hồng Thư (cập nhật)",
            status="used",
            summary="Đã áp dụng cho kịch bản mới.",
        )
        record(
            "deduplicate_by_canonical_url",
            bool(s1_dup.get("ok") and s1_dup.get("action") == "updated" and s1_dup.get("id") == s1.get("id")),
            f"action={s1_dup.get('action')}, id={s1_dup.get('id')}",
        )

        s2 = cmd_save(
            ws,
            url="https://www.youtube.com/watch?v=dQw4w9WgXcQ&si=tracking123",
            title="Video color grading tips",
            author="ColorLab",
            tags=["color", "youtube"],
            summary="3 mẹo chỉnh màu phim nhanh.",
            body_text="Transcript sample for DaVinci and Premiere.",
        )
        record("save_youtube_item", bool(s2.get("ok") and s2.get("platform") == "youtube"), f"id={s2.get('id')}")

        # Simulate git clone on 2nd computer: delete .local/social_vault.db and auto-rebuild from Git files!
        _, _, db_path = vault_paths(ws)
        db_path.unlink()
        rb = rebuild_sqlite_index(ws)
        record(
            "git_clone_rebuild_sqlite_index",
            bool(rb.get("ok") and rb.get("indexed_count") == 2 and db_path.exists()),
            f"indexed={rb.get('indexed_count')}, fts5={rb.get('fts5_enabled')}",
        )

        # FTS5 search test (Vietnamese + Chinese + platform filter)
        q_vi = cmd_search(ws, query="hook", platform="xiaohongshu")
        q_cn = cmd_search(ws, query="小红书爆款封面公式")
        q_en = cmd_search(ws, query="color", tag="youtube")
        record(
            "fts5_multilingual_search",
            bool(q_vi["count"] == 1 and q_cn["count"] == 1 and q_en["count"] == 1),
            f"vi={q_vi['count']}, cn={q_cn['count']}, en={q_en['count']}",
        )

        # Find duplicate by URL
        found = cmd_find_by_url(ws, "https://www.youtube.com/watch?v=dQw4w9WgXcQ")
        record("find_by_url_works", bool(found.get("found")), f"id={found.get('id')}")

        # Excel export test
        xlsx_out = ws / "exports" / "test_vault.xlsx"
        ex = cmd_export_excel(ws, xlsx_out)
        record(
            "export_excel_openpyxl",
            bool(ex.get("ok") and ex.get("exported_count") == 2 and xlsx_out.exists() and xlsx_out.stat().st_size > 1000),
            f"size={xlsx_out.stat().st_size if xlsx_out.exists() else 0}",
        )

        st = cmd_stats(ws)
        record("vault_stats_accurate", bool(st.get("total_items") == 2), f"by_platform={st.get('by_platform')}")

    return {
        "ok": all(c["passed"] for c in checks),
        "total": len(checks),
        "passed": sum(1 for c in checks if c["passed"]),
        "failed": sum(1 for c in checks if not c["passed"]),
        "checks": checks,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Git-portable Social Research Vault manager.")
    parser.add_argument("--workspace", help="Override workspace root (defaults to AI Vision root).")
    sub = parser.add_subparsers(dest="command", required=True)

    p_save = sub.add_parser("save", help="Save or update a social media note in vault/ + rebuild SQLite.")
    p_save.add_argument("--url", required=True)
    p_save.add_argument("--title", required=True)
    p_save.add_argument("--platform", default="auto", choices=("auto",) + SUPPORTED_PLATFORMS)
    p_save.add_argument("--author", default="")
    p_save.add_argument("--publish-date", default="")
    p_save.add_argument("--tags", default="", help="Comma-separated tags.")
    p_save.add_argument("--status", default="to_review", choices=VALID_STATUSES)
    p_save.add_argument("--summary", default="")
    p_save.add_argument("--body", default="")
    p_save.add_argument("--body-file", help="UTF-8 file with extracted post text/transcript.")
    p_save.add_argument("--vision-file", help="UTF-8 file with Gemini Web Vision analysis.")
    p_save.add_argument("--chat-url", default="", help="Gemini Web chat URL for future follow-ups.")

    p_find = sub.add_parser("find", help="Check if a URL is already saved in the vault.")
    p_find.add_argument("--url", required=True)

    p_search = sub.add_parser("search", help="Search the local SQLite FTS5 vault index.")
    p_search.add_argument("query", nargs="?", default="")
    p_search.add_argument("--platform", choices=SUPPORTED_PLATFORMS)
    p_search.add_argument("--tag")
    p_search.add_argument("--status", choices=VALID_STATUSES)
    p_search.add_argument("--limit", type=int, default=20)

    p_list = sub.add_parser("list", help="List saved vault items.")
    p_list.add_argument("--platform", choices=SUPPORTED_PLATFORMS)
    p_list.add_argument("--status", choices=VALID_STATUSES)
    p_list.add_argument("--limit", type=int, default=50)

    sub.add_parser("stats", help="Show vault counts and sync status.")
    sub.add_parser("rebuild-index", help="Rebuild local SQLite FTS5 DB from Git-tracked vault/ files.")

    p_xls = sub.add_parser("export-excel", help="Export vault items to a formatted .xlsx file.")
    p_xls.add_argument("--out", default="exports/social_vault.xlsx")

    sub.add_parser("self-test", help="Run offline self-tests in a temporary directory.")

    args = parser.parse_args(argv)
    ws = Path(args.workspace).expanduser().resolve() if args.workspace else default_workspace_root()

    if args.command == "save":
        body_text = args.body
        if args.body_file:
            body_text = Path(args.body_file).expanduser().resolve().read_text(encoding="utf-8")
        vision_text = ""
        if args.vision_file:
            vision_text = Path(args.vision_file).expanduser().resolve().read_text(encoding="utf-8")
        tags = [t.strip() for t in args.tags.split(",") if t.strip()]
        res = cmd_save(
            ws,
            url=args.url,
            title=args.title,
            platform=args.platform,
            author=args.author,
            publish_date=args.publish_date,
            tags=tags,
            status=args.status,
            summary=args.summary,
            body_text=body_text,
            vision_text=vision_text,
            gemini_chat_url=args.chat_url,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res.get("ok") else 1

    if args.command == "find":
        res = cmd_find_by_url(ws, args.url)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    if args.command == "search":
        res = cmd_search(ws, query=args.query, platform=args.platform, tag=args.tag, status=args.status, limit=args.limit)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    if args.command == "list":
        res = cmd_search(ws, query="", platform=args.platform, status=args.status, limit=args.limit)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    if args.command == "stats":
        res = cmd_stats(ws)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    if args.command == "rebuild-index":
        res = rebuild_sqlite_index(ws)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res.get("ok") else 1

    if args.command == "export-excel":
        out = Path(args.out)
        if not out.is_absolute():
            out = ws / out
        res = cmd_export_excel(ws, out)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res.get("ok") else 1

    if args.command == "self-test":
        res = run_self_test()
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res.get("ok") else 1

    return 1


if __name__ == "__main__":
    sys.exit(main())
