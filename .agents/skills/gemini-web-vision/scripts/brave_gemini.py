#!/usr/bin/env python3
"""Brave Browser per-account profile manager & Gemini Web runner for `gemini-web-vision`.

Design guarantees:
- Each Gemini/Google account gets its OWN isolated Brave `--user-data-dir` folder
  stored outside the workspace (default: %LOCALAPPDATA%/AI-Vision/brave-profiles/<name>).
- NEVER stores passwords, cookies, session tokens, or creates credentials.
  Brave natively persists the user's own manual sign-in inside each profile directory.
- Stops immediately on Google Sign-In, 2FA, or CAPTCHA (never attempts to bypass).
- Supports multi-file upload, follow-up via `--chat-url`, DOM-to-Markdown extraction,
  per-account quota cooldown tracking, and `--dry-run` for safe offline testing.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

# Ensure UTF-8 output on Windows consoles
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

GEMINI_APP_URL = "https://gemini.google.com/app"
PROFILE_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")
DEFAULT_COOLDOWN_MINUTES = 60
NON_GEMINI_PROFILE_PREFIXES = ("social-",)


def is_gemini_account_profile(name: str) -> bool:
    """Return True for profiles intended for Gemini Web rotation (excludes social-* profiles)."""
    lowered = name.strip().lower()
    return not any(lowered.startswith(prefix) for prefix in NON_GEMINI_PROFILE_PREFIXES)

# High-fidelity DOM -> GitHub-Flavored Markdown extractor executed inside the browser
# on Gemini Web's latest model-response container so H2 headings, tables, lists, and
# fenced code blocks survive extraction cleanly.
DOM_TO_MARKDOWN_JS = r"""(root) => {
  function normInline(s) {
    return (s || '').replace(/\u00a0/g, ' ').replace(/\s+/g, ' ');
  }
  function escapeCell(s) {
    return normInline(s).trim().replace(/\|/g, '\\|');
  }
  function renderChildren(node, ctx) {
    let out = '';
    for (const child of node.childNodes) {
      out += renderNode(child, ctx);
    }
    return out;
  }
  function renderTable(table) {
    const rows = Array.from(table.querySelectorAll('tr'));
    if (!rows.length) return '';
    const matrix = rows.map(tr =>
      Array.from(tr.children)
        .filter(el => el.tagName === 'TH' || el.tagName === 'TD')
        .map(cell => escapeCell(renderChildren(cell, { inTable: true })))
    ).filter(r => r.length > 0);
    if (!matrix.length) return '';
    const colCount = Math.max(...matrix.map(r => r.length));
    const pad = r => r.concat(Array(Math.max(0, colCount - r.length)).fill(''));
    const header = pad(matrix[0]);
    const sep = Array(colCount).fill(':---');
    const lines = [
      '| ' + header.join(' | ') + ' |',
      '| ' + sep.join(' | ') + ' |',
      ...matrix.slice(1).map(r => '| ' + pad(r).join(' | ') + ' |')
    ];
    return '\n\n' + lines.join('\n') + '\n\n';
  }
  function renderNode(node, ctx) {
    if (!node) return '';
    if (node.nodeType === Node.TEXT_NODE) {
      return ctx.inPre ? (node.nodeValue || '') : normInline(node.nodeValue || '');
    }
    if (node.nodeType !== Node.ELEMENT_NODE) return '';
    const tag = node.tagName.toUpperCase();
    if (tag === 'SCRIPT' || tag === 'STYLE' || tag === 'BUTTON' || tag === 'SVG') return '';

    if (tag === 'BR') return ctx.inTable ? ' ' : '\n';
    if (tag === 'HR') return '\n\n---\n\n';
    if (/^H[1-6]$/.test(tag)) {
      const level = Number(tag.slice(1));
      const text = normInline(renderChildren(node, ctx)).trim();
      return text ? '\n\n' + '#'.repeat(level) + ' ' + text + '\n\n' : '';
    }
    if (tag === 'PRE') {
      const codeEl = node.querySelector('code');
      let lang = '';
      if (codeEl && codeEl.className) {
        const m = codeEl.className.match(/language-([a-zA-Z0-9_+-]+)/);
        if (m) lang = m[1];
      }
      const codeText = (codeEl ? codeEl.textContent : node.textContent || '').replace(/^\n+|\n+$/g, '');
      return '\n\n```' + lang + '\n' + codeText + '\n```\n\n';
    }
    if (tag === 'CODE') {
      const text = (node.textContent || '').trim();
      return text ? '`' + text.replace(/`/g, '\\`') + '`' : '';
    }
    if (tag === 'STRONG' || tag === 'B') {
      const text = renderChildren(node, ctx).trim();
      return text ? '**' + text + '**' : '';
    }
    if (tag === 'EM' || tag === 'I') {
      const text = renderChildren(node, ctx).trim();
      return text ? '*' + text + '*' : '';
    }
    if (tag === 'TABLE') {
      return renderTable(node);
    }
    if (tag === 'UL' || tag === 'OL') {
      const ordered = tag === 'OL';
      const depth = ctx.listDepth || 0;
      const indent = '  '.repeat(depth);
      const items = Array.from(node.children).filter(c => c.tagName === 'LI');
      const rendered = items.map((li, idx) => {
        const prefix = ordered ? `${idx + 1}. ` : '- ';
        const body = renderChildren(li, { ...ctx, listDepth: depth + 1 }).trim().replace(/\n{2,}/g, '\n' + indent + '  ');
        return indent + prefix + body;
      }).join('\n');
      return (depth === 0 ? '\n\n' : '\n') + rendered + (depth === 0 ? '\n\n' : '');
    }
    if (tag === 'BLOCKQUOTE') {
      const body = renderChildren(node, ctx).trim().split('\n').map(l => '> ' + l).join('\n');
      return '\n\n' + body + '\n\n';
    }
    if (tag === 'P') {
      const text = renderChildren(node, ctx).trim();
      return text ? '\n\n' + text + '\n\n' : '';
    }
    return renderChildren(node, ctx);
  }
  const raw = renderNode(root, { inPre: false, inTable: false, listDepth: 0 });
  return raw.replace(/\n{3,}/g, '\n\n').trim();
}"""


def now_dt() -> datetime:
    return datetime.now(timezone.utc).astimezone()


def now_iso() -> str:
    return now_dt().isoformat(timespec="seconds")


def parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except Exception:
        return None


def is_in_cooldown(entry: dict[str, Any], ref: datetime | None = None) -> bool:
    until = parse_iso(entry.get("cooldown_until"))
    if not until:
        return False
    check_time = ref or now_dt()
    return until > check_time


def get_default_profiles_root() -> Path:
    env_dir = os.environ.get("AI_VISION_PROFILES_DIR")
    if env_dir:
        return Path(env_dir).expanduser().resolve()
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        return Path(local_app_data) / "AI-Vision" / "brave-profiles"
    return Path.home() / ".ai-vision" / "brave-profiles"


def find_brave_executable(explicit_path: str | None = None) -> Path | None:
    candidates: list[Path] = []
    if explicit_path:
        candidates.append(Path(explicit_path).expanduser())
    env_brave = os.environ.get("BRAVE_EXECUTABLE")
    if env_brave:
        candidates.append(Path(env_brave).expanduser())

    if os.name == "nt":
        for env_key in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
            base = os.environ.get(env_key)
            if base:
                candidates.append(Path(base) / "BraveSoftware" / "Brave-Browser" / "Application" / "brave.exe")
    else:
        for cmd in ("brave-browser", "brave"):
            found = shutil.which(cmd)
            if found:
                candidates.append(Path(found))

    which_brave = shutil.which("brave.exe") or shutil.which("brave")
    if which_brave:
        candidates.append(Path(which_brave))

    for candidate in candidates:
        if candidate.exists() and candidate.is_file():
            return candidate.resolve()
    return None


def validate_profile_name(name: str) -> str:
    cleaned = name.strip().lower()
    if not PROFILE_NAME_RE.match(cleaned):
        raise ValueError(
            f"Invalid profile name {name!r}. Use lowercase letters, digits, '-' or '_' (1-32 chars, starting with letter/digit)."
        )
    return cleaned


def registry_path(profiles_root: Path) -> Path:
    return profiles_root / "profiles.json"


def load_registry(profiles_root: Path) -> dict[str, Any]:
    reg_file = registry_path(profiles_root)
    if not reg_file.exists():
        return {"default_profile": None, "profiles": {}}
    data = json.loads(reg_file.read_text(encoding="utf-8"))
    data.setdefault("default_profile", None)
    data.setdefault("profiles", {})
    return data


def save_registry(profiles_root: Path, data: dict[str, Any]) -> None:
    profiles_root.mkdir(parents=True, exist_ok=True)
    reg_file = registry_path(profiles_root)
    reg_file.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def profile_dir_for(profiles_root: Path, profile_name: str) -> Path:
    return (profiles_root / profile_name).resolve()


def is_profile_initialized(profile_dir: Path) -> bool:
    """Detect if Brave has already written user profile state into this directory."""
    return (profile_dir / "Default").exists() or (profile_dir / "Local State").exists()


def set_profile_cooldown(
    profiles_root: Path,
    profile_name: str,
    minutes: int = DEFAULT_COOLDOWN_MINUTES,
    reason: str = "QUOTA_EXCEEDED",
) -> str | None:
    reg = load_registry(profiles_root)
    if profile_name not in reg["profiles"]:
        return None
    until_iso = (now_dt() + timedelta(minutes=minutes)).isoformat(timespec="seconds")
    reg["profiles"][profile_name]["cooldown_until"] = until_iso
    reg["profiles"][profile_name]["cooldown_reason"] = reason
    save_registry(profiles_root, reg)
    return until_iso


def clear_profile_cooldown(profiles_root: Path, profile_name: str) -> dict[str, Any]:
    clean_name = validate_profile_name(profile_name)
    reg = load_registry(profiles_root)
    if clean_name not in reg["profiles"]:
        return {"ok": False, "error": f"Profile '{clean_name}' does not exist."}
    reg["profiles"][clean_name].pop("cooldown_until", None)
    reg["profiles"][clean_name].pop("cooldown_reason", None)
    save_registry(profiles_root, reg)
    return {"ok": True, "profile": clean_name, "cooldown_cleared": True}


def resolve_profile(profiles_root: Path, requested_name: str | None) -> tuple[str, dict[str, Any]]:
    reg = load_registry(profiles_root)
    profiles = reg["profiles"]
    target = requested_name or reg.get("default_profile")
    if not target:
        raise ValueError(
            "No profile specified and no default profile is configured. "
            "Run `profile create <name> --default` first."
        )
    target = validate_profile_name(target)
    if target not in profiles:
        available = ", ".join(sorted(profiles.keys())) or "(none)"
        raise ValueError(f"Profile '{target}' does not exist. Available profiles: {available}")
    return target, profiles[target]


def select_candidate_profiles(
    profiles_root: Path,
    requested_name: str | None = None,
    auto_rotate: bool = False,
) -> list[str]:
    """Return ordered list of Gemini profile names to try (respecting default, initialization, and cooldown)."""
    reg = load_registry(profiles_root)
    profiles = reg["profiles"]
    if not profiles:
        return []

    gemini_names = [name for name in sorted(profiles.keys()) if is_gemini_account_profile(name)]

    if requested_name:
        first = validate_profile_name(requested_name)
        if first not in profiles:
            available = ", ".join(sorted(profiles.keys())) or "(none)"
            raise ValueError(f"Profile '{first}' does not exist. Available profiles: {available}")
        if not auto_rotate:
            return [first]
        others = [
            name
            for name in gemini_names
            if name != first and not is_in_cooldown(profiles[name])
        ]
        # Prefer initialized fallback profiles first
        others.sort(key=lambda n: (not is_profile_initialized(Path(profiles[n]["dir"])), n))
        return [first] + others

    if not gemini_names:
        return []

    default_name = reg.get("default_profile")
    ordered = list(gemini_names)
    if default_name in ordered:
        ordered.remove(default_name)
        ordered.insert(0, default_name)

    if not auto_rotate:
        return [ordered[0]]

    # Partition into ready (not in cooldown) vs cooling down; prefer initialized profiles
    ready = [n for n in ordered if not is_in_cooldown(profiles[n])]
    ready.sort(
        key=lambda n: (
            n != default_name,
            not is_profile_initialized(Path(profiles[n]["dir"])),
            n,
        )
    )
    return ready if ready else [ordered[0]]


def cmd_profile_list(profiles_root: Path, brave_path: str | None) -> dict[str, Any]:
    reg = load_registry(profiles_root)
    brave = find_brave_executable(brave_path)
    items: list[dict[str, Any]] = []
    for name in sorted(reg["profiles"].keys()):
        entry = reg["profiles"][name]
        pdir = Path(entry.get("dir") or profile_dir_for(profiles_root, name))
        cooling = is_in_cooldown(entry)
        items.append(
            {
                "name": name,
                "label": entry.get("label") or name,
                "is_default": name == reg.get("default_profile"),
                "dir": str(pdir),
                "dir_exists": pdir.exists(),
                "brave_session_initialized": is_profile_initialized(pdir),
                "in_cooldown": cooling,
                "cooldown_until": entry.get("cooldown_until") if cooling else None,
                "created_at": entry.get("created_at"),
                "last_used_at": entry.get("last_used_at"),
            }
        )
    return {
        "ok": True,
        "profiles_root": str(profiles_root),
        "brave_executable": str(brave) if brave else None,
        "default_profile": reg.get("default_profile"),
        "count": len(items),
        "profiles": items,
    }


def cmd_profile_create(
    profiles_root: Path,
    name: str,
    label: str | None = None,
    make_default: bool = False,
) -> dict[str, Any]:
    clean_name = validate_profile_name(name)
    reg = load_registry(profiles_root)
    if clean_name in reg["profiles"]:
        return {"ok": False, "error": f"Profile '{clean_name}' already exists."}

    pdir = profile_dir_for(profiles_root, clean_name)
    pdir.mkdir(parents=True, exist_ok=True)

    entry = {
        "name": clean_name,
        "label": (label or clean_name).strip(),
        "dir": str(pdir),
        "created_at": now_iso(),
        "last_used_at": None,
    }
    reg["profiles"][clean_name] = entry
    if make_default or not reg.get("default_profile"):
        reg["default_profile"] = clean_name
    save_registry(profiles_root, reg)

    return {
        "ok": True,
        "profile": entry,
        "is_default": reg["default_profile"] == clean_name,
        "next_step": f"Run `brave_gemini.py login --profile {clean_name}` when ready to sign into Gemini Web manually.",
    }


def cmd_profile_set_default(profiles_root: Path, name: str) -> dict[str, Any]:
    clean_name = validate_profile_name(name)
    reg = load_registry(profiles_root)
    if clean_name not in reg["profiles"]:
        return {"ok": False, "error": f"Profile '{clean_name}' does not exist."}
    reg["default_profile"] = clean_name
    save_registry(profiles_root, reg)
    return {"ok": True, "default_profile": clean_name}


def cmd_profile_remove(profiles_root: Path, name: str, delete_data: bool = False) -> dict[str, Any]:
    clean_name = validate_profile_name(name)
    reg = load_registry(profiles_root)
    if clean_name not in reg["profiles"]:
        return {"ok": False, "error": f"Profile '{clean_name}' does not exist."}

    entry = reg["profiles"].pop(clean_name)
    if reg.get("default_profile") == clean_name:
        remaining = sorted(reg["profiles"].keys())
        reg["default_profile"] = remaining[0] if remaining else None
    save_registry(profiles_root, reg)

    deleted_dir = False
    pdir = Path(entry.get("dir") or profile_dir_for(profiles_root, clean_name))
    if delete_data and pdir.exists():
        if profiles_root.resolve() in pdir.resolve().parents:
            shutil.rmtree(pdir)
            deleted_dir = True

    return {
        "ok": True,
        "removed_profile": clean_name,
        "deleted_data": deleted_dir,
        "new_default_profile": reg.get("default_profile"),
    }


def find_free_localhost_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def wait_for_cdp(port: int, timeout_sec: float = 20.0) -> dict[str, Any] | None:
    deadline = time.time() + timeout_sec
    url = f"http://127.0.0.1:{port}/json/version"
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1.5) as resp:
                if resp.status == 200:
                    return json.loads(resp.read().decode("utf-8"))
        except Exception:
            time.sleep(0.35)
    return None


def build_login_command(brave_exe: Path, profile_dir: Path) -> list[str]:
    return [
        str(brave_exe),
        f"--user-data-dir={profile_dir}",
        "--no-first-run",
        "--no-default-browser-check",
        GEMINI_APP_URL,
    ]


def build_cdp_command(brave_exe: Path, profile_dir: Path, port: int, target_url: str = GEMINI_APP_URL) -> list[str]:
    return [
        str(brave_exe),
        f"--user-data-dir={profile_dir}",
        f"--remote-debugging-port={port}",
        "--remote-debugging-address=127.0.0.1",
        "--no-first-run",
        "--no-default-browser-check",
        target_url,
    ]


def cmd_login(
    profiles_root: Path,
    profile_name: str | None,
    brave_path: str | None,
    dry_run: bool = False,
    wait: bool = False,
) -> dict[str, Any]:
    brave_exe = find_brave_executable(brave_path)
    if not brave_exe:
        return {"ok": False, "error": "Brave Browser executable not found. Pass --brave-path or set BRAVE_EXECUTABLE."}

    try:
        name, entry = resolve_profile(profiles_root, profile_name)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}

    pdir = Path(entry["dir"]).resolve()
    cmd = build_login_command(brave_exe, pdir)

    if dry_run:
        return {
            "ok": True,
            "dry_run": True,
            "profile": name,
            "label": entry.get("label"),
            "profile_dir": str(pdir),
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
        "label": entry.get("label"),
        "profile_dir": str(pdir),
        "pid": proc.pid,
        "waiting": wait,
        "note": (
            "Brave opened with an isolated profile for this account. "
            "Sign into Gemini Web manually (including 2FA/CAPTCHA if shown), confirm Gemini loads, "
            "then close that Brave window so the saved profile is unlocked for agent runs."
        ),
    }
    if wait:
        print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
        proc.wait()
        result["closed"] = True
        result["brave_session_initialized"] = is_profile_initialized(pdir)
    return result


def detect_auth_or_captcha(url: str, body_text: str) -> str | None:
    lower_url = (url or "").lower()
    sample = (body_text or "")[:1200].lower()

    if any(
        token in lower_url
        for token in ("accounts.google.com", "servicelogin", "signin", "v3/signin", "challenge/")
    ):
        return "AUTH_REQUIRED"

    if any(
        token in sample
        for token in (
            "verify you are human",
            "unusual traffic",
            "i'm not a robot",
            "recaptcha",
            "xác minh bạn không phải là robot",
        )
    ):
        return "CAPTCHA_REQUIRED"

    if any(
        token in sample
        for token in (
            "sign in to gemini",
            "đăng nhập vào gemini",
            "choose an account",
            "chọn một tài khoản",
        )
    ):
        return "AUTH_REQUIRED"

    return None


def detect_quota_limit(body_text: str) -> bool:
    sample = (body_text or "")[-1500:].lower()
    markers = (
        "you've reached your limit",
        "reached the limit",
        "usage limit",
        "try again later",
        "bạn đã đạt đến giới hạn",
        "đạt giới hạn sử dụng",
    )
    return any(m in sample for m in markers)


def extract_latest_gemini_response(page: Any) -> str:
    """Extract the newest Gemini Web response preserving Markdown headings, tables, and code blocks."""
    selectors = [
        "model-response .markdown",
        "model-response message-content",
        "model-response",
        ".model-response-text",
        "[data-test-id='model-response']",
    ]
    for sel in selectors:
        loc = page.locator(sel)
        try:
            count = loc.count()
            if count > 0:
                target = loc.nth(count - 1)
                try:
                    md = target.evaluate(DOM_TO_MARKDOWN_JS)
                    if md and md.strip():
                        return md.strip()
                except Exception:
                    pass
                text = target.inner_text().strip()
                if text:
                    return text
        except Exception:
            continue
    return ""


def upload_media_files_on_gemini_web(page: Any, media_paths: list[Path]) -> None:
    """Attach one or multiple local media files via Gemini Web's file chooser or file input."""
    str_paths = [str(p) for p in media_paths]
    if not str_paths:
        return

    direct_input = page.locator("input[type='file']")
    if direct_input.count() > 0:
        direct_input.first.set_input_files(str_paths)
        return

    plus_selectors = [
        "button[aria-label*='Upload' i]",
        "button[aria-label*='Tải lên' i]",
        "button[aria-label*='Add files' i]",
        "button[aria-label*='Thêm tệp' i]",
        "button[aria-label*='Open upload file menu' i]",
        "uploader button",
    ]
    for sel in plus_selectors:
        btn = page.locator(sel)
        if btn.count() > 0:
            try:
                with page.expect_file_chooser(timeout=4000) as fc_info:
                    btn.first.click()
                fc_info.value.set_files(str_paths)
                return
            except Exception:
                menu_items = [
                    "button:has-text('Upload files')",
                    "button:has-text('Upload file')",
                    "button:has-text('Tải tệp lên')",
                    "[role='menuitem']:has-text('Upload')",
                    "[role='menuitem']:has-text('Tải tệp')",
                ]
                for msel in menu_items:
                    mbtn = page.locator(msel)
                    if mbtn.count() > 0:
                        with page.expect_file_chooser(timeout=6000) as fc_info:
                            mbtn.first.click()
                        fc_info.value.set_files(str_paths)
                        return

    raise RuntimeError(
        "Could not locate Gemini Web's file upload button. "
        "Gemini Web's UI may have changed or the session may not be ready."
    )


def submit_prompt_on_gemini_web(page: Any, prompt_text: str) -> None:
    editor_selectors = [
        "div.ql-editor[contenteditable='true']",
        "rich-textarea [contenteditable='true']",
        "[role='textbox'][contenteditable='true']",
        "textarea",
    ]
    editor = None
    for sel in editor_selectors:
        loc = page.locator(sel)
        if loc.count() > 0:
            editor = loc.first
            break
    if editor is None:
        raise RuntimeError("Could not locate Gemini Web's prompt input box.")

    editor.click()
    try:
        editor.fill(prompt_text)
    except Exception:
        page.evaluate(
            """([el, text]) => {
                el.focus();
                document.execCommand('insertText', false, text);
            }""",
            [editor.element_handle(), prompt_text],
        )

    time.sleep(0.8)
    send_selectors = [
        "button[aria-label*='Send' i]",
        "button[aria-label*='Gửi' i]",
        "button.send-button",
    ]
    for sel in send_selectors:
        btn = page.locator(sel)
        if btn.count() > 0 and btn.first.is_enabled():
            btn.first.click()
            return

    editor.press("Enter")


def wait_for_gemini_completion(page: Any, initial_text: str, timeout_sec: int = 180) -> str:
    deadline = time.time() + timeout_sec
    last_text = ""
    stable_ticks = 0

    stop_selectors = [
        "button[aria-label*='Stop' i]",
        "button[aria-label*='Dừng' i]",
    ]

    while time.time() < deadline:
        time.sleep(1.5)
        is_generating = False
        for sel in stop_selectors:
            loc = page.locator(sel)
            try:
                if loc.count() > 0 and loc.first.is_visible():
                    is_generating = True
                    break
            except Exception:
                pass

        current = extract_latest_gemini_response(page)
        if current and current != initial_text:
            if current == last_text and not is_generating:
                stable_ticks += 1
                if stable_ticks >= 2:
                    return current
            else:
                last_text = current
                stable_ticks = 0

    return last_text


def cmd_ask(
    profiles_root: Path,
    profile_name: str | None,
    brave_path: str | None,
    media_files: list[Path],
    prompt_text: str,
    save_response: Path | None,
    timeout_sec: int,
    keep_open: bool,
    dry_run: bool,
    chat_url: str | None = None,
    cooldown_minutes: int = DEFAULT_COOLDOWN_MINUTES,
) -> dict[str, Any]:
    brave_exe = find_brave_executable(brave_path)
    if not brave_exe:
        return {"ok": False, "error": "Brave Browser executable not found. Pass --brave-path or set BRAVE_EXECUTABLE."}

    try:
        name, entry = resolve_profile(profiles_root, profile_name)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}

    resolved_media: list[Path] = []
    for mf in media_files:
        p = mf.expanduser().resolve()
        if not p.exists() or not p.is_file():
            return {"ok": False, "error": f"Media file not found: {p}"}
        resolved_media.append(p)

    if not prompt_text.strip():
        return {"ok": False, "error": "Prompt text is empty."}

    target_url = GEMINI_APP_URL
    if chat_url:
        if not chat_url.lower().startswith("https://gemini.google.com/"):
            return {"ok": False, "error": f"Invalid --chat-url (must start with https://gemini.google.com/): {chat_url}"}
        target_url = chat_url

    pdir = Path(entry["dir"]).resolve()
    port = find_free_localhost_port()
    cmd = build_cdp_command(brave_exe, pdir, port, target_url=target_url)

    if dry_run:
        return {
            "ok": True,
            "dry_run": True,
            "profile": name,
            "label": entry.get("label"),
            "profile_dir": str(pdir),
            "brave_session_initialized": is_profile_initialized(pdir),
            "in_cooldown": is_in_cooldown(entry),
            "target_url": target_url,
            "media_files": [str(p) for p in resolved_media],
            "prompt_chars": len(prompt_text),
            "save_response": str(save_response) if save_response else None,
            "planned_command": cmd,
            "note": "Dry-run only: Brave was NOT launched and no media was uploaded.",
        }

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return {
            "ok": False,
            "error": "Python `playwright` package is required for automated Brave control.",
        }

    pdir.mkdir(parents=True, exist_ok=True)
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        cdp_info = wait_for_cdp(port, timeout_sec=20.0)
        if not cdp_info:
            return {
                "ok": False,
                "status": "CDP_UNAVAILABLE",
                "profile": name,
                "error": (
                    f"Brave did not expose CDP on 127.0.0.1:{port}. "
                    f"Check if another Brave window is already open with profile '{name}' ({pdir}) and close it first."
                ),
            }

        with sync_playwright() as pw:
            browser = pw.chromium.connect_over_cdp(f"http://127.0.0.1:{port}")
            context = browser.contexts[0] if browser.contexts else browser.new_context()
            page = context.pages[0] if context.pages else context.new_page()
            if "gemini.google.com" not in (page.url or "").lower():
                page.goto(target_url, wait_until="domcontentloaded", timeout=30000)

            time.sleep(3.0)
            body_text = ""
            try:
                body_text = page.inner_text("body")
            except Exception:
                pass

            gate = detect_auth_or_captcha(page.url, body_text)
            if gate:
                return {
                    "ok": False,
                    "status": gate,
                    "profile": name,
                    "url": page.url,
                    "error": (
                        f"Profile '{name}' requires manual user action ({gate}). "
                        f"Run `brave_gemini.py login --profile {name}` and complete sign-in/verification yourself."
                    ),
                }

            initial_text = extract_latest_gemini_response(page)

            if resolved_media:
                upload_media_files_on_gemini_web(page, resolved_media)
                # Scale settle delay slightly for multi-file or video uploads
                time.sleep(4.0 + min(4.0, len(resolved_media) * 1.0))

            submit_prompt_on_gemini_web(page, prompt_text)
            response_text = wait_for_gemini_completion(page, initial_text, timeout_sec=timeout_sec)

            final_body = ""
            try:
                final_body = page.inner_text("body")
            except Exception:
                pass

            if not response_text and detect_quota_limit(final_body):
                until = set_profile_cooldown(profiles_root, name, minutes=cooldown_minutes, reason="QUOTA_EXCEEDED")
                return {
                    "ok": False,
                    "status": "QUOTA_EXCEEDED",
                    "profile": name,
                    "cooldown_until": until,
                    "error": (
                        f"Account profile '{name}' appears to have hit a Gemini Web usage limit "
                        f"(marked cooldown until {until}). Switch to another profile with `--profile <other_name>`."
                    ),
                }

            if save_response and response_text:
                out_path = save_response.expanduser().resolve()
                out_path.parent.mkdir(parents=True, exist_ok=True)
                out_path.write_text(response_text, encoding="utf-8")

            reg = load_registry(profiles_root)
            if name in reg["profiles"]:
                reg["profiles"][name]["last_used_at"] = now_iso()
                reg["profiles"][name].pop("cooldown_until", None)
                reg["profiles"][name].pop("cooldown_reason", None)
                save_registry(profiles_root, reg)

            return {
                "ok": bool(response_text),
                "status": "OK" if response_text else "EMPTY_RESPONSE",
                "profile": name,
                "chat_url": page.url,
                "media_files": [str(p) for p in resolved_media],
                "saved_response": str(save_response.expanduser().resolve()) if (save_response and response_text) else None,
                "response_chars": len(response_text),
                "approx_tokens": max(1, len(response_text) // 4) if response_text else 0,
                "response_text": response_text,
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

    brave = find_brave_executable()
    record("brave_executable_found", brave is not None, str(brave) if brave else "not found")
    record("dom_to_markdown_script_defined", "renderTable" in DOM_TO_MARKDOWN_JS and "PRE" in DOM_TO_MARKDOWN_JS, "ok")

    with tempfile.TemporaryDirectory(prefix="gwv_brave_test_") as tmp:
        root = Path(tmp) / "brave-profiles"

        c1 = cmd_profile_create(root, "acc1", label="Tài khoản 1", make_default=True)
        c2 = cmd_profile_create(root, "acc2", label="Tài khoản 2", make_default=False)
        record(
            "create_two_isolated_profiles",
            bool(c1.get("ok") and c2.get("ok") and c1["profile"]["dir"] != c2["profile"]["dir"]),
            f"acc1={c1.get('profile', {}).get('dir')}, acc2={c2.get('profile', {}).get('dir')}",
        )

        # Cooldown + auto-rotate candidate ordering (must skip social-* profiles)
        cmd_profile_create(root, "social-global", label="Social Global", make_default=False)
        cmd_profile_create(root, "social-cn", label="Social CN", make_default=False)
        set_profile_cooldown(root, "acc1", minutes=30)
        candidates = select_candidate_profiles(root, requested_name=None, auto_rotate=True)
        record("cooldown_skips_to_next_profile", candidates == ["acc2"], f"candidates={candidates}")
        clear_profile_cooldown(root, "acc1")
        candidates_after = select_candidate_profiles(root, requested_name=None, auto_rotate=True)
        record("clear_cooldown_restores_default", candidates_after == ["acc1", "acc2"], f"candidates={candidates_after}")

        bad_rejected = False
        try:
            validate_profile_name("../evil")
        except ValueError:
            bad_rejected = True
        record("reject_invalid_profile_name", bad_rejected, "path traversal blocked")

        reg_text = registry_path(root).read_text(encoding="utf-8").lower()
        no_secrets = all(k not in reg_text for k in ("password", "cookie", "token", "secret"))
        record("registry_stores_no_credentials", no_secrets, "profiles.json metadata-only")

        l1 = cmd_login(root, "acc1", None, dry_run=True)
        l2 = cmd_login(root, "acc2", None, dry_run=True)
        distinct_udd = (
            bool(l1.get("ok") and l2.get("ok"))
            and l1["profile_dir"] != l2["profile_dir"]
            and any(f"--user-data-dir={l1['profile_dir']}" == a for a in l1["command"])
            and any(f"--user-data-dir={l2['profile_dir']}" == a for a in l2["command"])
        )
        record("login_dry_run_distinct_user_data_dir", distinct_udd, f"acc1!=acc2: {distinct_udd}")

        # Multi-file + chat-url dry-run test
        img1 = Path(tmp) / "before.png"
        img2 = Path(tmp) / "after.png"
        img1.write_bytes(b"img1")
        img2.write_bytes(b"img2")
        ask_dry = cmd_ask(
            profiles_root=root,
            profile_name="acc1",
            brave_path=None,
            media_files=[img1, img2],
            prompt_text="So sánh 2 ảnh giao diện",
            save_response=Path(tmp) / "out.md",
            timeout_sec=120,
            keep_open=False,
            dry_run=True,
            chat_url="https://gemini.google.com/app/example123",
        )
        ask_ok = (
            bool(ask_dry.get("ok") and ask_dry.get("dry_run"))
            and len(ask_dry.get("media_files", [])) == 2
            and ask_dry.get("target_url") == "https://gemini.google.com/app/example123"
            and "--remote-debugging-address=127.0.0.1" in ask_dry.get("planned_command", [])
        )
        record("ask_dry_run_multifile_and_chat_url", ask_ok, f"files={len(ask_dry.get('media_files', []))}")

        bad_url = cmd_ask(
            profiles_root=root,
            profile_name="acc1",
            brave_path=None,
            media_files=[],
            prompt_text="Follow up",
            save_response=None,
            timeout_sec=60,
            keep_open=False,
            dry_run=True,
            chat_url="https://example.com/phish",
        )
        record("reject_non_gemini_chat_url", not bad_url.get("ok"), str(bad_url.get("error")))

        auth_hit = detect_auth_or_captcha("https://accounts.google.com/v3/signin", "") == "AUTH_REQUIRED"
        cap_hit = detect_auth_or_captcha("https://gemini.google.com/app", "Please verify you are human") == "CAPTCHA_REQUIRED"
        record("auth_and_captcha_detectors", auth_hit and cap_hit, f"auth={auth_hit}, captcha={cap_hit}")

        rm = cmd_profile_remove(root, "acc2", delete_data=True)
        record(
            "remove_profile_cleanup",
            bool(rm.get("ok") and rm.get("deleted_data") and rm.get("new_default_profile") == "acc1"),
            f"new_default={rm.get('new_default_profile')}",
        )

    return {
        "ok": all(c["passed"] for c in checks),
        "total": len(checks),
        "passed": sum(1 for c in checks if c["passed"]),
        "failed": sum(1 for c in checks if not c["passed"]),
        "checks": checks,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Brave per-account profile manager & Gemini Web runner.")
    parser.add_argument("--profiles-dir", help="Override root directory for isolated Brave profiles.")
    parser.add_argument("--brave-path", help="Explicit path to brave.exe.")

    sub = parser.add_subparsers(dest="command", required=True)

    p_prof = sub.add_parser("profile", help="Manage per-account Brave profiles.")
    p_prof_sub = p_prof.add_subparsers(dest="profile_action", required=True)

    p_prof_sub.add_parser("list", help="List registered account profiles.")

    p_create = p_prof_sub.add_parser("create", help="Create a new isolated Brave profile for an account.")
    p_create.add_argument("name", help="Profile slug (e.g., personal, work, acc1).")
    p_create.add_argument("--label", help="Human-friendly label (e.g., 'Tài khoản công việc').")
    p_create.add_argument("--default", action="store_true", help="Set as default profile.")

    p_def = p_prof_sub.add_parser("set-default", help="Set the default account profile.")
    p_def.add_argument("name", help="Existing profile slug.")

    p_cool = p_prof_sub.add_parser("clear-cooldown", help="Clear temporary quota cooldown on a profile.")
    p_cool.add_argument("name", help="Existing profile slug.")

    p_rm = p_prof_sub.add_parser("remove", help="Remove a profile from registry.")
    p_rm.add_argument("name", help="Existing profile slug.")
    p_rm.add_argument("--delete-data", action="store_true", help="Also delete the Brave profile directory on disk.")

    p_login = sub.add_parser("login", help="Open Brave with an account's isolated profile for manual sign-in.")
    p_login.add_argument("--profile", help="Profile slug (defaults to default profile).")
    p_login.add_argument("--wait", action="store_true", help="Keep process alive until the user closes Brave.")
    p_login.add_argument("--dry-run", action="store_true", help="Print command without launching Brave.")

    p_ask = sub.add_parser("ask", help="Open Gemini Web in Brave with a specific profile, upload media, and get analysis.")
    p_ask.add_argument("--profile", help="Profile slug (defaults to default profile).")
    p_ask.add_argument("--file", action="append", default=[], help="Local video or image path (repeatable for multi-file).")
    p_ask.add_argument("--chat-url", help="Existing https://gemini.google.com/app/... thread URL for follow-ups without re-uploading.")
    p_ask.add_argument("--prompt", help="Prompt text to submit.")
    p_ask.add_argument("--prompt-file", help="Path to UTF-8 text file containing the prompt.")
    p_ask.add_argument("--save-response", help="Optional path to save Gemini Web's extracted response.")
    p_ask.add_argument("--timeout", type=int, default=180, help="Max seconds to wait for Gemini Web response.")
    p_ask.add_argument("--cooldown-minutes", type=int, default=DEFAULT_COOLDOWN_MINUTES)
    p_ask.add_argument("--keep-open", action="store_true", help="Keep Brave open after extraction.")
    p_ask.add_argument("--dry-run", action="store_true", help="Validate and show launch plan without opening Brave.")

    sub.add_parser("self-test", help="Run safe offline self-tests without launching Brave.")

    args = parser.parse_args(argv)
    profiles_root = Path(args.profiles_dir).expanduser().resolve() if args.profiles_dir else get_default_profiles_root()

    if args.command == "profile":
        if args.profile_action == "list":
            res = cmd_profile_list(profiles_root, args.brave_path)
        elif args.profile_action == "create":
            res = cmd_profile_create(profiles_root, args.name, label=args.label, make_default=args.default)
        elif args.profile_action == "set-default":
            res = cmd_profile_set_default(profiles_root, args.name)
        elif args.profile_action == "clear-cooldown":
            res = clear_profile_cooldown(profiles_root, args.name)
        elif args.profile_action == "remove":
            res = cmd_profile_remove(profiles_root, args.name, delete_data=args.delete_data)
        else:
            return 1
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res.get("ok") else 1

    if args.command == "login":
        res = cmd_login(profiles_root, args.profile, args.brave_path, dry_run=args.dry_run, wait=args.wait)
        if not args.wait or args.dry_run or not res.get("ok"):
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            print(json.dumps({"ok": True, "profile": res["profile"], "closed": True, "brave_session_initialized": res.get("brave_session_initialized")}, ensure_ascii=False, indent=2))
        return 0 if res.get("ok") else 1

    if args.command == "ask":
        prompt_text = args.prompt or ""
        if args.prompt_file:
            pfile = Path(args.prompt_file).expanduser().resolve()
            if not pfile.exists():
                print(json.dumps({"ok": False, "error": f"Prompt file not found: {pfile}"}, ensure_ascii=False, indent=2))
                return 1
            prompt_text = pfile.read_text(encoding="utf-8")
        res = cmd_ask(
            profiles_root=profiles_root,
            profile_name=args.profile,
            brave_path=args.brave_path,
            media_files=[Path(f) for f in args.file],
            prompt_text=prompt_text,
            save_response=Path(args.save_response) if args.save_response else None,
            timeout_sec=args.timeout,
            keep_open=args.keep_open,
            dry_run=args.dry_run,
            chat_url=args.chat_url,
            cooldown_minutes=args.cooldown_minutes,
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
