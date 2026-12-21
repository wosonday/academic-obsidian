# Kiến trúc Academic

Một thư mục `.harness/` phục vụ mọi [workspace](WORKSPACE.md). `scripts/paper_paths.py` xác định gốc từ vị trí mô-đun, đổi đường dẫn Windows và WSL, tạo URI và ghi nguyên tử bằng byte với LF, không BOM. Khi có bản sao Drive dạng ` (1).` trong cùng thư mục, xử lý xung đột trước khi ghi.

`scripts/paper_front.py` đọc và cập nhật phần đầu Markdown. `scripts/lab_check.py` gọi `lab_gates.py`, `lab_html.py` và `lab_code.py`. Thư mục cha của `lab/` là gốc để kiểm tệp đầu vào. Xem [hồ sơ lab](LAB-VAULT.md).

Lint dùng `lib/harness_markdown.py` kiểm liên kết ngoại tuyến và `lab_code.py` kiểm Python. Yêu cầu Python 3.11 trở lên, chỉ thư viện chuẩn. `scripts/paper_home.py` dùng `paper_ws.py` để đọc mỗi `WORKSPACE.md` một lần, kiểm tra cùng dữ liệu và dựng bảng `HOME.md` theo hạn. CLI và đồng bộ chỉ dẫn sẽ bổ sung ở Task 6.
