# Social Research Vault (Git-Portable Knowledge Base)

Thư mục này lưu toàn bộ thông tin đã đọc và phân tích từ mạng xã hội dưới dạng văn bản thuần (UTF-8) để đồng bộ sạch qua **Git** giữa nhiều máy tính mà không lo xung đột tệp nhị phân:

- `index.jsonl` — Chỉ mục nhẹ (1 dòng JSON cho mỗi mục đã lưu, thân thiện với `git diff`).
- `items/<platform>/<YYYY-MM>/<id>_<slug>.md` — Ghi chú Markdown đầy đủ (metadata, nội dung trích xuất, bản dịch/tóm tắt và phân tích hình ảnh/video từ `gemini-web-vision`).

> Chỉ mục tìm kiếm toàn văn SQLite (`.local/social_vault.db`) bị bỏ qua bởi `.gitignore` để tránh xung đột Git. Khi kéo repo về máy mới (`git clone` / `git pull`), chỉ cần chạy:
> ```powershell
> python ".agents/skills/social-research-vault/scripts/vault_manager.py" rebuild-index
> ```
