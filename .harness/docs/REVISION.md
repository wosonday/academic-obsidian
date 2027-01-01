# Sửa bản thảo và phản hồi phản biện

Quy trình gọn cho giai đoạn `G4` và `revision`, ưu tiên sửa cục bộ (**patch, never regenerate**) và giữ nguyên hoàn toàn dữ liệu trích dẫn do Zotero quản lý.

## 1. Nguyên tắc sửa từng đoạn

- Chỉ đề xuất chỉnh đúng phạm vi được yêu cầu; giữ nguyên cấu trúc, lập luận và văn phong ở các đoạn không liên quan.
- Mọi con số đưa vào hoặc sửa trong bản thảo phải truy được về một dòng CSV trong gói kết quả đã chọn (`selected_results`).
- Mọi trích dẫn phải đi qua Zotero; không gõ tay hoặc sửa trực tiếp danh mục tài liệu tham khảo. Xem [trích dẫn Zotero](ZOTERO-CITATIONS.md).

## 2. Quy tắc an toàn cho tệp Word (`.docx`)

1. **Sao lưu trước khi sửa:** tạo bản chụp dự phòng (`<ten>_before-<mo-ta>.docx`) trước mọi thao tác ghi.
2. **Kiểm tra khóa Word:** nếu có tệp khóa `~$*.docx` hoặc tài liệu đang mở, dừng ghi và báo PI.
3. **Dùng Track Changes:** mọi chỉnh sửa nội dung đi qua `w:ins` / `w:del` để PI duyệt từng chỗ.
4. **Bảo vệ trường tự động:** không sửa tay trường trích dẫn Zotero hoặc trường `SEQ` của chú thích hình/bảng.
5. **Chỉ chấp nhận thay đổi trên bản nộp riêng:** giữ bản có Track Changes để đối chiếu, xuất PDF kiểm dàn trang cuối sau khi cập nhật trường tham chiếu.

## 3. Ma trận phản hồi phản biện

Ghi bảng đối chiếu trong `draft/` cho từng vòng phản biện:

| Mã | Nhận xét phản biện | Vị trí sửa / diff | Bằng chứng (`exp_id` / khóa Zotero / vị trí bài gốc) | Trạng thái |
|---|---|---|---|---|
| `R1.1` | (nguyên văn) | (mục, đoạn) | (ví dụ `exp-003`, `@key`, tr. 5) | Đề xuất / PI duyệt |

- Kiểm soát cuối trước khi gửi: đối chiếu toàn bộ số liệu và khẳng định qua cổng `G4` (`paper gate gate <slug> G4`).
