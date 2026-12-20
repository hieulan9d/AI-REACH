# Output Format Guide: Structured Markdown vs. JSON

## Recommendation Summary

- **Default format**: **Structured Markdown** (Markdown chuẩn hóa theo bộ mục cố định).
- **Optional format**: **JSON** (`--format json`) hoặc **Hybrid** (`--format hybrid`: Structured Markdown + khối JSON gọn ở cuối) khi kết quả cần đưa thẳng vào script/code/pipeline tự động.

## Comparison: Structured Markdown vs. JSON (for Gemini Web -> Agent)

| Tiêu chí | Structured Markdown (Mặc định) | Pure JSON | Hybrid (Markdown + JSON gọn) |
| :--- | :--- | :--- | :--- |
| **Độ ổn định khi lấy từ Gemini Web** | **Rất cao** — Gemini Web sinh Markdown tự nhiên, copy/scrape ít vỡ cấu trúc | **Trung bình/Thấp** — dễ bị bọc thêm lời dẫn, lỗi escape dấu ngoặc kép/tiếng Việt, hoặc đứt giữa chừng làm hỏng toàn bộ JSON | **Cao** — phần đọc hiểu vẫn nguyên vẹn kể cả nếu khối JSON cuối cần sửa nhẹ |
| **Khả năng chịu cắt ngắn (truncation)** | **Tốt** — thiếu đoạn cuối vẫn dùng được toàn bộ phần trước và dễ yêu cầu tiếp tục từ mốc `MM:SS` | **Kém** — thiếu 1 dấu `}` là không `json.loads()` được | **Tốt** — đọc phần Markdown trước, tách JSON sau |
| **Tiết kiệm quota cho agent chính** | **Tốt nhất** — ít token hơn JSON ~20–35% (không lặp tên key ở từng dòng timeline) | **Tốn hơn** — nhiều ký tự cú pháp và tên trường lặp lại | **Trung bình** — tốn hơn Markdown thuần do lặp dữ liệu ở khối JSON |
| **Đọc hiểu cho cả Người dùng & Agent** | **Tối ưu cho cả hai** — người dùng đọc ngay bảng mốc thời gian, agent đọc heading cố định cực tốt | **Tốt cho code, khó đọc cho người** | **Tốt cho cả hai** khi cần tích hợp tool |
| **Đưa thẳng vào script tự động (FFmpeg, parser, QA tracker)** | Cần parse regex nhẹ | **Tối ưu** — truy cập thẳng key/array | **Tối ưu** cho phần dữ liệu máy cần |

## When to Choose Each Format

1. **Use `markdown` (Default)** for 85%+ tasks:
   - Tóm tắt video, review dựng phim, góp ý UI/UX, tái hiện lỗi từ screen recording, phân tích ảnh thiết kế, hiểu nội dung cuộc họp/hướng dẫn.
2. **Use `json`** when:
   - Kết quả sẽ được nạp trực tiếp vào script/công cụ tự động (ví dụ: cắt đoạn video theo `start`/`end`, tạo marker/subtitles, xuất danh sách bug vào tracker, đối chiếu bảng số liệu).
3. **Use `hybrid`** when:
   - Vừa muốn người dùng đọc bản phân tích trực quan ngay, vừa cần 1 khối JSON tối giản ở cuối cho agent chạy lệnh tiếp theo (chỉ chứa `segments`, `issues`, hoặc `extracted_items`, không lặp lại toàn văn mô tả).

---

## Standard Schema 1: Structured Markdown (`markdown`)

Mọi phản hồi mặc định từ Gemini Web cần bám đúng các mục H2 sau (có thể tùy biến mục chi tiết theo tác vụ, nhưng giữ nguyên khung chuẩn để agent và script dễ kiểm tra):

```markdown
## 1. Tóm tắt ngắn (Executive Summary)
- Loại nội dung: <Video / Ảnh / Quay màn hình / Slide...>
- Bối cảnh & chủ đề chính: <2-4 câu ngắn gọn>
- Kết luận trực tiếp cho yêu cầu: <Trả lời thẳng câu hỏi/tác vụ của người dùng>

## 2. Diễn biến theo mốc thời gian (Timeline) / Bố cục trực quan
> Với video: dùng bảng mốc thời gian `MM:SS - MM:SS`. Với ảnh: liệt kê theo vùng (Trên / Giữa / Dưới / Trái / Phải).

| Mốc thời gian / Vùng | Hình ảnh quan sát được | Âm thanh / Lời nói / Chữ trên màn hình | Ghi chú liên quan tác vụ |
| :--- | :--- | :--- | :--- |
| 00:00 - 00:12 | ... | ... | ... |

## 3. Văn bản & Dữ liệu trích xuất (OCR / Transcript trọng yếu)
- Ghi nguyên văn các chữ, thông báo lỗi, nút bấm, tiêu đề, số liệu quan trọng nhìn thấy hoặc nghe thấy.
- Nếu không có văn bản đáng chú ý, ghi: `Không có văn bản trọng yếu.`

## 4. Phân tích chuyên sâu theo tác vụ
- Các phát hiện chính, lỗi phát hiện được, bước tái hiện, nhận xét kỹ thuật hoặc danh sách đề xuất cụ thể cho tác vụ người dùng yêu cầu.

## 5. Độ tin cậy & Khoảng trống thông tin (Uncertainties & Gaps)
- Độ rõ nét / khả năng quan sát: <Cao / Trung bình / Thấp>
- Những chi tiết mờ, bị cắt, quá nhanh, không nghe rõ hoặc không đủ bằng chứng (ghi rõ mốc thời gian/vùng nếu có).
- Câu hỏi/gợi ý zoom-in tiếp theo (nếu cần).
```

---

## Standard Schema 2: Strict JSON (`json`)

Chỉ sử dụng khi tác vụ yêu cầu xuất dữ liệu máy đọc được. Yêu cầu Gemini Web trả về **duy nhất 1 khối code fence `json` hợp lệ**, không có text thừa bên ngoài:

```json
{
  "media_type": "video | image",
  "summary": "Tóm tắt ngắn gọn 2-4 câu",
  "task_answer": "Kết luận trực tiếp cho mục tiêu người dùng",
  "timeline_or_regions": [
    {
      "range_or_region": "00:00-00:12 hoặc Top-Left",
      "visual": "Mô tả hình ảnh thấy rõ",
      "audio_or_speech": "Lời nói/âm thanh nếu là video, ngược lại null",
      "on_screen_text": ["Chữ hiển thị nguyên văn"],
      "task_relevance": "Ý nghĩa đối với tác vụ"
    }
  ],
  "key_findings": [
    {
      "category": "bug | edit_note | insight | data | object",
      "timestamp_or_region": "00:15",
      "severity": "high | medium | low | info",
      "detail": "Mô tả cụ thể",
      "evidence": "Bằng chứng quan sát trực tiếp"
    }
  ],
  "extracted_text": ["Các đoạn OCR / thông báo lỗi / số liệu nguyên văn"],
  "uncertainties_and_gaps": ["Chi tiết mờ, không rõ hoặc không có bằng chứng"],
  "confidence": "high | medium | low"
}
```
