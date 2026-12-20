# AGENTS.md — Quy tắc làm việc chung cho mọi AI Agent

File này là **nguồn quy tắc chuẩn duy nhất (Single Source of Truth)** cho workspace `d:\dự án antigravity\AI reach`, dùng chung khi luân chuyển giữa **Antigravity (Gemini)**, **GPT (Codex / ChatGPT)** và **Claude (Claude Code)**.

---

## 1. Bối cảnh dự án nhanh

- **Workspace gốc:** `d:\dự án antigravity\AI reach`
- **Mã nguồn chính:** `agent-reach/` (bản clone git của `Panniantong/agent-reach`, v1.5.0, cài đặt editable bằng Python 3.13)
- **Môi trường:** Windows, shell mặc định là **Windows PowerShell 5.1** (không dùng cú pháp bash như `&&`, `rm -rf`, `grep`; dùng `;` và cmdlet PowerShell).
- **Thông tin kỹ thuật chi tiết:** xem `handoff/PROJECT_INFO.md` (không cần quét lại toàn bộ repo trừ khi làm task liên quan trực tiếp đến mã nguồn).

---

## 2. Giao thức Bắt đầu phiên (BẮT BUỘC cho mọi AI mới)

Ngay khi bắt đầu cuộc hội thoại mới hoặc tiếp nhận công việc từ một AI khác:

1. Đọc **`handoff/HANDOFF.md`** để nắm trạng thái mới nhất, việc đang dở và bước tiếp theo.
2. Đọc **`handoff/TASKS.md`** để xem danh sách đầu việc ưu tiên.
3. Đọc **`handoff/DECISIONS.md`** nếu task liên quan đến kiến trúc, cấu hình hoặc quy ước đã thống nhất.
4. Nếu phiên trước bị ngắt đột ngột (chưa kịp cập nhật `HANDOFF.md`), chạy nhanh:
   ```powershell
   git -C "d:\dự án antigravity\AI reach\agent-reach" status -sb
   git -C "d:\dự án antigravity\AI reach\agent-reach" diff --stat
   ```
5. Tóm tắt ngắn gọn (3–5 dòng) cho người dùng biết bạn đã nắm ngữ cảnh gì và chuẩn bị làm bước nào tiếp theo, rồi làm tiếp — **không lặp lại việc AI trước đã làm xong**.

---

## 3. Giao thức Bàn giao khi sắp hết quota / kết thúc phiên

Khi người dùng báo **sắp hết quota / chuẩn bị chuyển AI / chốt phiên**, hoặc sau khi hoàn thành một mốc công việc quan trọng, **BẮT BUỘC** cập nhật bộ nhớ trên ổ đĩa trước khi trả lời kết thúc:

1. **Cập nhật `handoff/HANDOFF.md`** (ghi đè mục Trạng thái hiện tại cho gọn, dễ đọc):
   - AI vừa làm việc (Antigravity / GPT / Claude) và thời gian.
   - Mục tiêu phiên và trạng thái hoàn thành.
   - Các file đã tạo/sửa + trạng thái git hiện tại.
   - Lệnh test/kiểm tra đã chạy và kết quả.
   - **Bước tiếp theo chính xác (Next Exact Step)** cho AI kế tiếp.
   - Blocker / rủi ro / câu hỏi còn mở (nếu có).
2. **Cập nhật `handoff/TASKS.md`**: đánh dấu `[x]` các việc xong, cập nhật việc `[~]` đang làm dở hoặc thêm việc mới phát sinh.
3. **Cập nhật `handoff/DECISIONS.md`**: chỉ thêm nếu có quyết định kỹ thuật/cấu hình mới.
4. **Thêm 1 mục ngắn vào đầu `handoff/SESSION_LOG.md`** (mới nhất ở trên cùng, tối đa 5–8 dòng).

> **Mẹo chống mất ngữ cảnh đột ngột:** Khi làm task dài (nhiều bước), hãy cập nhật `handoff/HANDOFF.md` ngay sau mỗi mốc quan trọng thay vì chờ tới cuối phiên.

---

## 4. Quy tắc làm việc & an toàn

- **Bảo vệ repo upstream `agent-reach/`:** Không chỉnh sửa file trong `agent-reach/` trừ khi người dùng yêu cầu sửa code hoặc tùy biến tính năng, để tránh xung đột khi `git pull`. Mọi tài liệu quản lý dự án và bàn giao đặt ở thư mục gốc workspace (`d:\dự án antigravity\AI reach\`) và `handoff/`.
- **Tuyệt đối không lưu bí mật:** Không bao giờ ghi cookie, API key, token, mật khẩu hoặc đường dẫn chứa credentials vào `handoff/*.md`, `README.md` hay git commit.
- **Giữ file bàn giao gọn nhẹ:** Tránh dán log dài hàng trăm dòng vào `HANDOFF.md` hoặc `SESSION_LOG.md`; chỉ tóm tắt nguyên nhân, kết quả và file liên quan để tiết kiệm token/quota cho AI tiếp theo.
- **Ngôn ngữ giao tiếp:** Trả lời và ghi chép bàn giao bằng **tiếng Việt** (giữ nguyên thuật ngữ kỹ thuật, tên file, lệnh CLI bằng tiếng Anh).

---

## 5. Quy tắc định tuyến Skill (`gemini-web-vision` & `social-research-vault`)

- **Xem & phân tích video/ảnh tiết kiệm quota (`gemini-web-vision`):** Bất cứ khi nào người dùng gửi video, ảnh, ảnh chụp màn hình hoặc yêu cầu xem/phân tích nội dung trực quan, kích hoạt và tuân thủ [`.agents/skills/gemini-web-vision/SKILL.md`](./.agents/skills/gemini-web-vision/SKILL.md). Không gọi `read_file` trực tiếp lên raw video/ảnh trừ khi Gemini Web không khả dụng và người dùng đồng ý phương án dự phòng.
- **Đọc 9 mạng xã hội & lưu kho tri thức (`social-research-vault`):** Khi người dùng gửi link hoặc yêu cầu đọc, lưu, tìm kiếm, xuất Excel cho **TikTok, Facebook, YouTube, X, Threads, Instagram, Douyin, Xiaohongshu, Bilibili**, kích hoạt [`.agents/skills/social-research-vault/SKILL.md`](./.agents/skills/social-research-vault/SKILL.md) (dùng 2 profile Brave riêng `social-global` và `social-cn` + `yt-dlp`, kiểm tra trùng trước khi đọc, lưu Markdown + JSONL chuẩn Git vào `vault/`).
- **An toàn phiên Brave & Git:** Toàn bộ profile Brave nằm ngoài workspace (`%LOCALAPPDATA%\AI-Vision\brave-profiles\`), không bao giờ lưu mật khẩu/cookie/token, dừng ngay khi gặp đăng nhập/2FA/QR/CAPTCHA, và không commit `.local/*.db`, `agent-reach/`, video tạm hay dữ liệu phiên lên Git.
