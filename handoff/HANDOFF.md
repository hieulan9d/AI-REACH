# HANDOFF.md — Trạng thái bàn giao hiện tại (Live Snapshot)

> **Quy tắc:** File này luôn phản ánh **trạng thái mới nhất ngay lúc này**. Mỗi khi kết thúc phiên hoặc sắp hết quota, AI hiện tại phải cập nhật trực tiếp file này để AI tiếp theo (**Antigravity → GPT → Claude → Antigravity**) tiếp nối ngay mà không cần đọc lại lịch sử dài.

---

## 1. Thông tin phiên gần nhất

- **AI vừa làm việc:** Antigravity
- **AI đề xuất tiếp theo:** Antigravity / GPT / Claude (tùy quota còn lại)
- **Thời điểm cập nhật:** 2026-12-20 14:13 (+07:00)
- **Trạng thái phiên:** Đã đăng nhập xong cả 5 profile Brave và đẩy bản khởi tạo (`e612744`) lên `https://github.com/hieulan9d/AI-REACH` (`origin/main`)

---

## 2. Mục tiêu hiện tại

Hoàn thiện vận hành dự án **AI Reach**:
1. Phân tích video/ảnh qua **Gemini Web** trên **Brave Browser** với **3 tài khoản xoay vòng** (`acc1` mặc định → `acc2` → `acc3`, tự bỏ qua profile `social-*` khi xoay vòng).
2. Đọc và lưu thông tin từ **9 mạng xã hội** bằng **2 profile Brave** (`social-global`, `social-cn`) + `yt-dlp` vào kho `vault/` chuẩn Git (`https://github.com/hieulan9d/AI-REACH`).

---

## 3. Việc vừa hoàn thành

- Người dùng đã đăng nhập xong cả **5 profile Brave** (tất cả `brave_session_initialized: true`, đã đóng cửa sổ Brave sạch sẽ):
  - **Gemini Web Vision (xoay vòng):** `acc1` *(mặc định)*, `acc2`, `acc3`.
  - **Mạng xã hội:** `social-global` *(đã đăng nhập; riêng Instagram & Threads sẽ bổ sung sau)* và `social-cn`.
- Tạo thêm [launchers/4_them_tai_khoan_gemini.bat](../launchers/4_them_tai_khoan_gemini.bat) để thêm tài khoản Google mới (`acc4`, `acc5`...) chỉ bằng 1 cú bấm đúp.
- Sửa [brave_gemini.py](../.agents/skills/gemini-web-vision/scripts/brave_gemini.py) (`is_gemini_account_profile` / `select_candidate_profiles`) để `--auto-rotate` **chỉ xoay vòng các tài khoản Gemini**, không nhảy nhầm sang `social-global` / `social-cn`.
- Kiểm chứng lại toàn bộ self-test: `brave_gemini` **12/12**, `run_vision` **4/4**, `social_reader` **6/6** đều đạt.

---

## 4. Thay đổi file & trạng thái Git

- **Repo `agent-reach/`:** Sạch (`main...origin/main`, không chỉnh sửa upstream).
- **Repo gốc `d:\dự án antigravity\AI reach`:** Đã cấu hình local `user.name = hieulan9d`, `user.email = hieulan9d@users.noreply.github.com`, commit và push lên `origin/main` (`https://github.com/hieulan9d/AI-REACH.git`). Working tree sạch.
- **File vừa thêm/cập nhật thêm ở phiên này:**
  - `.agents/skills/gemini-web-vision/scripts/brave_gemini.py` (chặn xoay vòng nhầm sang `social-*`)
  - `launchers/4_them_tai_khoan_gemini.bat`
  - `handoff/HANDOFF.md`, `handoff/TASKS.md`, `handoff/SESSION_LOG.md`

---

## 5. Bước tiếp theo chính xác (Next Exact Step)

1. Chạy kiểm chứng thực tế end-to-end với 1 link mạng xã hội (từ `social-global` hoặc `social-cn`) và/hoặc 1 ảnh/video mẫu (qua `gemini-web-vision` trên `acc1`/`acc2`/`acc3`), kiểm tra lưu vào `vault/`, `search` và `export-excel`.
2. Đảm bảo chuyển repo `https://github.com/hieulan9d/AI-REACH` sang **Private** trên GitHub trước khi đẩy ghi chú nghiên cứu cá nhân trong `vault/`.
3. Khi người dùng sẵn sàng, đăng nhập bổ sung Instagram & Threads vào `social-global`.

---

## 6. Blocker / Lưu ý quan trọng cho AI kế tiếp

- **Luôn mở workspace tại `d:\dự án antigravity\AI reach`**.
- **Bảo mật Git:** Không bao giờ commit `%LOCALAPPDATA%\AI-Vision\brave-profiles\`, cookie hay `.local/*.db`. Nhắc người dùng chuyển `AI-REACH` sang `Private` nếu sắp đẩy ghi chú cá nhân trong `vault/`.
- **Instagram & Threads:** Hiện chưa đăng nhập trong `social-global`; chỉ gọi khi người dùng báo đã đăng nhập bổ sung.
