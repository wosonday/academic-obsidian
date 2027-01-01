# Từ Zotero đến Notebook

<!-- harness:notebook:start -->
| Quy tắc | Giá trị | Áp dụng |
|---|---|---|
| `ingestion` | `nlm` | Hiện nạp bằng [nlm](../skills/nlm-cli/SKILL.md) |
| `when-available` | `google-mcp` | Chuyển sang Google MCP khi có, chỉ dùng một kênh nạp |
| `sources` | `published-only` | Chỉ bài đã công bố, ưu tiên DOI hoặc URL. PDF cần PI duyệt từng lần. |
| `unpublished` | `forbidden` | Chặn cả tệp lẫn câu hỏi chứa nội dung chưa công bố |
| `free-tier-unpublished` | `forbidden` | Cấm gửi nội dung chưa công bố qua gemini-api Free Tier |
<!-- harness:notebook:end -->

Trong bảng trên, `unpublished` chỉ nội dung chưa công bố. Quyền dùng Notebook phụ thuộc vào trạng thái `lane` của workspace.

- `lane: unpublished` là chế độ chặt nhất. Notebook chỉ nhận bài đã công bố của người khác qua danh sách tin cậy. Không bao giờ gửi nội dung của bài này, kể cả `draft/`, `lab/`, `results_bundle`, `code_repo`, `project_root`, prompt hay dữ liệu chưa công bố. Không gửi `literature/`, `sources/refs.bib`, `sources/citekeys.json` hay `sources/sources-map.json` lên Notebook, kể cả trích đoạn trong câu hỏi.
- `lane: public` nghĩa là bài của workspace đã công bố. Vẫn áp dụng cùng danh sách tin cậy.
- Nếu `lane` thiếu, sai giá trị, trùng khóa hoặc có dòng mơ hồ liên quan đến `lane`, trạng thái là `invalid`. Chặn mọi lệnh `nb` đến khi sửa metadata.

Phiên đọc bản thảo hay ghi chú `literature/` không gọi trực tiếp Notebook. Chặn các đường dẫn thuộc `draft/`, `lab/`, `literature/`, `results_bundle`, `code_repo` và `project_root`, cùng `sources/refs.bib`, `sources/citekeys.json` và `sources/sources-map.json`. Kiểm [phân loại dữ liệu](DATA-BOUNDARIES.md) trước khi gọi dịch vụ. Nguồn cần DOI hợp lệ hoặc nhãn `verified-public` do PI gắn. Các nhãn `unpublished`, `draft`, `private`, `confidential`, `retracted` luôn chặn. Nguồn đã nạp mà bị chặn thì dừng truy vấn, báo PI.

Khung dự kiến mặc định chạy thử, chỉ ghi khi có `--apply`. Đối chiếu URL và ID trước khi nạp lại sau timeout. Không tự xóa nguồn. Xác minh mọi nhận định qua [bài gốc trong Zotero](ZOTERO-CITATIONS.md).

Cổng Notebook, ánh xạ và kiểm sai lệch nằm trong `scripts/paper_nb.py`.

- Danh sách nguồn tin cậy loại mục đã xóa, nhãn lạ và preprint chưa được PI gắn `verified-public` cho đúng mục.
- Cầu `nlm` chỉ cho phép `login --check`, `notebook create`, `source add --url`, `source list` và `notebook query`.
- Mỗi `query` luôn gọi `nlm source list` trước `nlm notebook query`.

## Cầu Zotero (`paper_zotero.py`)

Mô-đun `scripts/paper_zotero.py` gọi `zotero-cli --json` qua hàm `run` tiêm được (mặc định `default_run`) và API cục bộ chỉ-đọc qua `fetch` (mặc định `default_fetch`), cung cấp: `parse_item`, `normalize_tag`, `has_unusual_tag`, `normalize_doi`, `is_preprint`, `list_items` (đọc hết mọi trang — mỗi trang tối đa 100 mục thô — tới khi trang trống, chặn lặp vô hạn, gộp mục trùng khóa theo hợp `tags` và OR `deleted`, rồi bỏ mục đã xóa), `find_collection`, `create_collection`, `add_doi`, `export_bib` (ghi nguyên tử LF, không BOM qua `write_atomic`, trả số mục), `meta_hash` (SHA-256 trên `doi`, `title`, `date`, `url` chuẩn hóa NFC, cắt khoảng trắng, DOI chữ thường; không gộp `tags`/`key` vì `tags` được kiểm tra lại ở mọi lượt qua `block_reason` ở Task 5) và `citecheck` (đối chiếu cột `zotero_key` của `claims.csv` với collection).

- **Xuất BibTeX qua API cục bộ chỉ-đọc:** Lệnh `zotero-cli --json export --format bibtex` hiện hỏng, nên `export_bib` lấy danh sách mục qua `list_items` rồi gọi chỉ-đọc `GET http://127.0.0.1:23119/api/users/0/items?format=bibtex&itemKey=...` (header `Zotero-Allowed-Request: 1`) theo từng lô tối đa 50 khóa, đối chiếu số khối `@type{` đúng bằng số khóa và kiểm kết thúc `}` trước khi ghi nguyên tử; collection rỗng hoặc bất kỳ lỗi nào đều không động tới `refs.bib` hiện có.
- **Cạm bẫy DOI không tồn tại và `add_doi`:** DOI không tìm thấy trên CrossRef vẫn trả `ok: true` và mã thoát 0 kèm `data.text` dạng `DOI not found on CrossRef: ...`. `add_doi` chuẩn hóa DOI qua `normalize_doi`, luôn truyền `--attach-mode none` và `--if-exists skip`, chỉ thành công khi `data.text` bắt đầu bằng `Successfully added` hoặc `Already in library`, tách dòng `Item key` neo đầu/cuối dòng (lấy khớp cuối), và xác minh lại mục thuộc đúng collection đích (nếu DOI đã có ở collection khác và `--if-exists skip` giữ nguyên thì báo lỗi để PI xử lý, không tự đổi collection).
- **Tag chuẩn hóa fail-closed và `has_unusual_tag`:** `normalize_tag` áp dụng NFKC, bỏ ký tự định dạng/vô hình (`Cf`, `\u200b-\u200f`, `\u2060`, `\ufeff`, `\u00ad`), `casefold` và gộp khoảng trắng; `parse_item` đọc tag ở mọi tầng (`item`, `item["data"]`, `raw`, `raw["data"]`) và báo `ZoteroError` ngay khi gặp cấu trúc tag không nhận ra thay vì bỏ qua âm thầm. `has_unusual_tag` phát hiện tag còn ký tự ngoài ASCII in được (ví dụ homoglyph Cyrillic như `drаft`) để Task 5 coi mục là `BLOCKED`.
- **Preprint (`is_preprint`):** `Item` lưu `item_type` (từ `itemType`), và `is_preprint` nhận diện `itemType == "preprint"`, các tiền tố DOI kho preprint (`10.1101/`, `10.48550/`, `10.31223/`, `10.31234/`, `10.31219/`, `10.21203/`, `10.2139/`, `10.20944/`) cùng bài thảo luận Copernicus (`10.5194/<tạp-chí>-<4 số>-<số>`). Việc chặn preprint khi nạp Notebook thuộc cổng kiểm ở Task 5 (`paper_nb.py`), không chặn ở `paper_zotero.py`.
- **Giới hạn tạo collection và chạy thử:** `create_collection` bắt buộc truyền từ khóa `allowed_names` (danh sách tên được PI cho phép) và gọi `find_collection` trước — nếu tên đã tồn tại sẽ trả khóa có sẵn thay vì tạo collection trùng. Gọi trực tiếp hàm Python trong `paper_zotero.py` sẽ ghi ngay; cơ chế mặc định `--dry-run` (chỉ ghi khi có `--apply`) đặt ở tầng CLI (Task 6).
- **Lỗi Zotero chưa mở hoặc quyền ghi:** Khi Zotero chưa chạy hoặc lỗi kết nối, mở Zotero và bật API cục bộ trong `Settings -> Advanced`. Khi gặp lỗi chế độ chỉ đọc (`local-only mode`) hoặc không ghi được, mở Zotero, chạy `zotero-mcp authorize-local`, chọn `"Always Allow"`, rồi kiểm tra lại trạng thái bằng `zotero-mcp authorize-local --status`. Mọi thông điệp `ZoteroError` đều đi qua bộ lọc che khóa API/token (`_redact`) trước khi hiển thị.

## Đối chiếu kết quả 2 pha (giữ cứng ranh giới `unpublished`)

Không gửi số liệu, bảng CSV, tóm tắt kết quả hay câu hỏi chứa kết quả chưa công bố lên NotebookLM hoặc `gemini-api`. Thay vào đó, áp dụng quy trình 2 pha:

1. **Pha 1 — Truy xuất chuẩn công khai (NotebookLM):** dùng `paper nb query` với câu hỏi công khai/tổng quát để rút *bảng chuẩn đối chiếu* từ các bài đã công bố (khoảng giá trị chỉ số, tham số mô hình, xu hướng, cơ chế giải thích kèm vị trí trích dẫn). Mọi nhận định phải đối chiếu lại bài gốc trong Zotero trước khi trích dẫn.
2. **Pha 2 — Đối chiếu cục bộ (nhóm tin cậy):** đặt bảng chuẩn Pha 1 cạnh `results/<task>/data/*.csv` để PI cùng `lab-head`, `Codex` và `agy` trực tiếp so sánh, biện luận nguyên nhân tương đồng/khác biệt và ghi vào `lab/steps/<step_id>.md`, `report.html` và mảnh nháp cho `draft/`.
