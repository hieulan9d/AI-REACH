---
name: social-research-vault
description: >-
  Read, analyze, and archive posts/videos from 9 social platforms (TikTok,
  Facebook, YouTube, X, Threads, Instagram, Douyin, Xiaohongshu, Bilibili)
  using 2 isolated Brave profiles (`social-global` and `social-cn`) plus
  `yt-dlp`, then save structured Markdown + JSONL notes into a Git-portable
  local vault with auto-rebuilt SQLite FTS5 search and Excel export. Use this
  skill whenever the user shares a social media link, asks to research/save
  social content ("đọc link tiktok/fb/youtube/x/threads/ig/douyin/xiaohongshu/bilibili",
  "lưu bài viết/video", "tìm trong kho đã lưu", "xuất excel", "đồng bộ git").
---

# Social Research Vault Skill (9 Platforms + 2 Brave Profiles + Git Sync)

Read social media links safely without wasting quota, chain video/image analysis through **`gemini-web-vision`**, and store all extracted knowledge in a **Git-portable local vault** (`vault/items/` + `vault/index.jsonl`) backed by a rebuildable local SQLite FTS5 search index (`.local/social_vault.db`).

## Core Rules & Safety Guardrails

1. **2 Isolated Brave Profiles (Outside Git, Zero Stored Credentials)**:
   - **`social-global`**: YouTube, TikTok, Facebook, Instagram, Threads, X (Twitter).
   - **`social-cn`**: Douyin (抖音), Xiaohongshu (小红书), Bilibili (哔哩哔哩).
   - Stored in `%LOCALAPPDATA%\AI-Vision\brave-profiles\` — **NEVER** committed to Git, **NEVER** storing passwords/cookies/tokens.
   - If `AUTH_REQUIRED` or `CAPTCHA_REQUIRED` occurs (English, Vietnamese, or Chinese login/QR/slider gates), **stop immediately** and ask the user to complete manual sign-in via `social_reader.py login`.
2. **Quota-First Retrieval Order**:
   - Check the local vault first (`vault_manager.py find --url "<url>"`) to avoid re-fetching saved links.
   - For public `youtube`, `tiktok`, and `bilibili` links, run `yt-dlp` metadata/subtitles first (0 browser launch).
   - For visual/video comprehension (e.g., Douyin/TikTok/Reels clips or Xiaohongshu image sets), delegate media analysis to the sibling skill **`gemini-web-vision`** (`run_vision.py`) instead of calling `read_file` on raw media.
3. **Git Portability Guarantee**:
   - Only UTF-8 text files (`vault/index.jsonl` and `vault/items/<platform>/<YYYY-MM>/<id>_<slug>.md`) are tracked by Git.
   - `.local/social_vault.db`, downloaded videos (`temp/`), `exports/`, and Brave profiles are gitignored to prevent binary merge conflicts and credential leaks.

---

## Step-by-Step Workflow

### Step 1: Check Duplicate & Detect Platform / Profile

```powershell
python ".agents/skills/social-research-vault/scripts/vault_manager.py" find --url "<social-url>"
python ".agents/skills/social-research-vault/scripts/social_reader.py" detect "<social-url>"
```

- If already in the vault (`found: true`), read the existing Markdown note directly unless the user asks to refresh it.

### Step 2: Ensure the 2 Social Profiles Exist (First-Time Setup)

Create `social-global` and `social-cn` once per machine (never commits to Git):

```powershell
python ".agents/skills/social-research-vault/scripts/social_reader.py" init-profiles
```

When a profile needs manual login (only with user confirmation):

```powershell
python ".agents/skills/social-research-vault/scripts/social_reader.py" login --profile social-global
python ".agents/skills/social-research-vault/scripts/social_reader.py" login --profile social-cn
```

Ask the user to sign in manually (including QR/SMS/2FA/CAPTCHA) and close that Brave window when done.

### Step 3: Fetch Content (Metadata / Page Text / Media)

- **Strategy A (`ytdlp-first` for public YouTube, TikTok, Bilibili)**:
  ```powershell
  python ".agents/skills/social-research-vault/scripts/social_reader.py" fetch-ytdlp "<social-url>"
  ```
  If visual video analysis is also needed, add `--download-video --out-dir temp` (gitignored!) and pass the downloaded `<=720p` MP4 to `.agents/skills/gemini-web-vision/scripts/run_vision.py`.
- **Strategy B (`brave-profile` for FB, IG, Threads, X, Douyin, Xiaohongshu, or logged-in Bilibili/TikTok)**:
  ```powershell
  python ".agents/skills/social-research-vault/scripts/social_reader.py" fetch-page "<social-url>" --save-text "temp/post_text.txt" --screenshot "temp/post_view.png"
  ```
  - If `AUTH_REQUIRED` or `CAPTCHA_REQUIRED`: stop immediately and tell the user to run `login` for that profile.
  - If the post is visual-heavy (e.g. Xiaohongshu carousel, IG post, Douyin frame), pass `temp/post_view.png` (or downloaded clip) to `gemini-web-vision` (`run_vision.py`) to translate/analyze visual details into `temp/vision.md`.

### Step 4: Save to the Git-Portable Vault

```powershell
python ".agents/skills/social-research-vault/scripts/vault_manager.py" save --url "<social-url>" --title "<title>" --author "<author>" --publish-date "YYYY-MM-DD" --tags "tag1,tag2" --status reference --summary "<concise Vietnamese summary>" --body-file "temp/post_text.txt" --vision-file "temp/vision.md" --chat-url "<optional-gemini-chat-url>"
```

This writes `vault/items/<platform>/<YYYY-MM>/<id>_<slug>.md`, updates `vault/index.jsonl`, and syncs `.local/social_vault.db`.

### Step 5: Search, Reuse, Export & Sync Across Machines

- **Search saved knowledge (0 quota, instant SQLite FTS5)**:
  ```powershell
  python ".agents/skills/social-research-vault/scripts/vault_manager.py" search "<keywords>" --platform xiaohongshu --tag hook
  ```
- **Export Excel overview**:
  ```powershell
  python ".agents/skills/social-research-vault/scripts/vault_manager.py" export-excel --out "exports/social_vault.xlsx"
  ```
- **After `git clone` or `git pull` on another machine**:
  ```powershell
  python ".agents/skills/social-research-vault/scripts/vault_manager.py" rebuild-index
  ```

---

## References & Scripts

- 9-platform routing, CN/Global tips & Git multi-machine sync: [references/platforms-guide.md](./references/platforms-guide.md)
- Social reader (9 platforms, 2 Brave profiles, `yt-dlp`): [scripts/social_reader.py](./scripts/social_reader.py)
- Git-portable vault + SQLite FTS5 + Excel export: [scripts/vault_manager.py](./scripts/vault_manager.py)
