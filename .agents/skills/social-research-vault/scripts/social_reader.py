#!/usr/bin/env python3
"""9-platform Social Media Reader using 2 isolated Brave profiles + `yt-dlp`.

Profile split (stored outside Git in %LOCALAPPDATA%/AI-Vision/brave-profiles/):
- `social-global` : YouTube, TikTok, Facebook, Instagram, Threads, X (Twitter)
- `social-cn`     : Douyin (抖音), Xiaohongshu (小红书), Bilibili (哔哩哔哩)

Safety guarantees:
- NEVER stores passwords, cookies, or tokens; relies solely on user's manual login in Brave.
- Stops immediately on Sign-In walls, QR/SMS login, 2FA, or CAPTCHA / slider checks
  (English, Vietnamese, and Chinese markers) — never attempts to bypass.
- Supports `--dry-run` on `init-profiles`, `login`, `fetch-ytdlp`, and `fetch-page`.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

# Import sibling vault_manager and sibling skill brave_gemini cleanly
SCRIPT_DIR = Path(__file__).resolve().parent
SKILLS_ROOT = SCRIPT_DIR.parents[1]
GEMINI_SCRIPTS = SKILLS_ROOT / "gemini-web-vision" / "scripts"
for p in (SCRIPT_DIR, GEMINI_SCRIPTS):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import brave_gemini as bg  # noqa: E402
import vault_manager as vm  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

GLOBAL_PLATFORMS = {"youtube", "tiktok", "facebook", "instagram", "threads", "x"}
CN_PLATFORMS = {"douyin", "xiaohongshu", "bilibili"}
YTDLP_FIRST_PLATFORMS = {"youtube", "tiktok", "bilibili"}

SOCIAL_PROFILE_SPECS = {
    "social-global": {
        "label": "Mạng xã hội Quốc tế (YT, TikTok, FB, IG, Threads, X)",
        "default_urls": [
            "https://www.youtube.com/",
            "https://www.tiktok.com/",
            "https://www.facebook.com/",
            "https://www.instagram.com/",
            "https://www.threads.net/",
            "https://x.com/",
        ],
    },
    "social-cn": {
        "label": "Mạng xã hội Trung Quốc (Douyin, Xiaohongshu, Bilibili)",
        "default_urls": [
            "https://www.douyin.com/",
            "https://www.xiaohongshu.com/",
            "https://www.bilibili.com/",
        ],
    },
}


def route_url(url: str) -> dict[str, Any]:
    platform = vm.detect_platform_from_url(url)
    canonical = vm.canonicalize_url(url)
    profile = "social-cn" if platform in CN_PLATFORMS else "social-global"
    strategy = "ytdlp-first" if platform in YTDLP_FIRST_PLATFORMS else "brave-profile"
    return {
        "ok": True,
        "url": url.strip(),
        "canonical_url": canonical,
        "platform": platform,
        "recommended_profile": profile,
        "recommended_strategy": strategy,
    }


def detect_social_auth_or_captcha(url: str, body_text: str) -> str | None:
    lower_url = (url or "").lower()
    sample = (body_text or "")[:2000].lower()

    captcha_markers = (
        "verify you are human",
        "drag the slider",
        "puzzle piece",
        "recaptcha",
        "hcaptcha",
        "cloudflare",
        "unusual traffic",
        "请完成安全验证",
        "滑动验证",
        "拖动滑块",
        "人机验证",
        "安全验证",
        "验证码",
        "xác minh bạn không phải là robot",
    )
    if any(m in sample for m in captcha_markers) or any(k in lower_url for k in ("captcha", "verify", "checkpoint")):
        return "CAPTCHA_REQUIRED"

    auth_url_markers = (
        "/login",
        "/signin",
        "/accounts/login",
        "i/flow/login",
        "passport.bilibili.com",
        "accounts.google.com",
    )
    auth_text_markers = (
        "log in to continue",
        "sign in to x",
        "log into facebook",
        "you must log in to continue",
        "扫码登录",
        "立即登录",
        "登录后查看",
        "手机号登录",
        "đăng nhập để tiếp tục",
    )
    if any(k in lower_url for k in auth_url_markers):
        return "AUTH_REQUIRED"
    if len(sample) < 600 and any(m in sample for m in auth_text_markers):
        return "AUTH_REQUIRED"
    return None


def cmd_init_profiles(profiles_root: Path, dry_run: bool = False) -> dict[str, Any]:
    reg = bg.load_registry(profiles_root)
    planned: list[dict[str, Any]] = []
    for prof_name, spec in SOCIAL_PROFILE_SPECS.items():
        exists = prof_name in reg["profiles"]
        if exists:
            planned.append({"name": prof_name, "action": "already_exists", "dir": reg["profiles"][prof_name]["dir"]})
            continue
        if dry_run:
            planned.append(
                {
                    "name": prof_name,
                    "action": "would_create",
                    "label": spec["label"],
                    "dir": str(bg.profile_dir_for(profiles_root, prof_name)),
                }
            )
        else:
            res = bg.cmd_profile_create(profiles_root, prof_name, label=spec["label"], make_default=False)
            planned.append(
                {
                    "name": prof_name,
                    "action": "created" if res.get("ok") else "error",
                    "dir": res.get("profile", {}).get("dir"),
                    "error": res.get("error"),
                }
            )
    return {
        "ok": True,
        "dry_run": dry_run,
        "profiles_root": str(profiles_root),
        "profiles": planned,
    }


def cmd_login(
    profiles_root: Path,
    profile_name: str,
    brave_path: str | None,
    start_url: str | None = None,
    dry_run: bool = False,
    wait: bool = False,
) -> dict[str, Any]:
    brave_exe = bg.find_brave_executable(brave_path)
    if not brave_exe:
        return {"ok": False, "error": "Brave Browser executable not found."}

    try:
        name, entry = bg.resolve_profile(profiles_root, profile_name)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}

    urls = [start_url] if start_url else SOCIAL_PROFILE_SPECS.get(name, {}).get("default_urls", ["about:blank"])
    pdir = Path(entry["dir"]).resolve()
    cmd = [
        str(brave_exe),
        f"--user-data-dir={pdir}",
        "--no-first-run",
        "--no-default-browser-check",
        *urls,
    ]
    if dry_run:
        return {
            "ok": True,
            "dry_run": True,
            "profile": name,
            "profile_dir": str(pdir),
            "urls": urls,
            "command": cmd,
            "note": "Dry-run only: Brave was NOT launched.",
        }

    pdir.mkdir(parents=True, exist_ok=True)
    popen_kwargs: dict[str, Any] = {}
    if sys.platform == "win32":
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = 1  # SW_SHOWNORMAL (do not inherit SW_HIDE from headless shells)
        popen_kwargs["startupinfo"] = si
    proc = subprocess.Popen(cmd, **popen_kwargs)
    result = {
        "ok": True,
        "dry_run": False,
        "profile": name,
        "profile_dir": str(pdir),
        "urls": urls,
        "pid": proc.pid,
        "waiting": wait,
        "note": (
            f"Brave opened for isolated profile '{name}'. Sign in manually to the social accounts you need "
            "(including QR/SMS/2FA/CAPTCHA), then close that Brave window so the profile is unlocked."
        ),
    }
    if wait:
        print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
        proc.wait()
        result["closed"] = True
        result["brave_session_initialized"] = bg.is_profile_initialized(pdir)
    return result


def cmd_fetch_ytdlp(
    url: str,
    download_video: bool = False,
    out_dir: Path | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    ytdlp = shutil.which("yt-dlp")
    if not ytdlp:
        return {"ok": False, "error": "yt-dlp not found in PATH."}

    route = route_url(url)
    meta_cmd = [ytdlp, "--dump-single-json", "--no-warnings", "--skip-download", url]

    dl_cmd: list[str] | None = None
    target_dir = (out_dir or (Path.cwd() / "temp")).expanduser().resolve()
    if download_video:
        dl_cmd = [
            ytdlp,
            "--no-warnings",
            "-f",
            "bestvideo[height<=720][ext=mp4]+bestaudio[ext=m4a]/best[height<=720][ext=mp4]/best[height<=720]",
            "--merge-output-format",
            "mp4",
            "-o",
            str(target_dir / "%(extractor)s_%(id)s.%(ext)s"),
            url,
        ]

    if dry_run:
        return {
            "ok": True,
            "dry_run": True,
            "route": route,
            "meta_command": meta_cmd,
            "download_command": dl_cmd,
            "note": "Dry-run only: yt-dlp was NOT executed.",
        }

    proc = subprocess.run(meta_cmd, capture_output=True, text=True, timeout=60, check=False)
    if proc.returncode != 0 or not proc.stdout.strip():
        return {
            "ok": False,
            "status": "YTDLP_FAILED",
            "route": route,
            "error": (proc.stderr or proc.stdout or "yt-dlp failed")[-600:],
            "suggestion": f"Fallback to Brave profile '{route['recommended_profile']}' via `social_reader.py fetch-page`.",
        }

    raw = json.loads(proc.stdout)
    upload_date = raw.get("upload_date") or ""
    if re.match(r"^\d{8}$", upload_date):
        upload_date = f"{upload_date[:4]}-{upload_date[4:6]}-{upload_date[6:8]}"

    downloaded_path: str | None = None
    if dl_cmd:
        target_dir.mkdir(parents=True, exist_ok=True)
        dl_proc = subprocess.run(dl_cmd + ["--print", "after_move:filepath"], capture_output=True, text=True, timeout=300, check=False)
        if dl_proc.returncode == 0 and dl_proc.stdout.strip():
            downloaded_path = dl_proc.stdout.strip().splitlines()[-1].strip()

    sub_langs = sorted(set((raw.get("subtitles") or {}).keys()) | set((raw.get("automatic_captions") or {}).keys()))

    return {
        "ok": True,
        "status": "OK",
        "source": "yt-dlp",
        "platform": route["platform"],
        "url": url,
        "canonical_url": route["canonical_url"],
        "title": raw.get("title") or "",
        "author": raw.get("uploader") or raw.get("channel") or "",
        "publish_date": upload_date,
        "duration_seconds": raw.get("duration"),
        "view_count": raw.get("view_count"),
        "like_count": raw.get("like_count"),
        "tags": (raw.get("tags") or [])[:20],
        "subtitle_languages": sub_langs[:15],
        "description": (raw.get("description") or "")[:4000],
        "downloaded_video": downloaded_path,
    }


def cmd_fetch_page(
    profiles_root: Path,
    url: str,
    profile_override: str | None,
    brave_path: str | None,
    save_text: Path | None,
    screenshot_path: Path | None,
    wait_sec: float,
    keep_open: bool,
    dry_run: bool,
) -> dict[str, Any]:
    brave_exe = bg.find_brave_executable(brave_path)
    if not brave_exe:
        return {"ok": False, "error": "Brave Browser executable not found."}

    route = route_url(url)
    chosen_profile = profile_override or route["recommended_profile"]
    try:
        name, entry = bg.resolve_profile(profiles_root, chosen_profile)
    except ValueError as exc:
        return {
            "ok": False,
            "status": "NO_PROFILE",
            "error": f"{exc} Run `social_reader.py init-profiles` first.",
        }

    pdir = Path(entry["dir"]).resolve()
    port = bg.find_free_localhost_port()
    cmd = bg.build_cdp_command(brave_exe, pdir, port, target_url=url)

    if dry_run:
        return {
            "ok": True,
            "dry_run": True,
            "route": route,
            "profile": name,
            "profile_dir": str(pdir),
            "brave_session_initialized": bg.is_profile_initialized(pdir),
            "save_text": str(save_text) if save_text else None,
            "screenshot_path": str(screenshot_path) if screenshot_path else None,
            "planned_command": cmd,
            "note": "Dry-run only: Brave was NOT launched.",
        }

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return {"ok": False, "error": "Python `playwright` package is required."}

    pdir.mkdir(parents=True, exist_ok=True)
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        if not bg.wait_for_cdp(port, timeout_sec=20.0):
            return {
                "ok": False,
                "status": "CDP_UNAVAILABLE",
                "profile": name,
                "error": f"Brave did not expose CDP on 127.0.0.1:{port}. Close any open Brave window using profile '{name}' first.",
            }

        with sync_playwright() as pw:
            browser = pw.chromium.connect_over_cdp(f"http://127.0.0.1:{port}")
            context = browser.contexts[0] if browser.contexts else browser.new_context()
            page = context.pages[0] if context.pages else context.new_page()
            if page.url in ("about:blank", ""):
                page.goto(url, wait_until="domcontentloaded", timeout=30000)

            time.sleep(wait_sec)
            body_text = ""
            try:
                body_text = page.inner_text("body")
            except Exception:
                pass

            gate = detect_social_auth_or_captcha(page.url, body_text)
            if gate:
                return {
                    "ok": False,
                    "status": gate,
                    "profile": name,
                    "platform": route["platform"],
                    "url": page.url,
                    "error": (
                        f"Page requires manual user verification ({gate}) on profile '{name}'. "
                        f"Run `social_reader.py login --profile {name} --url \"{url}\"` and complete it manually."
                    ),
                }

            meta = page.evaluate(
                """() => {
                    const pick = sel => {
                        const el = document.querySelector(sel);
                        return el ? (el.content || el.textContent || '').trim() : '';
                    };
                    return {
                        title: document.title || '',
                        og_title: pick('meta[property="og:title"]'),
                        og_description: pick('meta[property="og:description"]') || pick('meta[name="description"]'),
                        canonical: pick('link[rel="canonical"]') || location.href
                    };
                }"""
            )

            cleaned_lines = [ln.strip() for ln in body_text.splitlines() if ln.strip()]
            cleaned_text = "\n".join(cleaned_lines)[:12000]

            if save_text:
                out_t = save_text.expanduser().resolve()
                out_t.parent.mkdir(parents=True, exist_ok=True)
                out_t.write_text(cleaned_text, encoding="utf-8")

            saved_shot: str | None = None
            if screenshot_path:
                out_s = screenshot_path.expanduser().resolve()
                out_s.parent.mkdir(parents=True, exist_ok=True)
                page.screenshot(path=str(out_s), full_page=False)
                saved_shot = str(out_s)

            return {
                "ok": True,
                "status": "OK",
                "source": "brave-page",
                "profile": name,
                "platform": route["platform"],
                "url": page.url,
                "canonical_url": route["canonical_url"],
                "title": meta.get("og_title") or meta.get("title") or "",
                "description": meta.get("og_description") or "",
                "text_chars": len(cleaned_text),
                "saved_text": str(save_text.expanduser().resolve()) if save_text else None,
                "screenshot_path": saved_shot,
                "extracted_text": cleaned_text,
            }
    finally:
        if not keep_open:
            try:
                proc.terminate()
                proc.wait(timeout=5)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass


def run_self_test() -> dict[str, Any]:
    checks: list[dict[str, Any]] = []

    def record(name: str, passed: bool, detail: str = "") -> None:
        checks.append({"check": name, "passed": passed, "detail": detail})

    # 1. Verify all 9 platforms map to expected platform name + 2 Brave profiles
    expected_routes = [
        ("https://www.youtube.com/watch?v=abc123", "youtube", "social-global", "ytdlp-first"),
        ("https://www.tiktok.com/@user/video/123456", "tiktok", "social-global", "ytdlp-first"),
        ("https://www.facebook.com/reel/123456", "facebook", "social-global", "brave-profile"),
        ("https://www.instagram.com/p/C12345/", "instagram", "social-global", "brave-profile"),
        ("https://www.threads.net/@user/post/123", "threads", "social-global", "brave-profile"),
        ("https://x.com/user/status/123456", "x", "social-global", "brave-profile"),
        ("https://www.douyin.com/video/732100000", "douyin", "social-cn", "brave-profile"),
        ("https://www.xiaohongshu.com/explore/65abc", "xiaohongshu", "social-cn", "brave-profile"),
        ("https://www.bilibili.com/video/BV1xx411c7mD", "bilibili", "social-cn", "ytdlp-first"),
    ]
    bad_routes = []
    for url, exp_plat, exp_prof, exp_strat in expected_routes:
        r = route_url(url)
        if (r["platform"], r["recommended_profile"], r["recommended_strategy"]) != (exp_plat, exp_prof, exp_strat):
            bad_routes.append((url, r))
    record("route_all_9_platforms_to_2_profiles", len(bad_routes) == 0, f"checked=9, mismatches={len(bad_routes)}")

    # 2. Verify CN/EN/VI CAPTCHA & auth detection guards
    cn_cap = detect_social_auth_or_captcha("https://www.douyin.com/video/1", "请完成安全验证 拖动滑块") == "CAPTCHA_REQUIRED"
    cn_auth = detect_social_auth_or_captcha("https://www.xiaohongshu.com/explore/1", "扫码登录 小红书") == "AUTH_REQUIRED"
    en_auth = detect_social_auth_or_captcha("https://x.com/i/flow/login", "Sign in to X") == "AUTH_REQUIRED"
    record("cn_and_global_auth_captcha_guards", cn_cap and cn_auth and en_auth, f"cn_cap={cn_cap}, cn_auth={cn_auth}, en_auth={en_auth}")

    # 3. Verify init-profiles, login --dry-run, fetch-ytdlp --dry-run, fetch-page --dry-run in temp dir
    with tempfile.TemporaryDirectory(prefix="srv_social_test_") as tmp:
        proot = Path(tmp) / "brave-profiles"
        init_res = cmd_init_profiles(proot, dry_run=False)
        names = {p["name"] for p in init_res["profiles"]}
        record("init_two_social_profiles", bool(init_res["ok"] and names == {"social-global", "social-cn"}), f"profiles={sorted(names)}")

        l_glob = cmd_login(proot, "social-global", None, dry_run=True)
        l_cn = cmd_login(proot, "social-cn", None, dry_run=True)
        record(
            "login_dry_run_isolated_profiles",
            bool(l_glob["ok"] and l_cn["ok"] and l_glob["profile_dir"] != l_cn["profile_dir"]),
            f"global!=cn: {l_glob.get('profile_dir') != l_cn.get('profile_dir')}",
        )

        yt_dry = cmd_fetch_ytdlp("https://www.bilibili.com/video/BV1xx411c7mD", download_video=True, out_dir=Path(tmp), dry_run=True)
        record("fetch_ytdlp_dry_run", bool(yt_dry.get("ok") and yt_dry.get("dry_run") and yt_dry.get("download_command")), "yt-dlp found")

        pg_dry = cmd_fetch_page(proot, "https://www.xiaohongshu.com/explore/65abc", None, None, None, None, 3.0, False, dry_run=True)
        record(
            "fetch_page_dry_run_auto_routes_cn",
            bool(pg_dry.get("ok") and pg_dry.get("profile") == "social-cn"),
            f"profile={pg_dry.get('profile')}",
        )

    return {
        "ok": all(c["passed"] for c in checks),
        "total": len(checks),
        "passed": sum(1 for c in checks if c["passed"]),
        "failed": sum(1 for c in checks if not c["passed"]),
        "checks": checks,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="9-platform Social Media Reader (2 Brave profiles + yt-dlp).")
    parser.add_argument("--profiles-dir", help="Override Brave profiles root.")
    parser.add_argument("--brave-path", help="Explicit path to brave.exe.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_det = sub.add_parser("detect", help="Detect platform, canonical URL, and recommended Brave profile.")
    p_det.add_argument("url")

    p_init = sub.add_parser("init-profiles", help="Create `social-global` and `social-cn` Brave profiles.")
    p_init.add_argument("--dry-run", action="store_true")

    p_log = sub.add_parser("login", help="Open Brave with `social-global` or `social-cn` for manual login.")
    p_log.add_argument("--profile", required=True, help="social-global or social-cn")
    p_log.add_argument("--url", help="Optional specific platform URL to open.")
    p_log.add_argument("--wait", action="store_true", help="Keep process alive until the user closes Brave.")
    p_log.add_argument("--dry-run", action="store_true")

    p_yt = sub.add_parser("fetch-ytdlp", help="Fetch public metadata/transcripts (and optional <=720p video) via yt-dlp.")
    p_yt.add_argument("url")
    p_yt.add_argument("--download-video", action="store_true")
    p_yt.add_argument("--out-dir", help="Directory for downloaded temporary video.")
    p_yt.add_argument("--dry-run", action="store_true")

    p_pg = sub.add_parser("fetch-page", help="Open URL in Brave (`social-global` or `social-cn`) and extract clean page text.")
    p_pg.add_argument("url")
    p_pg.add_argument("--profile", help="Override recommended profile (social-global or social-cn).")
    p_pg.add_argument("--save-text", help="Optional path to save extracted text.")
    p_pg.add_argument("--screenshot", help="Optional path to save viewport screenshot for gemini-web-vision.")
    p_pg.add_argument("--wait", type=float, default=4.0, help="Seconds to wait for page hydration.")
    p_pg.add_argument("--keep-open", action="store_true")
    p_pg.add_argument("--dry-run", action="store_true")

    sub.add_parser("self-test", help="Run offline self-tests without launching Brave or accessing the network.")

    args = parser.parse_args(argv)
    profiles_root = Path(args.profiles_dir).expanduser().resolve() if args.profiles_dir else bg.get_default_profiles_root()

    if args.command == "detect":
        print(json.dumps(route_url(args.url), ensure_ascii=False, indent=2))
        return 0

    if args.command == "init-profiles":
        res = cmd_init_profiles(profiles_root, dry_run=args.dry_run)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res.get("ok") else 1

    if args.command == "login":
        res = cmd_login(
            profiles_root,
            args.profile,
            args.brave_path,
            start_url=args.url,
            dry_run=args.dry_run,
            wait=args.wait,
        )
        if not args.wait or args.dry_run or not res.get("ok"):
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            print(json.dumps({"ok": True, "profile": res["profile"], "closed": True, "brave_session_initialized": res.get("brave_session_initialized")}, ensure_ascii=False, indent=2))
        return 0 if res.get("ok") else 1

    if args.command == "fetch-ytdlp":
        res = cmd_fetch_ytdlp(
            args.url,
            download_video=args.download_video,
            out_dir=Path(args.out_dir) if args.out_dir else None,
            dry_run=args.dry_run,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res.get("ok") else 1

    if args.command == "fetch-page":
        res = cmd_fetch_page(
            profiles_root=profiles_root,
            url=args.url,
            profile_override=args.profile,
            brave_path=args.brave_path,
            save_text=Path(args.save_text) if args.save_text else None,
            screenshot_path=Path(args.screenshot) if args.screenshot else None,
            wait_sec=args.wait,
            keep_open=args.keep_open,
            dry_run=args.dry_run,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res.get("ok") else 1

    if args.command == "self-test":
        res = run_self_test()
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res.get("ok") else 1

    return 1


if __name__ == "__main__":
    sys.exit(main())
