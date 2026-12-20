# Ví dụ đầu ra chuẩn (Structured Markdown từ Gemini Web)

> Ví dụ minh họa cho tác vụ `ui-bug`: người dùng gửi video quay màn hình dài 00:34 báo lỗi không lưu được cài đặt trong ứng dụng web.

## 1. Tóm tắt ngắn (Executive Summary)
- **Loại nội dung**: Video quay màn hình trình duyệt (00:34, không có lời thoại).
- **Bối cảnh & chủ đề chính**: Người dùng mở trang `Settings > Profile`, đổi tên hiển thị và nhấn nút `Save Changes`, nhưng biểu mẫu báo lỗi và quay về trạng thái cũ sau khi tải lại trang.
- **Kết luận trực tiếp cho yêu cầu**: Nút `Save Changes` gửi yêu cầu nhưng trả về thông báo lỗi màu đỏ `Validation failed: phone format invalid` tại ô `Phone Number` (mặc dù người dùng không sửa ô này), khiến thay đổi ở ô `Display Name` không được lưu.

## 2. Diễn biến theo mốc thời gian (Timeline) / Bố cục trực quan

| Mốc thời gian / Vùng | Hình ảnh quan sát được | Âm thanh / Lời nói / Chữ trên màn hình | Ghi chú liên quan tác vụ |
| :--- | :--- | :--- | :--- |
| 00:00 - 00:08 | Mở trang `Settings > Profile`. Các ô `Display Name`, `Email`, `Phone Number` đã có sẵn dữ liệu. | `Display Name: Minh Nguyen`, `Phone Number: 0912 345 678` | Giá trị `Phone Number` hiện có khoảng trắng. |
| 00:09 - 00:16 | Người dùng xóa `Minh Nguyen` và gõ `Minh Studio` vào ô `Display Name`. | `Display Name: Minh Studio` | Không chạm vào ô `Phone Number`. |
| 00:17 - 00:22 | Nhấn nút xanh `Save Changes` ở góc dưới phải. Spinner quay khoảng 1 giây rồi xuất hiện toast đỏ ở góc trên phải. | Toast: `Validation failed: phone format invalid` | Lỗi xuất hiện ngay sau khi submit. |
| 00:23 - 00:34 | Người dùng nhấn F5 tải lại trang. Ô `Display Name` quay lại giá trị cũ `Minh Nguyen`. | `Display Name: Minh Nguyen` | Xác nhận dữ liệu mới không được lưu. |

## 3. Văn bản & Dữ liệu trích xuất (OCR / Transcript trọng yếu)
- URL thanh địa chỉ: `http://localhost:3000/settings/profile`
- Nút bấm: `Save Changes`
- Dữ liệu trường `Phone Number`: `0912 345 678`
- Thông báo lỗi (toast): `Validation failed: phone format invalid`

## 4. Phân tích chuyên sâu theo tác vụ
- **Bước tái hiện**:
  1. Vào `/settings/profile` khi trường `Phone Number` đang chứa khoảng trắng (`0912 345 678`).
  2. Chỉ sửa `Display Name` thành `Minh Studio`.
  3. Bấm `Save Changes`.
- **Điểm bất thường cho agent lập trình kiểm tra**:
  - Ô `Phone Number` không hiển thị viền đỏ/inline error dưới ô input, chỉ báo chung trên toast góc trên phải nên người dùng dễ bỏ sót nguyên nhân.
  - Validator phía client hoặc server có thể không strip khoảng trắng trước khi kiểm tra định dạng số điện thoại đối với dữ liệu cũ đã lưu sẵn.

## 5. Độ tin cậy & Khoảng trống thông tin (Uncertainties & Gaps)
- **Độ rõ nét / khả năng quan sát**: Cao.
- **Khoảng trống**: DevTools Network/Console không được mở trong video nên không thấy HTTP status code (400 hay 422) và payload request cụ thể.
- **Gợi ý tiếp theo**: Agent có thể kiểm tra trực tiếp schema validation của `/settings/profile` trong mã nguồn mà không cần xem lại video.
