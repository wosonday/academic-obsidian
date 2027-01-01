# Academic

Đọc [luật phòng lab](rules/LAB-RULES.md) trước khi làm việc với một bài. Mở [mục lục và bảng model](docs/README.md) để chọn tài liệu theo nhiệm vụ.

1. Xác định [workspace](docs/WORKSPACE.md) và thư mục dự án chứa `lab/`. Đọc `HANDOFF.md` và các quyết định PI đã duyệt.
2. Kiểm [phạm vi dữ liệu](docs/DATA-BOUNDARIES.md) trước khi dùng [Zotero hoặc Notebook](docs/ZOTERO-NOTEBOOK.md).
3. Chọn [cổng](docs/GATES.md), chuẩn bị [báo cáo HTML](docs/HTML-REPORT.md) rồi bàn giao cho PI.

Từ thư mục này, chạy `python3 -B scripts/lint_harness.py` và `python3 -B -m unittest discover -s tests` để kiểm khung. Trên Windows, dùng `python` hoặc `py -3` thay cho `python3`. Dùng CLI thống nhất qua `bin/paper.ps1` (Windows), `bin/paper` (WSL) hoặc `scripts/paper.py`.
