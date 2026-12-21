# Quy tắc của bài {{slug}}

## Bản thảo và hồ sơ lab

Đặt bản thảo trong `draft/`. Đọc `project_root` trong [WORKSPACE.md](WORKSPACE.md) để tìm `lab/` tại dự án. Nếu không khai báo trường này, dùng `lab/` ngay trong workspace.

## Quyền dùng Notebook

Đọc `lane` trong `WORKSPACE.md` trước mỗi lệnh Notebook.

- `lane: unpublished` là chế độ chặt nhất. Notebook chỉ nhận bài đã công bố của người khác qua danh sách tin cậy. Không bao giờ gửi nội dung của bài này, kể cả `draft/`, `lab/`, `results_bundle`, `code_repo`, `project_root`, prompt hay dữ liệu chưa công bố. Không gửi `literature/`, `sources/refs.bib`, `sources/citekeys.json` hay `sources/sources-map.json` lên Notebook, kể cả trích đoạn trong câu hỏi.
- `lane: public` nghĩa là bài của workspace đã công bố. Vẫn áp dụng cùng danh sách tin cậy.
- Nếu `lane` thiếu, sai giá trị, trùng khóa hoặc có dòng mơ hồ liên quan đến `lane`, trạng thái là `invalid`. Chặn mọi lệnh `nb` đến khi sửa metadata.
- Cả hai chế độ đều yêu cầu DOI hợp lệ hoặc nhãn `verified-public` do PI gắn và không có nhãn cấm. Ưu tiên liên kết DOI/URL. PDF bài đã công bố cần PI duyệt từng lần.
- Loại nguồn có nhãn `unpublished`, `draft`, `private`, `confidential` hoặc `retracted`. Nếu nguồn đã nạp bị chặn, dừng truy vấn và báo PI.
- Không gửi bản thảo, hồ sơ lab, mã dự án, dữ liệu hạn chế, kết quả hoặc câu hỏi chứa nội dung chưa công bố. Không gọi Notebook trong phiên đọc bản thảo hay ghi chú `literature/`.

## Trích dẫn

Dùng `zotero-cli` để kiểm tra nguồn trong collection của bài. Đối chiếu từng citekey và vị trí trích dẫn với bản gốc. Dùng citekey trong bản thảo. Lệnh `zotero-cli export --format bibtex` hiện hỏng. Tạo `sources/refs.bib` bằng `export_bib` trong `scripts/paper_zotero.py` qua API cục bộ chỉ đọc của Zotero. Không nhập tài liệu tham khảo bằng tay. Khi bài đã có `zotero_collection` và Better BibTeX, chạy `paper_ws.py sources {{slug}} --apply` để sinh `refs.bib`, `citekeys.json` và ghi chú đọc trong `literature/`.
