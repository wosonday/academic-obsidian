<!-- Nguồn academic/docs/ZOTERO-CITATIONS.md · 2026-12-19 -->
# Trích dẫn qua Zotero

Mọi trích dẫn qua [zotero-cli](../skills/zotero-cli/SKILL.md), không gõ tay. Dùng `--json` khi đọc bằng mã.

<!-- harness:citation-policy:start -->
| Quy tắc | Công cụ | Áp dụng |
|---|---|---|
| `citation-source` | `zotero` | Mỗi bài trích có mục trong collection dự án |
| `new-source-intake` | `zotero-cli-add` | Thêm theo DOI, URL hoặc ISBN trước khi trích |
| `bibliography` | `zotero-cli-export` | Sinh danh mục theo kiểu CSL của tạp chí. Riêng BibTeX dùng API cục bộ qua `export_bib` |
| `cite-check` | `zotero-keys` | Đối chiếu từng khóa với collection và vị trí trong bài gốc |
| `manual-reference-entry` | `forbidden` | Cấm gõ tay hoặc dán trích dẫn từ web và AI |
<!-- harness:citation-policy:end -->

## Trước khi phản biện

1. Kiểm truy cập và tìm theo DOI để tránh trùng. Nếu thiếu, lên kế hoạch thêm bằng `zotero-cli add doi <DOI> -c <collection> --attach-mode none`. Cần Zotero đang chạy, bật API cục bộ và quyền ghi. Ghi lỗi thì dừng.
2. Đọc `get metadata` để kiểm tác giả, năm, tạp chí, DOI và phiên bản. Đối chiếu tình trạng rút bài với nhà xuất bản. Đánh dấu `retracted` và loại bài đã rút khỏi bản thảo. Mục thiếu DOI cần kiểm tay, nhãn `verified-metadata` không thay thế xác nhận công bố của PI.
3. Kiểm từng citekey qua `zotero-cli --json search --mode citekey <key>`, xác nhận thành viên collection và đọc bản gốc bằng `zotero-cli read`. Ghi khóa và vị trí cụ thể trong `claims.csv` tại [G4](GATES.md).
4. Trích trong Markdown bằng citekey. Lệnh `zotero-cli export --format bibtex` hiện hỏng, có thể trả `ok: true` kèm thông báo lỗi. Sau mỗi thay đổi, sinh lại `sources/refs.bib` bằng `export_bib` trong `scripts/paper_zotero.py` qua API cục bộ chỉ đọc của Zotero. Không sửa tay. Kiểm riêng [điều kiện nạp Notebook](ZOTERO-NOTEBOOK.md).
5. Workspace có quản lý nguồn dùng `paper_ws.py sources` thay cho `export_bib`. Tra citekey trong `sources/citekeys.json` hoặc bằng `zotero-cli search --mode citekey`. Xem [Nguồn và ghi chú bài báo](WORKSPACE.md#nguồn-và-ghi-chú-bài-báo).
