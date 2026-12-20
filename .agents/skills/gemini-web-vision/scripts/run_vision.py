#!/usr/bin/env python3
"""Unified one-command orchestrator for the `gemini-web-vision` skill.

Chains the full quota-saving pipeline in a single call:
1. Local media inspection (size, duration, resolution, warnings — zero upload).
2. Fast local fingerprint cache lookup (instant 0-quota hit on repeat queries).
3. Task-specific prompt generation (Structured Markdown default; JSON / Hybrid on demand).
4. Brave per-account execution with optional `--auto-rotate` across profiles on `QUOTA_EXCEEDED`
   (always stopping immediately on `AUTH_REQUIRED` or `CAPTCHA_REQUIRED`).
5. Automated response validation and cache persistence (including `chat_url` for follow-ups).
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable

# Ensure sibling scripts are importable regardless of working directory
SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import brave_gemini as bg  # noqa: E402
import vision_helper as vh  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass


def infer_task_and_media_type(inspections: list[dict[str, Any]], requested_task: str) -> tuple[str, str]:
    media_types = {i.get("media_type") for i in inspections if i.get("ok")}
    if media_types == {"video"}:
        media_type = "video"
    elif media_types == {"image"}:
        media_type = "image"
    else:
        media_type = "auto"

    if requested_task != "auto":
        return requested_task, media_type

    if len(inspections) > 1:
        return "compare", media_type
    if media_type == "video":
        return "video-summary", media_type
    if media_type == "image":
        return "image-analysis", media_type
    return "custom", media_type


def run_pipeline(
    media_files: list[Path],
    goal: str,
    task: str = "auto",
    fmt: str = "markdown",
    lang: str = "vi",
    profile: str | None = None,
    auto_rotate: bool = False,
    chat_url: str | None = None,
    use_cache: bool = True,
    out_path: Path | None = None,
    summary_only: bool = False,
    timeout_sec: int = 180,
    keep_open: bool = False,
    dry_run: bool = False,
    profiles_root: Path | None = None,
    cache_root: Path | None = None,
    brave_path: str | None = None,
    ask_fn: Callable[..., dict[str, Any]] | None = None,
) -> dict[str, Any]:
    profiles_dir = profiles_root or bg.get_default_profiles_root()
    cache_dir = cache_root or vh.get_default_cache_root()
    executor = ask_fn or bg.cmd_ask

    if not media_files and not chat_url:
        return {"ok": False, "status": "INVALID_ARGS", "error": "Provide at least one --file or a --chat-url for follow-up."}

    # 1. Inspect local media files
    inspections: list[dict[str, Any]] = []
    warnings: list[str] = []
    for mf in media_files:
        info = vh.inspect_media(mf)
        if not info.get("ok"):
            return {"ok": False, "status": "MEDIA_ERROR", "error": info.get("error")}
        inspections.append(info)
        for w in info.get("warnings", []):
            warnings.append(f"{info['filename']}: {w}")

    resolved_task, media_type = infer_task_and_media_type(inspections, task)

    # 2. Cache lookup (only when media_files provided and not a chat_url follow-up)
    cache_key: str | None = None
    if media_files and not chat_url:
        cache_key = vh.compute_cache_key(media_files, resolved_task, goal, fmt, lang)
        if use_cache:
            cached = vh.cache_lookup(cache_dir, cache_key)
            if cached.get("hit"):
                resp_text = cached["response_text"]
                if out_path:
                    resolved_out = out_path.expanduser().resolve()
                    resolved_out.parent.mkdir(parents=True, exist_ok=True)
                    resolved_out.write_text(resp_text, encoding="utf-8")
                meta = cached.get("meta") or {}
                result: dict[str, Any] = {
                    "ok": True,
                    "status": "CACHE_HIT",
                    "cache_hit": True,
                    "cache_key": cache_key,
                    "task": resolved_task,
                    "format": fmt,
                    "profile_used": meta.get("profile_used"),
                    "chat_url": meta.get("chat_url"),
                    "saved_path": str(out_path.expanduser().resolve()) if out_path else cached["response_path"],
                    "approx_tokens": meta.get("approx_tokens", max(1, len(resp_text) // 4)),
                    "warnings": warnings,
                }
                if not summary_only:
                    result["response_text"] = resp_text
                return result

    # 3. Generate task-specific prompt
    if chat_url and not media_files:
        prompt_text = (
            f"Dựa trên chính tệp đã tải lên trong cuộc trò chuyện này (không suy đoán ngoài tệp):\n"
            f"MỤC TIÊU BỔ SUNG: {goal.strip()}\n"
            f"Trình bày súc tích bằng {'JSON hợp lệ' if fmt == 'json' else 'Markdown rõ ràng'}, "
            f"trích nguyên văn chữ/chi tiết quan sát được và ghi `[Không rõ]` nếu chi tiết bị mờ."
        )
    else:
        prompt_text = vh.build_prompt(
            task=resolved_task,
            goal=goal,
            fmt=fmt,
            lang=lang,
            media_type=media_type,
            file_count=max(1, len(media_files)),
        )

    # 4. Resolve candidate Brave account profiles
    try:
        candidates = bg.select_candidate_profiles(profiles_dir, requested_name=profile, auto_rotate=auto_rotate)
    except ValueError as exc:
        return {"ok": False, "status": "PROFILE_ERROR", "error": str(exc), "warnings": warnings}

    if not candidates:
        return {
            "ok": False,
            "status": "NO_PROFILE",
            "error": (
                "No Brave account profiles configured yet. "
                "Create one with `brave_gemini.py profile create acc1 --default` and sign in via `brave_gemini.py login --profile acc1`."
            ),
            "warnings": warnings,
        }

    # 5. Execute (with optional auto-rotation ONLY on QUOTA_EXCEEDED)
    attempts: list[dict[str, Any]] = []
    last_res: dict[str, Any] = {}
    for idx, prof_name in enumerate(candidates):
        res = executor(
            profiles_root=profiles_dir,
            profile_name=prof_name,
            brave_path=brave_path,
            media_files=media_files,
            prompt_text=prompt_text,
            save_response=out_path,
            timeout_sec=timeout_sec,
            keep_open=keep_open,
            dry_run=dry_run,
            chat_url=chat_url,
        )
        last_res = res
        attempts.append({"profile": prof_name, "ok": bool(res.get("ok")), "status": res.get("status")})

        if dry_run:
            return {
                "ok": bool(res.get("ok")),
                "status": "DRY_RUN",
                "dry_run": True,
                "cache_hit": False,
                "cache_key": cache_key,
                "task": resolved_task,
                "media_type": media_type,
                "format": fmt,
                "candidate_profiles": candidates,
                "inspections": inspections,
                "warnings": warnings,
                "prompt_chars": len(prompt_text),
                "brave_plan": res,
            }

        if res.get("ok"):
            resp_text = res.get("response_text", "")
            validation = vh.validate_response_text(resp_text, fmt=fmt)
            saved_path = res.get("saved_response")

            if cache_key and resp_text and validation.get("ok"):
                saved_cache = vh.cache_save(
                    cache_dir,
                    cache_key,
                    resp_text,
                    meta={
                        "task": resolved_task,
                        "goal": goal.strip(),
                        "format": fmt,
                        "lang": lang,
                        "media_files": [str(p.expanduser().resolve()) for p in media_files],
                        "profile_used": prof_name,
                        "chat_url": res.get("chat_url"),
                    },
                )
                if not saved_path:
                    saved_path = saved_cache["response_path"]

            output: dict[str, Any] = {
                "ok": True,
                "status": "OK",
                "cache_hit": False,
                "cache_key": cache_key,
                "task": resolved_task,
                "format": fmt,
                "profile_used": prof_name,
                "attempts": attempts,
                "chat_url": res.get("chat_url"),
                "saved_path": saved_path,
                "approx_tokens": validation.get("approx_tokens", res.get("approx_tokens", 0)),
                "validation": validation,
                "warnings": warnings + validation.get("warnings", []),
            }
            if not summary_only:
                output["response_text"] = resp_text
            return output

        # Never rotate past manual auth / CAPTCHA gates — stop immediately for user action
        if res.get("status") in ("AUTH_REQUIRED", "CAPTCHA_REQUIRED"):
            return {
                "ok": False,
                "status": res.get("status"),
                "profile_used": prof_name,
                "attempts": attempts,
                "error": res.get("error"),
                "warnings": warnings,
            }

        # Only rotate on QUOTA_EXCEEDED if auto_rotate is enabled and more candidates remain
        if res.get("status") == "QUOTA_EXCEEDED" and auto_rotate and idx + 1 < len(candidates):
            continue
        break

    return {
        "ok": False,
        "status": last_res.get("status", "FAILED"),
        "attempts": attempts,
        "error": last_res.get("error", "Unknown error running Gemini Web in Brave."),
        "warnings": warnings,
    }


def run_self_test() -> dict[str, Any]:
    checks: list[dict[str, Any]] = []

    def record(name: str, passed: bool, detail: str = "") -> None:
        checks.append({"check": name, "passed": passed, "detail": detail})

    sample_md_resp = (
        "## 1. Tóm tắt ngắn (Executive Summary)\n"
        "- Video quay màn hình thử nghiệm chức năng lưu hồ sơ, phát hiện lỗi định dạng số điện thoại.\n\n"
        "## 2. Diễn biến theo mốc thời gian (Timeline) / Bố cục trực quan\n"
        "| Mốc thời gian / Vùng | Hình ảnh quan sát được | Âm thanh / Lời nói / Chữ trên màn hình | Ghi chú liên quan tác vụ |\n"
        "| :--- | :--- | :--- | :--- |\n"
        "| 00:00 - 00:10 | Bấm nút Save Changes | Toast: Invalid phone | Xảy ra lỗi ngay khi bấm |\n\n"
        "## 3. Văn bản & Dữ liệu trích xuất (OCR / Transcript trọng yếu)\n"
        "- `Invalid phone`\n\n"
        "## 4. Phân tích chuyên sâu theo tác vụ\n"
        "- Kiểm tra lại regex số điện thoại.\n\n"
        "## 5. Độ tin cậy & Khoảng trống thông tin (Uncertainties & Gaps)\n"
        "- Độ rõ nét: Cao. Không có khoảng trống đáng kể."
    )

    with tempfile.TemporaryDirectory(prefix="gwv_orch_test_") as tmp:
        tmp_path = Path(tmp)
        profiles_dir = tmp_path / "profiles"
        cache_dir = tmp_path / "cache"
        vid = tmp_path / "demo_bug.mp4"
        vid.write_bytes(b"synthetic-video-payload-123456")

        bg.cmd_profile_create(profiles_dir, "acc1", label="Account 1", make_default=True)
        bg.cmd_profile_create(profiles_dir, "acc2", label="Account 2", make_default=False)

        # 1. Dry-run orchestration test (zero Brave launch)
        dry = run_pipeline(
            media_files=[vid],
            goal="Tìm lỗi khi bấm lưu",
            task="auto",
            auto_rotate=True,
            dry_run=True,
            profiles_root=profiles_dir,
            cache_root=cache_dir,
        )
        record(
            "orchestrator_dry_run_auto_task",
            bool(dry.get("ok") and dry.get("status") == "DRY_RUN" and dry.get("task") == "video-summary"),
            f"task={dry.get('task')}, candidates={dry.get('candidate_profiles')}",
        )

        # 2. Auto-rotation mock: acc1 -> QUOTA_EXCEEDED, acc2 -> OK + saves cache
        call_log: list[str] = []

        def mock_rotate_executor(**kwargs: Any) -> dict[str, Any]:
            prof = kwargs["profile_name"]
            call_log.append(prof)
            if prof == "acc1":
                bg.set_profile_cooldown(profiles_dir, "acc1", minutes=60)
                return {"ok": False, "status": "QUOTA_EXCEEDED", "profile": "acc1", "error": "Quota hit"}
            return {
                "ok": True,
                "status": "OK",
                "profile": prof,
                "chat_url": "https://gemini.google.com/app/mockthread99",
                "response_text": sample_md_resp,
                "approx_tokens": 120,
            }

        res1 = run_pipeline(
            media_files=[vid],
            goal="Tìm lỗi khi bấm lưu",
            task="ui-bug",
            auto_rotate=True,
            profiles_root=profiles_dir,
            cache_root=cache_dir,
            ask_fn=mock_rotate_executor,
        )
        record(
            "auto_rotate_quota_acc1_to_acc2",
            bool(res1.get("ok") and res1.get("profile_used") == "acc2" and call_log == ["acc1", "acc2"]),
            f"calls={call_log}, profile_used={res1.get('profile_used')}",
        )

        # 3. Repeat same query -> instant 0-quota cache hit (executor MUST NOT be called again!)
        res2 = run_pipeline(
            media_files=[vid],
            goal="Tìm lỗi khi bấm lưu",
            task="ui-bug",
            auto_rotate=True,
            profiles_root=profiles_dir,
            cache_root=cache_dir,
            ask_fn=mock_rotate_executor,
        )
        record(
            "repeat_query_zero_quota_cache_hit",
            bool(res2.get("ok") and res2.get("cache_hit") is True and len(call_log) == 2 and res2.get("chat_url") == "https://gemini.google.com/app/mockthread99"),
            f"status={res2.get('status')}, total_exec_calls={len(call_log)}",
        )

        # 4. AUTH_REQUIRED stops immediately (does NOT silently bypass or rotate past auth gate)
        bg.clear_profile_cooldown(profiles_dir, "acc1")
        auth_calls: list[str] = []

        def mock_auth_executor(**kwargs: Any) -> dict[str, Any]:
            auth_calls.append(kwargs["profile_name"])
            return {"ok": False, "status": "AUTH_REQUIRED", "profile": kwargs["profile_name"], "error": "Please sign in"}

        res_auth = run_pipeline(
            media_files=[vid],
            goal="Câu hỏi mới hoàn toàn",
            task="ui-bug",
            auto_rotate=True,
            use_cache=False,
            profiles_root=profiles_dir,
            cache_root=cache_dir,
            ask_fn=mock_auth_executor,
        )
        record(
            "auth_required_stops_immediately",
            bool(not res_auth.get("ok") and res_auth.get("status") == "AUTH_REQUIRED" and auth_calls == ["acc1"]),
            f"auth_calls={auth_calls}",
        )

    return {
        "ok": all(c["passed"] for c in checks),
        "total": len(checks),
        "passed": sum(1 for c in checks if c["passed"]),
        "failed": sum(1 for c in checks if not c["passed"]),
        "checks": checks,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="One-command Gemini Web Vision runner (cache + Brave multi-profile + validation).")
    parser.add_argument("--self-test", action="store_true", help="Run safe offline self-tests.")
    parser.add_argument("--file", action="append", default=[], help="Local media file path (repeatable).")
    parser.add_argument("--task", choices=("auto",) + vh.VALID_TASKS, default="auto", help="Analysis task profile.")
    parser.add_argument("--goal", default="", help="Exact analysis goal from the user.")
    parser.add_argument("--format", choices=vh.VALID_FORMATS, default="markdown", help="Output format.")
    parser.add_argument("--lang", choices=("vi", "en"), default="vi")
    parser.add_argument("--profile", help="Specific Brave account profile name.")
    parser.add_argument("--auto-rotate", action="store_true", help="Rotate to next ready Brave profile on QUOTA_EXCEEDED.")
    parser.add_argument("--chat-url", help="Reuse an existing Gemini Web chat URL for follow-ups without re-uploading.")
    parser.add_argument("--no-cache", action="store_true", help="Bypass local cache lookup.")
    parser.add_argument("--out", help="Optional path to save the final analysis text.")
    parser.add_argument("--summary-only", action="store_true", help="Omit full response_text from stdout JSON.")
    parser.add_argument("--timeout", type=int, default=180)
    parser.add_argument("--keep-open", action="store_true")
    parser.add_argument("--dry-run", action="store_true", help="Plan everything without launching Brave.")
    parser.add_argument("--profiles-dir", help="Override Brave profiles root.")
    parser.add_argument("--cache-dir", help="Override local cache root.")
    parser.add_argument("--brave-path", help="Explicit path to brave.exe.")

    args = parser.parse_args(argv)
    if args.self_test:
        res = run_self_test()
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res.get("ok") else 1

    if not args.goal.strip():
        print(json.dumps({"ok": False, "error": "--goal is required (or pass --self-test)."}, ensure_ascii=False, indent=2))
        return 1

    res = run_pipeline(
        media_files=[Path(f) for f in args.file],
        goal=args.goal,
        task=args.task,
        fmt=args.format,
        lang=args.lang,
        profile=args.profile,
        auto_rotate=args.auto_rotate,
        chat_url=args.chat_url,
        use_cache=not args.no_cache,
        out_path=Path(args.out) if args.out else None,
        summary_only=args.summary_only,
        timeout_sec=args.timeout,
        keep_open=args.keep_open,
        dry_run=args.dry_run,
        profiles_root=Path(args.profiles_dir).expanduser().resolve() if args.profiles_dir else None,
        cache_root=Path(args.cache_dir).expanduser().resolve() if args.cache_dir else None,
        brave_path=args.brave_path,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
