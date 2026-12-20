---
name: gemini-web-vision
description: >-
  Delegate image and video understanding to Gemini Web (gemini.google.com) by
  opening Brave Browser with isolated per-account profiles (one separate Brave
  profile directory per Google/Gemini account), local fingerprint caching,
  DOM-to-Markdown extraction, multi-file compare, and optional account rotation.
  Use this skill whenever the user provides a video, image, screenshot, screen
  recording, or asks any task that requires viewing or analyzing visual media
  ("xem video", "phân tích video", "xem ảnh", "đọc ảnh", "review clip",
  "analyze video/image") to save main-agent multimodal quota and leverage
  Gemini Web's native video comprehension.
---

# Gemini Web Vision Skill (Brave Multi-Profile + Smart Cache)

Offload video and image inspection to **Gemini Web** (`https://gemini.google.com/app`) using **Brave Browser**, where **each Google/Gemini account has its own isolated Brave profile directory** (`--user-data-dir`). The main agent receives only compact, validated Markdown (or JSON on demand) instead of spending multimodal quota.

## Core Principles & Guardrails

1. **Save Main-Agent & Gemini Quota**:
   - **Do NOT** call `read_file` on raw video or image files when this skill applies (only fall back to `read_file` on an image if Gemini Web is unavailable AND the user approves).
   - Always leverage the **local fingerprint cache** (`run_vision.py` checks cache automatically so repeat queries cost **0 Brave launches** and **0 quota**).
   - For follow-up questions on an already-uploaded video/image, pass `--chat-url <returned_chat_url>` so Gemini Web answers inside the same thread without re-uploading the media.
2. **One Separate Brave Profile per Account (No Stored Credentials)**:
   - Each account gets its own isolated directory under `%LOCALAPPDATA%\AI-Vision\brave-profiles\<profile_name>` (outside the workspace).
   - **NEVER** store passwords, cookies, session tokens, or create credentials. Brave natively saves each account's manual sign-in inside its own `--user-data-dir`.
   - On `AUTH_REQUIRED` or `CAPTCHA_REQUIRED`, execution stops immediately. Ask the user to sign in manually via `brave_gemini.py login --profile <name>`.
3. **Consent Before Upload / Launch**:
   - Confirm intent before launching Brave for login or uploading real user media to Gemini Web.
4. **Output Format Policy**:
   - **Default**: **Structured Markdown** (5 fixed H2 sections; extracted directly from Gemini Web's DOM into clean GitHub-Flavored Markdown tables, headings, and code blocks).
   - **On-Demand JSON / Hybrid**: Pass `--format json` or `--format hybrid` only when downstream scripts need strict machine parsing. See [references/output-format.md](./references/output-format.md).

---

## Fast-Path Workflow (Recommended: 1 Command)

### Step 1: Verify Ready Brave Profiles (Read-Only)

```powershell
python ".agents/skills/gemini-web-vision/scripts/brave_gemini.py" profile list
```

- If no profile exists yet, create one per account (e.g., `acc1`, `acc2`):
  ```powershell
  python ".agents/skills/gemini-web-vision/scripts/brave_gemini.py" profile create acc1 --label "Tài khoản chính" --default
  ```
- If `brave_session_initialized` is `false`, ask the user before opening Brave for manual sign-in:
  ```powershell
  python ".agents/skills/gemini-web-vision/scripts/brave_gemini.py" login --profile acc1
  ```
  Wait for the user to sign into Gemini Web and close that Brave window.

### Step 2: Run Unified Analysis (`run_vision.py`)

`run_vision.py` executes `inspect -> cache lookup -> prompt generation -> Brave Gemini Web (with DOM-to-Markdown extraction) -> validation -> cache save` in a single call:

```powershell
python ".agents/skills/gemini-web-vision/scripts/run_vision.py" --file "<path-to-media>" --task auto --goal "<exact user goal>" --format markdown --auto-rotate --out "<Artifact Directory Path>/scratch/vision_result.md"
```

Useful options:
- **Multi-file comparison** (2+ images/screenshots in 1 Gemini turn): repeat `--file` and set `--task compare`:
  ```powershell
  python ".agents/skills/gemini-web-vision/scripts/run_vision.py" --file "before.png" --file "after.png" --task compare --goal "So sánh khác biệt UI"
  ```
- **Follow-up without re-uploading**: reuse the `chat_url` returned by the previous run:
  ```powershell
  python ".agents/skills/gemini-web-vision/scripts/run_vision.py" --profile acc1 --chat-url "<chat_url>" --goal "Soi kỹ thông báo lỗi ở mốc 00:18"
  ```
- **Task profiles**: `auto`, `video-summary`, `video-edit-qa`, `ui-bug`, `image-analysis`, `ocr-extract`, `compare`, `custom`.
- **Oversized video (> 250 MB or non-MP4)**: inspect first and optionally create a fast-uploading 720p copy in scratch (never modifying the original):
  ```powershell
  python ".agents/skills/gemini-web-vision/scripts/vision_helper.py" prepare-video "<big_video.mkv>" --out "<Artifact Directory Path>/scratch/light_720p.mp4"
  ```
- **Ultra-low context mode**: pass `--summary-only` with `--out` so only metadata + file path print to stdout.

### Step 3: Handle Statuses & Deliver

- `OK` / `CACHE_HIT`: Present the verified findings to the user and reuse the text for downstream coding/editing tasks.
- `AUTH_REQUIRED` / `CAPTCHA_REQUIRED`: Stop immediately; instruct the user to run `brave_gemini.py login --profile <name>` and sign in manually.
- `QUOTA_EXCEEDED`: Profile is automatically placed in temporary cooldown (`profiles.json` metadata only). With `--auto-rotate`, `run_vision.py` rotates to the next ready account profile automatically; without it, suggest switching `--profile`.
- `CDP_UNAVAILABLE`: Ask the user to close any open Brave window currently using that same profile and retry.

> **Optional Fallback**: If Brave Browser is unavailable on another machine, fall back to Antigravity's built-in `browser` subagent (`Model: "flash"`) after staging the file via `vision_helper.py stage "<path-to-media>" --artifact-dir "<Artifact Directory Path>"`.

---

## References, Examples & Scripts

- Brave multi-profile architecture & commands: [references/brave-profiles.md](./references/brave-profiles.md)
- Output format comparison & schemas: [references/output-format.md](./references/output-format.md)
- Task-specific prompt blueprints: [references/prompt-templates.md](./references/prompt-templates.md)
- Example completed analysis: [examples/sample-analysis.md](./examples/sample-analysis.md)
- Unified one-command runner (recommended): [scripts/run_vision.py](./scripts/run_vision.py)
- Brave profile manager & Gemini runner: [scripts/brave_gemini.py](./scripts/brave_gemini.py)
- Local media inspect, cache, video prep & validation: [scripts/vision_helper.py](./scripts/vision_helper.py)
