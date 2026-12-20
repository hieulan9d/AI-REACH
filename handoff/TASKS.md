# TASKS.md — Danh sách công việc dùng chung

Quy ước trạng thái:
- `[ ]` Chưa làm
- `[~]` Đang làm dở (ghi rõ AI đang giữ + tiến độ)
- `[x]` Đã hoàn thành (ghi rõ AI thực hiện + ngày)
- `[-]` Tạm hoãn / Không cần nữa

---

## Đang làm (In Progress)

- *(Sẵn sàng chạy kiểm chứng thực tế với link MXH hoặc ảnh/video đầu tiên)*

---

## Sắp làm / Gợi ý ưu tiên (Backlog)

- [ ] Chạy kiểm chứng thực tế end-to-end với 1 link mạng xã hội và 1 video/ảnh mẫu (lưu vào `vault/`, kiểm tra `search` và `export-excel`).
- [ ] Đăng nhập bổ sung **Instagram** & **Threads** vào profile `social-global` khi người dùng sẵn sàng.
- [ ] Kiểm tra & xác thực thực tế 2 kênh `agent-reach` đang báo `[!]`: GitHub (`gh`) và Exa Web Search (`mcporter`).
- [ ] (Tùy chọn) Dọn/xóa thư mục cũ `d:\dự án antigravity\AI Vision` sau khi xác nhận `AI reach` hoạt động ổn định.
- [ ] (Tùy chọn) Đồng bộ skill `agent-reach` sang Antigravity (`~/.agents/skills`) và Codex (`~/.codex/skills`).

---

## Đã hoàn thành (Done)

- [x] Khảo sát dự án `agent-reach` v1.5.0 và chạy chẩn đoán `agent-reach doctor` *(Antigravity — 2026-12-20)*
- [x] Thiết lập hệ thống chuyển đổi đa AI (`README.md`, `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `handoff/*`, `scripts/handoff-status.ps1`) *(Antigravity — 2026-12-20)*
- [x] Xây dựng & tích hợp skill `gemini-web-vision` (Brave multi-profile, cache dấu vân tay tệp, DOM->Markdown, đa tệp, `--chat-url`, auto-rotate) vào `AI reach` *(Antigravity — 2026-12-20)*
- [x] Xây dựng & tích hợp skill `social-research-vault` (9 nền tảng, 2 profile `social-global` & `social-cn`, `yt-dlp`, kho `vault/` chuẩn Git, SQLite FTS5 đa ngôn ngữ, xuất Excel) vào `AI reach` *(Antigravity — 2026-12-20)*
- [x] Tạo bộ `launchers/*.bat` (gồm `4_them_tai_khoan_gemini.bat`), sửa `brave_gemini.py` loại trừ `social-*` khi xoay vòng, đạt 100% self-test *(Antigravity — 2026-12-20)*
- [x] Hoàn tất đăng nhập 5 profile Brave (`acc1`, `acc2`, `acc3`, `social-global` [chừa IG/Threads], `social-cn`) *(Người dùng + Antigravity — 2026-12-20)*
- [x] Cấu hình git local (`hieulan9d`), commit và push 31 file khởi tạo lên `https://github.com/hieulan9d/AI-REACH` (`origin/main`) *(Antigravity — 2026-12-20)*
