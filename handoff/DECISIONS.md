# DECISIONS.md — Nhật ký quyết định kỹ thuật & quy ước

Ghi lại các quyết định đã chốt để AI sau không thay đổi ngược lại hoặc tốn quota bàn lại từ đầu.

---

## D-001: Tách lớp tài liệu bàn giao ra thư mục gốc workspace (2026-12-20 — Antigravity)
- **Quyết định:** Đặt `README.md`, `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `handoff/`, `scripts/` tại thư mục gốc `d:\dự án antigravity\AI reach\`, giữ thư mục `agent-reach/` sạch nguyên bản theo upstream git.
- **Lý do:** Repo `agent-reach/` là bản clone của `Panniantong/agent-reach`. Việc không sửa file tracked trong `agent-reach/` giúp `git pull` cập nhật phiên bản mới không bị xung đột merge, đồng thời upstream cũng có chủ trương giữ file cấu hình AI ở mức local.

## D-002: Dùng `AGENTS.md` làm nguồn quy tắc duy nhất (SSOT) cho 3 AI (2026-12-20 — Antigravity)
- **Quyết định:** Viết quy tắc đầy đủ trong `AGENTS.md`; `CLAUDE.md` và `GEMINI.md` chỉ làm file định tuyến ngắn trỏ về `AGENTS.md` và `handoff/`.
- **Lý do:** Antigravity và GPT/Codex tự đọc `AGENTS.md`; Claude Code tự đọc `CLAUDE.md`; Antigravity cũng đọc `GEMINI.md`. Tránh sao chép nội dung giống nhau ra 3 file sẽ giảm tốn token và tránh mâu thuẫn khi cập nhật quy tắc.

## D-003: Lưu trạng thái bàn giao bằng file Markdown thuần trên đĩa (2026-12-20 — Antigravity)
- **Quyết định:** Lưu ngữ cảnh phiên vào `handoff/HANDOFF.md`, `TASKS.md`, `DECISIONS.md`, `SESSION_LOG.md` bằng Markdown ngắn gọn, không chứa bí mật.
- **Lý do:** Mọi AI CLI/IDE (Antigravity, Codex, Claude Code) đều đọc được trực tiếp, và nếu cần chuyển sang ChatGPT Web / Claude Web thì người dùng chỉ cần copy/đính kèm `HANDOFF.md` là xong.

## D-004: Dùng Structured Markdown làm định dạng mặc định cho `gemini-web-vision` (2026-12-20 — Antigravity)
- **Quyết định:** Mặc định trả về Structured Markdown 5 mục cố định (trích trực tiếp từ DOM Gemini Web sang GFM Markdown), chỉ bật `--format json` hoặc `--format hybrid` khi script cần parse cứng.
- **Lý do:** Tiết kiệm ~20–35% token so với JSON, chịu được cắt ngắn phản hồi, không bị vỡ cú pháp escape khi đọc từ Gemini Web và phục vụ tốt cho cả người dùng lẫn agent.

## D-005: Tách profile Brave độc lập ngoài workspace & dùng 2 profile cho 9 mạng xã hội (2026-12-20 — Antigravity)
- **Quyết định:** Toàn bộ profile Brave lưu ngoài dự án (`%LOCALAPPDATA%\AI-Vision\brave-profiles\`); mỗi tài khoản Gemini Web là 1 profile riêng (`acc1`, `acc2`...); 9 mạng xã hội chia thành 2 profile (`social-global` và `social-cn`); không lưu mật khẩu/cookie và dừng ngay khi gặp đăng nhập/CAPTCHA.
- **Lý do:** Không xung đột Brave cá nhân, không bao giờ lọt phiên đăng nhập lên Git, và cho phép xoay vòng tài khoản Gemini khi chạm giới hạn.

## D-006: Kho tri thức Git-portable (Markdown + JSONL trong Git, SQLite FTS5 cục bộ gitignored) (2026-12-20 — Antigravity)
- **Quyết định:** Track `vault/index.jsonl` và `vault/items/**/*.md` trên Git (`https://github.com/hieulan9d/AI-REACH`); gitignore `.local/social_vault.db` và `agent-reach/` (repo upstream riêng).
- **Lý do:** Tránh xung đột file nhị phân SQLite khi đồng bộ giữa nhiều máy tính (chỉ cần chạy `vault_manager.py rebuild-index` trên máy mới) và không làm hỏng repo upstream `agent-reach/`.
