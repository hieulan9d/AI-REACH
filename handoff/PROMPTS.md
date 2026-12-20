# PROMPTS.md — Mẫu câu lệnh chuyển đổi giữa Antigravity / GPT / Claude

Dùng các mẫu ngắn bên dưới để chuyển phiên trong vài giây mà không phải giải thích lại từ đầu.

---

## 1. Khi AI hiện tại SẮP HẾT QUOTA (Chốt bàn giao)

Dán câu này cho AI đang dùng (**Antigravity / GPT / Claude**) trước khi dừng:

```text
Tôi sắp hết quota và sẽ chuyển sang AI khác làm tiếp. Hãy cập nhật ngay:
1. handoff/HANDOFF.md (trạng thái hiện tại, việc đã xong, việc đang dở, file đã sửa, bước tiếp theo chính xác)
2. handoff/TASKS.md
3. handoff/SESSION_LOG.md (thêm 1 mục ngắn trên cùng)
4. handoff/DECISIONS.md (nếu có quyết định mới)
Nhớ ghi rõ tên AI của bạn và không ghi bất kỳ cookie/token/key nào.
```

---

## 2. Khi mở AI MỚI trong IDE / CLI (Antigravity, Codex CLI, Claude Code)

Mở workspace tại `d:\dự án antigravity\AI reach` rồi dán:

```text
Tiếp tục dự án AI Reach từ phiên trước. Hãy đọc AGENTS.md, handoff/HANDOFF.md và handoff/TASKS.md, tóm tắt ngắn trạng thái hiện tại trong 3-5 dòng rồi thực hiện ngay bước tiếp theo.
```

---

## 3. Khi AI trước bị NGẮT ĐỘT NGỘT (chưa kịp chốt bàn giao)

Dán câu này cho AI mới:

```text
AI trước bị hết quota đột ngột nên chưa kịp cập nhật handoff. Hãy đọc AGENTS.md, handoff/HANDOFF.md, handoff/TASKS.md và kiểm tra git status / git diff trong agent-reach/ để đối chiếu thực tế trên ổ đĩa. Sau đó cập nhật lại handoff/HANDOFF.md rồi làm tiếp phần đang dở.
```

*(Mẹo: Bạn cũng có thể chạy `.\scripts\handoff-status.ps1 -Copy` trong PowerShell để tự động copy sẵn bản tóm tắt + prompt vào clipboard.)*

---

## 4. Khi chuyển sang ChatGPT Web / Claude Web (không đọc được ổ đĩa trực tiếp)

Chạy lệnh sau trong PowerShell tại `d:\dự án antigravity\AI reach`:

```powershell
.\scripts\handoff-status.ps1 -WebPrompt -Copy
```

Rồi bấm `Ctrl+V` dán thẳng vào ChatGPT Web hoặc Claude Web. Khi kết thúc phiên trên Web, yêu cầu AI xuất ra nội dung mới cho `HANDOFF.md` để dán lại vào file.
