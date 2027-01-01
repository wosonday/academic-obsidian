# Kiến trúc Academic

Một thư mục `.harness/` phục vụ mọi [workspace](WORKSPACE.md). `scripts/paper_paths.py` xác định gốc từ vị trí mô-đun, đổi đường dẫn Windows và WSL, tạo URI và ghi nguyên tử bằng byte với LF, không BOM. Khi có bản sao Drive dạng ` (1).` trong cùng thư mục, xử lý xung đột trước khi ghi.

`scripts/paper_front.py` đọc và cập nhật phần đầu Markdown. `scripts/lab_check.py` gọi `lab_gates.py`, `lab_html.py` và `lab_code.py`. Thư mục cha của `lab/` là gốc để kiểm tệp đầu vào. Xem [hồ sơ lab](LAB-VAULT.md).

Lint dùng `lib/harness_markdown.py` kiểm liên kết ngoại tuyến và `lab_code.py` kiểm Python. Yêu cầu Python 3.11 trở lên, chỉ thư viện chuẩn. `scripts/paper_home.py` dùng `paper_ws.py` để đọc mỗi `WORKSPACE.md` một lần, kiểm tra cùng dữ liệu và dựng bảng `HOME.md` theo hạn. `scripts/paper_nb.py` cung cấp cổng Notebook hai lớp (`nlm`). `scripts/paper_sync.py` sinh `CLAUDE.md`/`AGENTS.md` cho gốc vault và từng workspace. `scripts/paper_workflow.py` quản lý lộ trình bước (`WORKFLOW.md`), biên bản 4 chặng (`lab/steps/`) và nhật ký phiên (`lab/SESSION.md`). `scripts/paper_research.py` chạy vai `lit-researcher` (`gemini-api`) đóng mặc định cho truy vấn công khai. `scripts/paper.py` (gọi qua `bin/paper.ps1` / `bin/paper`) là CLI thống nhất.
