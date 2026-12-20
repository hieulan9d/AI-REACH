# Task-Specific Prompt Templates for Gemini Web

Các mẫu prompt dưới đây được tối ưu để gửi vào **Gemini Web** sau khi đã tải video hoặc ảnh lên. Mọi mẫu đều áp dụng quy tắc:
- **Bám sát bằng chứng trực quan** (chống bịa đặt / hallucination).
- **Trích dẫn mốc thời gian `MM:SS`** (với video) hoặc **vùng ảnh** (với ảnh).
- **Tối ưu mật độ thông tin** để agent chính không tốn nhiều token đọc lại.

> Mẹo: Có thể tự động sinh prompt hoàn chỉnh bằng lệnh:
> `python ".agents/skills/gemini-web-vision/scripts/vision_helper.py" prompt --task <task> --goal "<mục tiêu>" --format markdown --lang vi`

---

## Universal Guardrails (Luôn đi kèm mọi prompt)

```text
QUY TẮC BẮT BUỘC:
1. Chỉ báo cáo những gì thực sự nhìn thấy hoặc nghe thấy trong tệp đính kèm.
2. Tuyệt đối KHÔNG suy đoán hoặc bịa đặt chữ, số liệu, lời thoại bị mờ/nhanh. Nếu không rõ, ghi rõ `[Không rõ]` kèm mốc thời gian/vùng.
3. Với video, luôn ghi mốc thời gian chính xác dạng `MM:SS` (ví dụ `00:14 - 00:28`).
4. Trình bày súc tích, giàu thông tin thực tế, tránh lời mở đầu/kết thúc xã giao.
```

---

## 1. `video-summary` — Tóm tắt video & Timeline chi tiết

**Khi dùng**: Người dùng gửi video muốn hiểu nhanh toàn bộ nội dung, diễn biến, lời nói chính và các cảnh quan trọng.

**Trọng tâm cần hỏi Gemini Web**:
- Chia video thành các phân đoạn hợp lý theo chuyển cảnh hoặc thay đổi nội dung (`MM:SS - MM:SS`).
- Với mỗi phân đoạn: mô tả hành động/hình ảnh chính, tóm tắt lời nói/âm thanh nổi bật, ghi lại chữ hiển thị trên màn hình.
- Nêu rõ thông điệp/kết quả cuối cùng và các mốc đáng chú ý nhất liên quan đến mục tiêu người dùng.

---

## 2. `video-edit-qa` — Review dựng video / QC hậu kỳ

**Khi dùng**: Kiểm tra chất lượng video trước khi xuất bản, tìm lỗi cắt ghép, nhịp dựng, phụ đề, màu sắc, âm thanh, khung hình thừa.

**Trọng tâm cần hỏi Gemini Web**:
- Liệt kê từng cảnh cắt (`MM:SS`) và đánh giá nhịp độ (nhanh/chậm/lặp/chết khung).
- Soát lỗi thị giác: jump cut lỗi, khung đen (black frame), lệch khung, vật thể lạ, lệch màu giữa các shot, text bị che/tràn lề safe-zone.
- Soát phụ đề & chữ trên hình: lỗi chính tả, lệch thời điểm so với lời nói, font khó đọc.
- Soát âm thanh (nếu có): đoạn im lặng bất thường, nhạc nền át giọng nói, tiếng ồn.
- Đưa bảng danh sách cần sửa theo mức độ ưu tiên (`Cao / Trung bình / Thấp`) kèm timestamp chính xác.

---

## 3. `ui-bug` — Phân tích video quay màn hình / Tái hiện lỗi phần mềm

**Khi dùng**: Người dùng gửi video quay màn hình thao tác app/web bị lỗi, lag, vỡ giao diện hoặc hành vi sai.

**Trọng tâm cần hỏi Gemini Web**:
- Ghi lại chuỗi thao tác người dùng theo đúng thứ tự thời gian (`MM:SS`: click vào nút nào, nhập gì, chuyển màn hình nào).
- Ghi **nguyên văn** mọi thông báo lỗi, toast, dialog, mã lỗi HTTP/console, URL hoặc trạng thái UI bất thường.
- Phân biệt rõ: **Hành vi thực tế thấy trong video** vs. **Thời điểm phát sinh lỗi**.
- Ghi rõ các vùng giao diện bị cắt/mờ không đọc được chữ (nếu có) để tránh agent đoán sai tên trường hoặc mã lỗi.

---

## 4. `image-analysis` — Phân tích ảnh / Thiết kế / Screenshot

**Khi dùng**: Người dùng gửi 1 hoặc nhiều ảnh (thiết kế UI, ảnh sản phẩm, ảnh chụp hiện trường, poster, ảnh chụp màn hình).

**Trọng tâm cần hỏi Gemini Web**:
- Xác định bố cục tổng thể và các thành phần chính theo vùng (Trên / Giữa / Dưới / Trái / Phải).
- Đọc chính xác các chữ, nhãn, số liệu, nút bấm, giá tiền hoặc chú thích quan trọng.
- Đánh giá theo đúng mục tiêu người dùng (ví dụ: thẩm mỹ/bố cục, lỗi căn lề, nhận diện vật thể, so sánh chi tiết).
- Ghi rõ những chi tiết quá nhỏ, bị che khuất hoặc độ phân giải thấp.

---

## 5. `ocr-extract` — Trích xuất văn bản, bảng biểu, slide, biểu đồ

**Khi dùng**: Ảnh chụp tài liệu, bảng giá, hóa đơn, slide thuyết trình, bảng trắng, biểu đồ hoặc video lướt qua nhiều trang tài liệu.

**Trọng tâm cần hỏi Gemini Web**:
- Giữ nguyên cấu trúc văn bản gốc (tiêu đề, danh sách, bảng Markdown cho dữ liệu dạng bảng).
- Với biểu đồ: nêu loại biểu đồ, tên trục X/Y, đơn vị, các mốc giá trị đọc rõ được và xu hướng chính.
- Với video lướt nhiều slide/trang: ghi mốc thời gian xuất hiện của từng slide/trang.
- Đánh dấu `[Không rõ]` tại đúng vị trí ký tự/số bị mờ thay vì tự đoán.

---

## 6. Follow-up Prompt (Dùng trên cùng tab Gemini Web, không tải lại tệp)

Khi cần hỏi sâu thêm một mốc thời gian hoặc chi tiết sau lần phân tích đầu:

```text
Dựa trên chính tệp vừa phân tích ở trên (không suy đoán ngoài tệp):
Hãy tập trung sâu vào mốc/vùng: <MM:SS - MM:SS hoặc vùng ảnh>.
Trả lời đúng câu hỏi sau: <câu hỏi bổ sung của người dùng/agent>.
Trình bày ngắn gọn bằng Markdown, trích nguyên văn chữ/chi tiết quan sát được và ghi rõ nếu chi tiết đó bị mờ.
```
