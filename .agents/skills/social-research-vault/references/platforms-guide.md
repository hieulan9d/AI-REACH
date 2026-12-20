# 9-Platform Social Reader & Git Multi-Machine Sync Guide

## 1. Bảng phân tuyến 9 nền tảng vào 2 Profile Brave

| Nền tảng | Profile Brave | Chiến lược mặc định | Lưu ý thực tế |
| :--- | :--- | :--- | :--- |
| **YouTube** | `social-global` | `ytdlp-first` | Lấy tiêu đề/mô tả/phụ đề không cần mở Brave; chỉ tải `<=720p` khi cần xem hình bằng `gemini-web-vision`. |
| **TikTok** | `social-global` | `ytdlp-first` | Video công khai đọc nhanh bằng `yt-dlp`; xem bình luận/feed mở qua `social-global` (dừng nếu hiện slider CAPTCHA). |
| **Facebook** | `social-global` | `brave-profile` | Cần tự đăng nhập sẵn trong `social-global`; chỉ đọc link chọn lọc, tránh mở dồn dập. |
| **Instagram** | `social-global` | `brave-profile` | Ảnh/Reels trích text + chụp/tải đẩy sang `gemini-web-vision`. |
| **Threads** | `social-global` | `brave-profile` | Đọc bài viết/chuỗi trả lời qua `social-global`. |
| **X (Twitter)** | `social-global` | `brave-profile` | Bắt buộc đăng nhập để xem thread dài và media đầy đủ. |
| **Douyin (抖音)** | `social-cn` | `brave-profile` | Thường yêu cầu đăng nhập QR/SMS và xác minh trượt (`滑动验证`); dừng ngay để bạn tự xác nhận. |
| **Xiaohongshu (小红书)** | `social-cn` | `brave-profile` | Rất nhiều nội dung nằm trên ảnh bìa/slide tiếng Trung -> đẩy sang `gemini-web-vision` để dịch & phân tích bố cục. |
| **Bilibili (哔哩哔哩)** | `social-cn` | `ytdlp-first` | Clip công khai lấy metadata nhanh bằng `yt-dlp`; cần bình luận/chất lượng cao mở bằng `social-cn`. |

## 2. Cấu trúc đồng bộ qua Git sang máy khác (An toàn tuyệt đối)

### Những gì ĐƯỢC đẩy lên Git (khuyên dùng Private Repo)
- `.agents/skills/` — Toàn bộ skill (`gemini-web-vision` + `social-research-vault`).
- `AGENTS.md`, `README.md`, `.gitignore`, `.gitattributes`.
- `vault/index.jsonl` và `vault/items/**/*.md` — Toàn bộ bài đã lưu, link gốc, tóm tắt, bản dịch, phân tích từ Gemini Web, tag, trạng thái.

### Những gì TUYỆT ĐỐI KHÔNG đẩy lên Git (đã chặn sẵn trong `.gitignore`)
- Thư mục profile Brave (`%LOCALAPPDATA%\AI-Vision\brave-profiles\`) — chứa phiên đăng nhập cá nhân.
- `.local/social_vault.db` — SQLite nhị phân (dễ xung đột Git khi sửa từ 2 máy; tự dựng lại trong < 0.1 giây).
- `temp/`, `exports/`, video `.mp4`/`.mkv`, cookie, `.env`.

## 3. Quy trình đồng bộ trên máy thứ 2

```powershell
# 1. Kéo toàn bộ skill + kho tri thức về máy mới
git clone <url-private-repo-cua-ban> "AI Vision"
cd "AI Vision"

# 2. Dựng lại chỉ mục tìm kiếm SQLite FTS5 từ dữ liệu Markdown/JSONL (chưa tới 1 giây)
python ".agents/skills/social-research-vault/scripts/vault_manager.py" rebuild-index

# 3. Khởi tạo lại các profile Brave cục bộ trên máy mới (không lưu mật khẩu trong Git)
python ".agents/skills/social-research-vault/scripts/social_reader.py" init-profiles
python ".agents/skills/gemini-web-vision/scripts/brave_gemini.py" profile create acc1 --label "Gemini chính" --default

# 4. Tự đăng nhập 1 lần trên máy mới cho các profile bạn cần dùng
python ".agents/skills/social-research-vault/scripts/social_reader.py" login --profile social-global
python ".agents/skills/social-research-vault/scripts/social_reader.py" login --profile social-cn
python ".agents/skills/gemini-web-vision/scripts/brave_gemini.py" login --profile acc1
```
