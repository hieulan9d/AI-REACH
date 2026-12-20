# GEMINI.md — Hướng dẫn bổ sung cho Antigravity (Gemini)

Antigravity tự động tải cả `AGENTS.md` và `GEMINI.md`. Hãy tuân thủ toàn bộ quy tắc trong `AGENTS.md`, kèm 3 lưu ý riêng cho Antigravity:

1. **Không giữ trạng thái quan trọng chỉ trong bộ nhớ hội thoại hay artifact nội bộ:** Mọi tiến độ, quyết định và bước tiếp theo cần ghi ra `handoff/HANDOFF.md`, `handoff/TASKS.md`, `handoff/DECISIONS.md` trong workspace để GPT và Claude đọc được.
2. **Khi hoàn thành một mốc hoặc người dùng báo sắp hết quota:** Cập nhật bộ file trong `handoff/` và ghi rõ tên AI là `Antigravity`.
3. **Giữ `agent-reach/` sạch sẽ:** Không chỉnh sửa mã nguồn upstream trừ khi được yêu cầu rõ ràng.
