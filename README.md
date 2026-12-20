# AI Reach — Workspace Đa AI (Antigravity ↔ GPT ↔ Claude)

Workspace này quản lý dự án **[Agent Reach](agent-reach/README.md)** (`Panniantong/agent-reach`, v1.5.0) kèm hệ thống **bàn giao ngữ cảnh dùng chung trên ổ đĩa**, cho phép bạn làm việc xoay vòng liền mạch:

```text
Antigravity (hết quota) ──► GPT / Codex (hết quota) ──► Claude (hết quota) ──► Antigravity ...
```

Mọi trạng thái, đầu việc và quyết định kỹ thuật đều được lưu bằng Markdown ngắn gọn trong thư mục `handoff/`, nên AI mới nhận việc gần như ngay lập tức mà không cần giải thích lại từ đầu và không làm bẩn repo git gốc `agent-reach/`.

---

## 1. Cấu trúc thư mục

```text
d:\dự án antigravity\AI reach\
├── README.md                    # File này — tổng quan & hướng dẫn luân chuyển AI
├── AGENTS.md                    # Quy tắc chuẩn (Antigravity & GPT/Codex tự động đọc)
├── CLAUDE.md                    # File định tuyến (Claude Code tự động đọc)
├── GEMINI.md                    # Ghi chú riêng cho Antigravity (Antigravity tự động đọc)
├── handoff/
│   ├── HANDOFF.md               # ⭐ Trạng thái bàn giao sống (luôn cập nhật mới nhất)
│   ├── TASKS.md                 # Bảng đầu việc (Đang làm / Sắp làm / Hoàn thành)
│   ├── PROJECT_INFO.md          # Hồ sơ kỹ thuật tĩnh (môi trường, lệnh, trạng thái kênh)
│   ├── DECISIONS.md             # Nhật ký các quyết định kỹ thuật đã chốt
│   ├── SESSION_LOG.md           # Lịch sử ngắn từng phiên làm việc
│   └── PROMPTS.md               # Bộ câu lệnh copy-paste để chốt & nhận bàn giao
├── scripts/
│   └── handoff-status.ps1       # Script PowerShell xem trạng thái & copy prompt bàn giao
└── agent-reach/                 # Repo git gốc Panniantong/agent-reach (giữ sạch để dễ git pull)
```

---

## 2. Cách mỗi AI tự động đọc ngữ cảnh

Luôn mở workspace ở thư mục gốc **`d:\dự án antigravity\AI reach`**:

| Công cụ AI | File tự động đọc | Bộ nhớ cần đọc tiếp |
|---|---|---|
| **Antigravity (Gemini)** | `AGENTS.md`, `GEMINI.md` | `handoff/HANDOFF.md`, `handoff/TASKS.md` |
| **GPT (Codex CLI / IDE)** | `AGENTS.md` | `handoff/HANDOFF.md`, `handoff/TASKS.md` |
| **Claude (Claude Code)** | `CLAUDE.md` → trỏ sang `AGENTS.md` | `handoff/HANDOFF.md`, `handoff/TASKS.md` |
| **ChatGPT Web / Claude Web** | Chạy `.\scripts\handoff-status.ps1 -WebPrompt -Copy` rồi dán | Đã gộp sẵn vào clipboard |

---

## 3. Quy trình chuyển AI khi hết quota

### Cách A — Chủ động chốt trước khi hết quota (Khuyên dùng)

1. **Ở AI sắp hết quota**, dán câu lệnh chốt phiên (xem bản đầy đủ trong `handoff/PROMPTS.md`):
   ```text
   Tôi sắp hết quota và sẽ chuyển sang AI khác làm tiếp. Hãy cập nhật ngay handoff/HANDOFF.md, handoff/TASKS.md, handoff/SESSION_LOG.md (và handoff/DECISIONS.md nếu có quyết định mới).
   ```
2. **Mở AI kế tiếp** (GPT hoặc Claude hoặc Antigravity) tại thư mục `d:\dự án antigravity\AI reach`, rồi dán:
   ```text
   Tiếp tục dự án AI Reach từ phiên trước. Hãy đọc AGENTS.md, handoff/HANDOFF.md và handoff/TASKS.md, tóm tắt ngắn trạng thái hiện tại trong 3-5 dòng rồi thực hiện ngay bước tiếp theo.
   ```

### Cách B — Bị hết quota đột ngột (AI trước chưa kịp ghi bàn giao)

Mở AI mới và dán:
```text
AI trước bị hết quota đột ngột nên chưa kịp cập nhật handoff. Hãy đọc AGENTS.md, handoff/HANDOFF.md, handoff/TASKS.md và kiểm tra git status / git diff trong agent-reach/ để đối chiếu thực tế trên ổ đĩa. Sau đó cập nhật lại handoff/HANDOFF.md rồi làm tiếp phần đang dở.
```

Hoặc chạy nhanh script PowerShell để xem trạng thái và copy sẵn prompt:
```powershell
# Xem tổng quan trạng thái bàn giao + git
.\scripts\handoff-status.ps1

# Tạo prompt nhận việc cho CLI/IDE và copy vào clipboard
.\scripts\handoff-status.ps1 -Copy

# Tạo prompt đầy đủ ngữ cảnh cho ChatGPT Web / Claude Web và copy vào clipboard
.\scripts\handoff-status.ps1 -WebPrompt -Copy
```

---

## 4. Thông tin môi trường & lệnh Agent Reach nhanh

- **Python:** `3.13.15` (Windows PowerShell 5.1)
- **Gói `agent-reach`:** `1.5.0` — cài dạng **editable** trỏ thẳng tới `agent-reach/`
- **Trạng thái gần nhất:** xem chi tiết tại `handoff/PROJECT_INFO.md` và `handoff/HANDOFF.md`

```powershell
# Kiểm tra tình trạng các kênh Agent Reach
agent-reach doctor

# Cập nhật mã nguồn gốc từ GitHub (khi agent-reach/ sạch)
git -C "d:\dự án antigravity\AI reach\agent-reach" pull

# Kiểm tra thay đổi git trong agent-reach/
git -C "d:\dự án antigravity\AI reach\agent-reach" status -sb
```

---

## 5. Lưu ý an toàn & bảo trì

- **Không lưu bí mật:** Cookie, token, API key chỉ nằm trong `%USERPROFILE%\.agent-reach\` — tuyệt đối không dán vào `handoff/*.md` hay `README.md`.
- **Giữ `HANDOFF.md` ngắn gọn:** Chỉ giữ trạng thái hiện tại và bước tiếp theo; lịch sử cũ chuyển sang `SESSION_LOG.md` để AI mới không bị tốn quota đọc rác.
- **Giữ `agent-reach/` sạch:** Trừ khi có chủ đích sửa mã nguồn `agent-reach`, không đặt file ghi chú bàn giao vào bên trong thư mục git `agent-reach/`.

---

## 6. Bộ Skill Vision & Kho Tri Thức Mạng Xã Hội (Git-Portable)

Workspace tích hợp thêm 2 skill nằm tại `.agents/skills/` (Antigravity tự động phát hiện):

1. **`gemini-web-vision`** (`.agents/skills/gemini-web-vision/`): Đẩy phân tích video/ảnh sang **Gemini Web** qua **Brave** (mỗi tài khoản Gemini 1 profile riêng, cache dấu vân tay tệp, DOM -> Markdown chuẩn, so sánh đa tệp, hỏi tiếp qua `--chat-url`, tự xoay tài khoản `--auto-rotate`) để tiết kiệm tối đa quota cho AI.
2. **`social-research-vault`** (`.agents/skills/social-research-vault/`): Đọc 9 nền tảng mạng xã hội qua **2 profile Brave riêng** (`social-global` cho YT/TikTok/FB/IG/Threads/X và `social-cn` cho Douyin/Xiaohongshu/Bilibili) + `yt-dlp`, lưu ghi chú văn bản thuần vào `vault/` (đồng bộ Git sạch sang máy khác), dựng chỉ mục tìm kiếm toàn văn SQLite FTS5 (`.local/social_vault.db`, gitignored) và xuất Excel `.xlsx`.

### Đăng nhập Brave bằng tệp bấm đúp (`launchers/`)
Mở File Explorer vào `launchers/` và bấm đúp từng tệp để mở cửa sổ Brave trực tiếp trên màn hình, tự đăng nhập rồi **đóng hẳn cửa sổ Brave đó lại**:
- `launchers/1_dang_nhap_social_global.bat` — YouTube, TikTok, Facebook, Instagram, Threads, X
- `launchers/2_dang_nhap_social_cn.bat` — Douyin, Xiaohongshu, Bilibili
- `launchers/3_dang_nhap_gemini_acc1.bat` — Gemini Web (`acc1`)

### Đồng bộ sang máy khác qua Git (`AI-REACH`)
```powershell
# 1. Kéo workspace AI-REACH về máy mới
git clone https://github.com/hieulan9d/AI-REACH.git "AI reach"
cd "AI reach"

# 2. Dựng lại chỉ mục tìm kiếm SQLite FTS5 từ vault/ (< 1 giây)
python ".agents/skills/social-research-vault/scripts/vault_manager.py" rebuild-index

# 3. Clone lại repo upstream agent-reach (vì agent-reach/ được gitignore để giữ sạch upstream)
git clone https://github.com/Panniantong/agent-reach.git agent-reach
```
