# CLAUDE.md — Hướng dẫn cho Claude / Claude Code

Khi làm việc trong workspace `d:\dự án antigravity\AI reach`:

1. **Đọc và tuân thủ toàn bộ quy tắc tại `AGENTS.md`.**
2. **Khi bắt đầu phiên:** Đọc `handoff/HANDOFF.md` và `handoff/TASKS.md` trước khi thực hiện thay đổi. Nếu cần bối cảnh kỹ thuật, đọc thêm `handoff/PROJECT_INFO.md` và `handoff/DECISIONS.md`.
3. **Môi trường Windows:** Dùng PowerShell 5.1; tránh cú pháp bash thuần (`&&`, `rm -rf`, `grep`).
4. **Trước khi kết thúc phiên hoặc khi sắp hết quota:** Cập nhật ngay `handoff/HANDOFF.md`, `handoff/TASKS.md`, `handoff/SESSION_LOG.md` (và `handoff/DECISIONS.md` nếu có quyết định mới), ghi rõ tên AI là `Claude` để Antigravity hoặc GPT có thể tiếp nối liền mạch.
5. **Không ghi bí mật** (cookie, token, API key) vào bất kỳ file markdown nào.
