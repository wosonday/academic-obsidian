---
name: zotero-cli
description: Tìm và đọc bài, kiểm metadata và citekey, quản lý collection, ghi chú, thêm nguồn và xuất danh mục bằng zotero-cli.
---
<!-- Nguồn academic/skills/zotero-cli/SKILL.md · 2026-12-19 -->

# Zotero từ dòng lệnh

Theo [quy tắc trích dẫn](../../docs/ZOTERO-CITATIONS.md), mọi trích dẫn qua `zotero-cli`, không gõ tay. Tuân thủ [ranh giới dữ liệu](../../docs/DATA-BOUNDARIES.md). Tra [bảng lệnh và cờ](reference.md) khi cần.

## Kiểm truy cập

Dùng `zotero-cli --json get recent --limit 1`. Khi `ok` là true, có thể đọc kể cả thư viện trống. Khi thất bại, dừng và kiểm cấu hình cục bộ, đường dẫn SQLite, ứng dụng Zotero, API và quyền. Không in khóa, cookie hoặc cấu hình nhạy cảm.

Với đầu ra cho mã, luôn dùng `--json`, đọc đối tượng trên stdout, kiểm `ok` trước `data`. Lỗi nằm trong `error.message`, chẩn đoán ở stderr. Tra `zotero-cli --json-schema` để xem cấu trúc. Kết quả ghi có thể là chuỗi trong `data.text`.

## Tìm khóa rồi đọc

```bash
zotero-cli --json search "<DOI hoặc tiêu đề>" --detail keys_only
zotero-cli --json get collection-items <key> --detail summary --limit 100 --offset 0
zotero-cli --json get metadata <key>
zotero-cli --json outline <key>
zotero-cli --json read <key> --find "<cụm từ>"
zotero-cli --json read <key> --start-page 3 --end-page 8
```

- Khóa mục có tám ký tự. Đọc hết các trang bằng cách tăng `--offset` theo `--limit` đến khi trang trống hoặc ngắn. Bỏ mục `deleted`. Nếu kết quả bị cắt, thu hẹp truy vấn.
- Chọn `--mode` theo nhu cầu. Dùng `items` cho tên hoặc tác giả, `tag` cho nhãn, `citekey` cho khóa BibTeX, `notes` cho ghi chú, `advanced` cho điều kiện và `semantic` cho chủ đề. Nếu thiếu chỉ mục, dùng `items` và báo lý do. Không tự di chuyển hay xây lại chỉ mục hoặc gửi nội dung sang API nhúng.
- Tìm trên thư viện đang chọn. Khi cần tra nhiều thư viện có thể dùng `--all-libraries` với SQLite, không kết hợp `--collection`.
- Dùng `get fulltext` cho văn bản ngắn. Đối với tài liệu dài, xem mục lục và chọn trang. Với công thức, hình và bảng, kiểm trực tiếp qua `read <key> --start-page 4 --format image` hoặc mở bằng `open <key> --page 4`.

## Ghi và xuất

Mặc định chỉ lập kế hoạch. Cầu Academic chỉ ghi khi có `--apply`. Các lệnh gốc dưới đây có thể ghi ngay. Kiểm quyền và phạm vi trước khi thực hiện. Ghi cục bộ cần mở Zotero, bật API và cấp quyền. Không tự xóa, gộp bản trùng hay sửa hàng loạt khi PI chưa xác nhận.

- Dùng `add doi <DOI> -c <key> --tags "paper:<slug>" --attach-mode none` để ưu tiên liên kết. Mặc định `--if-exists file` dùng lại mục và thêm collection hoặc nhãn còn thiếu. Chọn `skip` nếu phải giữ nguyên mục cũ.
- Kiểm khóa, metadata và collection sau khi ghi. Lệnh `zotero-cli export --format bibtex` hiện hỏng dù có thể trả `ok: true`. Dùng `export_bib` trong `scripts/paper_zotero.py` để lấy BibTeX theo `itemKey` qua [API cục bộ chỉ đọc](../../docs/ZOTERO-NOTEBOOK.md) của Zotero tại `127.0.0.1:23119`. Hàm giữ nguyên `refs.bib` khi có lỗi hoặc collection rỗng. Dừng khi ghi lỗi, không chèn tài liệu bằng tay.
- Workspace có quản lý nguồn dùng `paper_ws.py sources` để sinh `refs.bib`, `citekeys.json` và ghi chú `literature/`. Ở đó `export_bib` từ chối ghi. Tra citekey trong `sources/citekeys.json` hoặc bằng `zotero-cli search --mode citekey`.
- Ghi chú nhận Markdown qua `notes create --item-key <key> --text -`. Xem `notes list --raw-html` để giữ liên kết và ảnh khi cập nhật. Dùng `notes update --append` để nối cuối.

## Chú thích PDF

1. Dùng `get children` tìm khóa tệp đính kèm rồi `layout <key>` để lấy khung hình, bảng, công thức. Kiểm vùng có độ tin cậy thấp bằng mắt.
2. Lập JSONL từng dòng gồm trang, nguyên văn hoặc tọa độ, nhận xét và màu. Ví dụ `{"page":4,"text":"exact words","comment":"Kiểm lại","color":"yellow"}`. Vùng chữ nhật dùng `rect`, ghi chú điểm dùng `note`.
3. Chạy thử `annotations batch --attachment-key <key> --file plan.jsonl --dry-run`. Xem trước bằng `--render`, sửa mọi chỗ không khớp trước khi ghi.
4. Khi đã được phép, kiểm từng mục `data.results` sau khi ghi. Tránh tạo trùng bằng `--on-existing skip`. Dùng `annotations preview` và `annotations list --positions` để kiểm lại.
