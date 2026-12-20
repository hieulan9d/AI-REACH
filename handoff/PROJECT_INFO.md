# PROJECT_INFO.md — Hồ sơ kỹ thuật dự án AI Reach

File này lưu các thông tin nền tảng ít thay đổi để mọi AI (**Antigravity**, **GPT**, **Claude**) nắm ngay bối cảnh mà không cần quét lại toàn bộ repo mỗi lần chuyển phiên.

---

## 1. Tổng quan dự án

- **Tên workspace:** `AI reach` (`d:\dự án antigravity\AI reach`)
- **Dự án lõi:** **Agent Reach** (`Panniantong/agent-reach`), phiên bản `1.5.0`, giấy phép MIT.
- **Mục đích:** Cung cấp khả năng truy cập, tìm kiếm và đọc dữ liệu internet cho AI Agent trên nhiều nền tảng (Web, YouTube, RSS, GitHub, Exa Search, Twitter/X, Reddit, Facebook, Instagram, Bilibili, Xiaohongshu, LinkedIn, Boss直聘, V2EX, Xueqiu, Xiaoyuzhou...).
- **Triết lý tổ chức workspace:**
  - Thư mục `agent-reach/` giữ sạch theo upstream git (`main...origin/main`) để dễ cập nhật (`git pull`).
  - Thư mục gốc và `handoff/` lưu tài liệu tiếng Việt, quy tắc cho 3 AI và trạng thái bàn giao.

---

## 2. Môi trường thực tế trên máy

| Hạng mục | Giá trị hiện tại |
|---|---|
| Hệ điều hành | Windows |
| Shell mặc định | Windows PowerShell 5.1 |
| Python | `3.13.15` |
| Gói `agent-reach` | `1.5.0` (cài dạng **editable** trỏ thẳng tới `D:\dự án antigravity\AI reach\agent-reach`) |
| Lệnh CLI | `agent-reach` (`C:\Users\hieu\AppData\Local\Programs\Python\Python313\Scripts\agent-reach.exe`) |
| Thư mục cấu hình cục bộ | `%USERPROFILE%\.agent-reach\` (KHÔNG bao giờ commit hoặc chép cookie/key từ đây ra workspace) |
| Repo Git | `agent-reach/` — nhánh `main`, commit mốc khởi tạo handoff: `94f06c1` |

---

## 3. Cấu trúc mã nguồn chính trong `agent-reach/`

- `agent_reach/cli.py`: Điểm vào CLI (`setup`, `install`, `configure`, `doctor`, ...).
- `agent_reach/core.py` & `config.py`: Lõi cấu hình và điều phối.
- `agent_reach/doctor.py` & `probe.py`: Hệ thống tự chẩn đoán trạng thái các kênh.
- `agent_reach/channels/`: Các kênh tích hợp (`web`, `youtube`, `rss`, `github`, `exa_search`, `twitter`, `reddit`, `facebook`, `instagram`, `bilibili`, `xiaohongshu`, `linkedin`, `boss`, `v2ex`, `xueqiu`, `xiaoyuzhou`, `mcporter`, `_opencli_site`).
- `agent_reach/backends/`: Backend dùng chung (vd: `opencli.py`).
- `agent_reach/integrations/mcp_server.py`: Tích hợp MCP Server.
- `agent_reach/guides/` & `agent_reach/skill/`: Tài liệu hướng dẫn cấu hình kênh và `SKILL.md`.
- `tests/`: Bộ kiểm thử `pytest`.

---

## 4. Trạng thái kênh (Snapshot từ `agent-reach doctor` — 2026-12-20)

- **Đang sẵn sàng (5/16 kênh):**
  - YouTube (thông tin video & phụ đề)
  - V2EX (public API)
  - RSS/Atom
  - Web đọc bất kỳ (Jina Reader)
  - Bilibili (API tìm kiếm trực tiếp; bản đầy đủ cần thêm `bili-cli` qua `pipx install bilibili-cli`)
- **Đã cấu hình nhưng cần kiểm tra thực tế (2 kênh):**
  - GitHub (`gh` CLI đã có và phát hiện cấu hình auth, doctor không chạy lệnh ghi `device-id`)
  - Exa Web Search (đã ghi vào cấu hình `mcporter`, chưa kiểm tra kết nối trực tiếp)
- **Chưa cài / chưa mở khóa (9 kênh tùy chọn):**
  - Twitter/X, Reddit, Facebook, Instagram, Xiaohongshu, Xiaoyuzhou, Xueqiu, LinkedIn, Boss直聘.

---

## 5. Vị trí Skills trên máy của 3 AI (tham khảo)

- **Antigravity:** `%USERPROFILE%\.agents\skills\` (chưa cài skill `agent-reach` riêng tại đây)
- **Claude Code:** `%USERPROFILE%\.claude\skills\` (đã có `agent-reach`)
- **Codex / GPT:** `%USERPROFILE%\.codex\skills\` (chưa cài skill `agent-reach` riêng tại đây)

---

## 6. Lệnh thường dùng (PowerShell 5.1)

```powershell
# Kiểm tra sức khỏe các kênh
agent-reach doctor

# Kiểm tra trạng thái git repo upstream
git -C "d:\dự án antigravity\AI reach\agent-reach" status -sb

# Chạy kiểm thử (nếu đã cài nhóm dev dependencies)
pytest "d:\dự án antigravity\AI reach\agent-reach\tests"

# Xem nhanh bảng tóm tắt bàn giao / tạo prompt chuyển AI
.\scripts\handoff-status.ps1
```
