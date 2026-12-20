# Brave Multi-Profile Architecture (Mỗi tài khoản 1 profile riêng)

## Cách tách biệt từng tài khoản & bộ nhớ đệm (Cache)

Dữ liệu phiên của từng tài khoản Brave và cache phân tích cục bộ đều được lưu **ngoài thư mục dự án** để không bao giờ bị lộ hoặc commit nhầm vào Git:

```text
%LOCALAPPDATA%\AI-Vision\
├── brave-profiles\
│   ├── profiles.json      # Chỉ lưu tên profile, nhãn, đường dẫn, mặc định, cooldown (KHÔNG lưu mật khẩu/cookie)
│   ├── acc1\              # Hồ sơ Brave riêng của tài khoản 1 (do chính Brave quản lý phiên)
│   └── acc2\              # Hồ sơ Brave riêng của tài khoản 2
└── cache\
    ├── <hash>.meta.json   # Metadata kết quả phân tích (bao gồm chat_url để hỏi tiếp không tải lại tệp)
    └── <hash>.txt         # Nội dung phân tích chuẩn hóa đã kiểm chứng
```

> Có thể đổi thư mục bằng biến môi trường `AI_VISION_PROFILES_DIR` và `AI_VISION_CACHE_DIR`.

## Tính năng tối ưu nổi bật

1. **Xoay vòng tài khoản tự động (`--auto-rotate`) + Cooldown thông minh**:
   - Khi một tài khoản gặp `QUOTA_EXCEEDED` trên Gemini Web, script tự đánh dấu thời gian chờ tạm (`cooldown_until`, mặc định 60 phút) và tự động chuyển sang profile tài khoản kế tiếp nếu bật `--auto-rotate`.
   - **Không bao giờ vượt cổng đăng nhập/CAPTCHA**: Gặp `AUTH_REQUIRED` hoặc `CAPTCHA_REQUIRED` sẽ dừng ngay lập tức để bạn tự thao tác.
2. **Trích xuất DOM sang Markdown chuẩn (`DOM_TO_MARKDOWN_JS`)**:
   - Chuyển đổi trực tiếp DOM phản hồi của Gemini Web (`<h2>`, `<table>`, `<pre><code>`, danh sách) thành GitHub-Flavored Markdown sạch, không bị vỡ bảng mốc thời gian hay mất dấu backtick như `inner_text()`.
3. **Hỏi tiếp không tải lại video (`--chat-url`)**:
   - Mỗi lần phân tích thành công trả về `chat_url` (và lưu trong cache). Lượt hỏi tiếp trên cùng video chỉ cần truyền `--chat-url` để mở đúng hội thoại cũ trong đúng profile đó.
4. **Tải nhiều tệp trong 1 lượt (`--file` lặp lại)**:
   - Hỗ trợ so sánh nhiều ảnh chụp màn hình/thiết kế (`--task compare --file before.png --file after.png`) chỉ trong 1 lượt Gemini Web.

## Bảng lệnh nhanh

| Tác vụ | Lệnh PowerShell |
| :--- | :--- |
| Xem danh sách profile Brave & trạng thái cooldown | `python ".agents/skills/gemini-web-vision/scripts/brave_gemini.py" profile list` |
| Tạo profile riêng cho tài khoản | `python ".agents/skills/gemini-web-vision/scripts/brave_gemini.py" profile create acc1 --label "Tài khoản chính" --default` |
| Mở Brave để bạn tự đăng nhập Gemini cho profile | `python ".agents/skills/gemini-web-vision/scripts/brave_gemini.py" login --profile acc1` |
| Xóa cooldown thủ công cho 1 profile | `python ".agents/skills/gemini-web-vision/scripts/brave_gemini.py" profile clear-cooldown acc1` |
| Chạy trọn gói 1 lệnh (cache + auto-rotate + validate) | `python ".agents/skills/gemini-web-vision/scripts/run_vision.py" --file "demo.mp4" --task auto --goal "Tóm tắt" --auto-rotate` |
| Hỏi tiếp trên cùng video không tải lại tệp | `python ".agents/skills/gemini-web-vision/scripts/run_vision.py" --profile acc1 --chat-url "<chat_url>" --goal "Soi kỹ mốc 00:45"` |
| Xem / xóa cache cục bộ | `python ".agents/skills/gemini-web-vision/scripts/vision_helper.py" cache list` / `cache clear` |
| Nén bản nhẹ 720p cho video quá lớn (giữ nguyên file gốc) | `python ".agents/skills/gemini-web-vision/scripts/vision_helper.py" prepare-video "big.mkv" --out "light.mp4" --dry-run` |

## Lưu ý khi vận hành thực tế

- Sau khi chạy `login --profile <tên>` và đăng nhập xong vào Gemini Web, **hãy đóng cửa sổ Brave của profile đó** trước khi để agent chạy `run_vision.py` hoặc `brave_gemini.py ask` (vì Brave khóa `--user-data-dir` khi cùng 1 profile đang mở).
- Hai profile khác nhau có thể chạy độc lập hoàn toàn mà không ảnh hưởng Brave cá nhân bạn đang lướt web.
