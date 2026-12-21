---
name: nlm-cli
description: Kiểm nguồn, nạp bài đã công bố và truy vấn NotebookLM bằng nlm. Đối chiếu câu trả lời với bài gốc trong Zotero.
---
<!-- Nguồn academic/skills/nlm-cli/SKILL.md · 2026-12-19 -->

# NotebookLM qua nlm

Đọc [luật lab](../../rules/LAB-RULES.md), [ranh giới dữ liệu](../../docs/DATA-BOUNDARIES.md) và [chính sách nạp](../../docs/ZOTERO-NOTEBOOK.md). Chỉ bài đã công bố. Cấm bản thảo, kết quả, dữ liệu hạn chế và prompt chưa công bố, kể cả trong câu hỏi. Phiên đang đọc bản thảo hay ghi chú `literature/` không gọi trực tiếp dịch vụ.

## Trước khi gọi

- `lane: unpublished` là chế độ chặt nhất. Notebook chỉ nhận bài đã công bố của người khác qua danh sách tin cậy. Không bao giờ gửi nội dung của bài này, kể cả `draft/`, `lab/`, `results_bundle`, `code_repo`, `project_root`, prompt hay dữ liệu chưa công bố. Không gửi `literature/`, `sources/refs.bib`, `sources/citekeys.json` hay `sources/sources-map.json` lên Notebook, kể cả trích đoạn trong câu hỏi.
- `lane: public` nghĩa là bài của workspace đã công bố. Vẫn áp dụng cùng danh sách tin cậy.
- Nếu `lane` thiếu, sai giá trị, trùng khóa hoặc có dòng mơ hồ liên quan đến `lane`, trạng thái là `invalid`. Chặn mọi lệnh `nb` đến khi sửa metadata.
- Kiểm DOI hợp lệ hoặc nhãn `verified-public`. Chỉ PI gắn `verified-public`. Luôn chặn nhãn `unpublished`, `draft`, `private`, `confidential`, `retracted`.
- Với phiên hợp lệ, kiểm `nlm login --check` và `nlm usage --json`. Nếu hết phiên thì dừng, để PI đăng nhập lại. Không in cookie hoặc thông tin đăng nhập.
- Hiện dùng `nlm` để tạo notebook và nạp nguồn. Khi có Google MCP có thể chuyển khâu nạp sang đó. Không nạp qua cả hai trong cùng bước.

## Nạp và kiểm nguồn

Mặc định chỉ lập kế hoạch. Sau khi được phép ghi, dùng `nlm notebook create "<tiêu đề>" -j` nếu chưa có notebook. Đọc `nlm source list <id> -j`, đối chiếu DOI, URL và ID trước mỗi lần thêm. Tên nguồn có thể khác tên Zotero.

Ưu tiên `nlm source add <id> --url <url> --wait -j`. Chỉ dùng PDF bài đã công bố khi PI duyệt từng trường hợp. Lưu ID nguồn và đợi xử lý xong (Task 0 ghi nhận `status` bằng 2). Nếu hết thời gian, đối chiếu lại danh sách trước khi thử tiếp. Gặp nhiều kết quả phù hợp thì dừng báo PI. Không tự xóa nguồn.

## Hỏi và xác minh

- Dùng `nlm notebook query <id> "<câu hỏi>" -j -t 120` hoặc `nlm cross query "<câu hỏi>" --tags <tag>` khi tất cả nguồn đều đủ điều kiện. Cấm `nlm chat start`. Chặn truy vấn nếu nguồn đã nạp chuyển thành bị cấm.
- Với truy vấn dài qua MCP, dùng `notebook_query_start` rồi `notebook_query_status`. Kiểm trạng thái trước khi thử lại. Không tự nhập kết quả tìm kiếm.
- Câu trả lời chỉ là gợi ý. Mở lại bài gốc bằng [zotero-cli](../zotero-cli/SKILL.md), ghi khóa và vị trí cụ thể trước khi dùng nhận định.

## Studio và thao tác ghi

Chỉ tạo, sửa, tải sản phẩm Studio khi PI yêu cầu. Thay đổi hàng loạt và xóa cần PI xác nhận cụ thể. Dùng `--confirm` hoặc `confirm=True` khi lệnh hỗ trợ. Kiểm `studio_status` trước `download_artifact`. Tra `nlm <lệnh> --help` để xác nhận cờ. Không tự động tạo sản phẩm.
