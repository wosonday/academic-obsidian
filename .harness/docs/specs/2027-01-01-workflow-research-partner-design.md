# Thiết kế: Lộ trình Workflow, nhịp dừng 4 chặng và đối chiếu tài liệu 2 pha

Ngày: 2027-01-01. Trạng thái: **Đã chốt với PI** — triển khai 2 đợt cuốn chiếu.

## 1. Mục tiêu

Nâng cấp vault Obsidian Academic để giữ nhịp nghiên cứu chắc từng bước, không chạy một lèo qua nhiều khâu xử lý:

1. Mỗi đề tài có một bản đồ lộ trình tùy biến (`WORKFLOW.md`) gồm sơ đồ Mermaid `flowchart TD`, bảng trạng thái bước và lịch sử điều chỉnh nối đuôi.
2. Tại mỗi bước đều dừng lại để trao đổi và xác nhận với PI theo 4 chặng trước khi sang bước kế tiếp.
3. Giữ nguyên ranh giới một nguồn sự thật: `WORKFLOW.md` quản lý thứ tự vận hành; `lab/gates/` vẫn là nơi duy nhất kiểm định các cổng `G1–G5`; `stage` trong `WORKSPACE.md` không bị lệnh workflow tự sửa.
4. Bổ sung (ở Đợt 2) vai tìm nguồn công khai chuyên sâu (`lit-researcher`) chạy theo nhu cầu và quy trình đối chiếu 2 pha an toàn với NotebookLM.

## 2. Chuyển hóa từ vault Learning

| Giữ và biến đổi | Bỏ hẳn khỏi Academic |
|---|---|
| Bản đồ DAG Mermaid + trạng thái bước (`WORKFLOW.md`) | Chẩn đoán trình độ, hồ sơ hiểu sai |
| Nhật ký phiên ngắn để nối mạch (`lab/SESSION.md`) | Nhịp hỏi trắc nghiệm từng lượt |
| Hạn mức sử dụng ngày cho dịch vụ tìm nguồn (Đợt 2) | Gửi tệp workspace/project lên dịch vụ miễn phí |
| Hình giải thích trực quan (`report-html`, `visual-html`) | Bài luyện sandbox và lịch ôn lặp lại |

Nguyên tắc cốt lõi: PI là người đặt câu hỏi khoa học và ra quyết định; nhóm hỗ trợ phản biện, lập trình, kiểm chứng và trình bày bằng chứng.

## 3. Phân đợt triển khai

### Đợt 1 — Workflow Chart, nhịp 4 chặng và `lab/SESSION.md`

- **Mẫu preset** (`templates/workflow-presets.json`): 3 khung gợi ý (`modeling-hydro-climate`, `empirical-analysis`, `systematic-review`), cho phép PI cùng nhóm chỉnh sửa, thêm, bớt hoặc thay thế bước.
- **Tệp dữ liệu tại workspace / lab:**
  - `workspace/<slug>/WORKFLOW.md`: sơ đồ Mermaid `flowchart TD`, bảng bước (`step_id`, `title`, `gate`, `task_dir`, `depends_on`, `status`, `note`) và mục `Lịch sử điều chỉnh`.
  - `lab/steps/<step_id>.md` (mẫu `templates/step-note.md`): biên bản 4 chặng gồm (1) thiết kế bước & đề xuất hàm/tham số chờ PI duyệt, (2) con trỏ kết quả & cổng kiểm định, (3) ý nghĩa khoa học, biện luận diễn giải & bảng đối chiếu 2 pha, (4) quyết định PI & mảnh nháp có truy nguồn.
  - `lab/SESSION.md`: nhật ký theo phiên gắn `step_id` (tối đa 15 phiên gần nhất).
- **Máy trạng thái & bất biến:**
  - Trạng thái: `pending`, `discussing`, `coding`, `verified`, `approved`, `skipped`, `superseded`.
  - Không nhảy cóc khi phụ thuộc trong `depends_on` chưa xong (`approved` hoặc `skipped`).
  - Bước gắn cổng `G1–G4` chỉ chuyển sang `approved` khi `lab_gates` xác nhận cổng đạt; bước `G5` kiểm HTML của `task_dir` nếu đã có gói kết quả.
  - Bước đã `approved` hoặc `superseded` không bị sửa hay xóa; khi thay đổi phương pháp phải dùng `paper workflow revise --supersede` để đánh dấu `superseded`, chèn bước mới thay thế, nối lại `depends_on` và ghi lý do cùng người duyệt vào lịch sử.
- **Phối hợp viết code (hướng a):** agent đề xuất cấu trúc hàm Python API, tham số và luồng xử lý trước để PI duyệt → sau đó viết code trọn vẹn theo từng bước, chạy kiểm chứng và xuất `results/<task>/` kèm `report.html` (`report-html` / `visual-html`) để bàn luận.
- **Gộp bản thảo (`draft/`):** mỗi bước lưu mảnh nháp có gắn nguồn CSV/citekey trong `lab/steps/<step_id>.md`; sau **G3** hợp nhất khung phương pháp và diễn giải vào `draft/` (đánh dấu số chờ xác minh); sau **G4** khóa toàn bộ số liệu và khẳng định; ở **G5** rà báo cáo và hình cuối.
- **Tích hợp CLI & đồng bộ:**
  - `scripts/paper_workflow.py` nối vào `scripts/paper.py` qua `paper workflow <presets|init|show|step|set|revise>` và `paper session`.
  - `scripts/paper_sync.py` và `scripts/paper_project.py` nhúng dòng `workflow_step` hiện tại vào `CLAUDE.md`/`AGENTS.md`.
  - Chưa mở rộng `paper_home.py` ở Đợt 1 để giữ phạm vi gọn.

### Đợt 2 — Vai `lit-researcher` và đối chiếu 2 pha NotebookLM (chờ duyệt sau Đợt 1)

- Thêm vai `lit-researcher` (`gemini-api`, chạy theo nhu cầu) vào bảng vai của `rules/LAB-RULES.md`, khóa hợp đồng tương ứng trong `scripts/lint_harness.py`, và cập nhật bảng model duy nhất trong `docs/README.md` (kèm cập nhật quy tắc `PLINT001` và kiểm thử).
- Module `scripts/paper_research.py` hoạt động theo nguyên tắc đóng mặc định:
  - Mặc định chạy thử, chỉ gửi truy vấn khi PI xem và thêm `--apply`.
  - Chỉ nhận chuỗi truy vấn công khai ngắn; cấm đọc tệp, stdin hoặc clipboard; từ chối đường dẫn máy và dấu hiệu nội dung chưa công bố.
  - Ghi sổ hạn mức ngày và đúng truy vấn đã gửi vào `lab/gemini-usage.md` trước khi gọi dịch vụ.
  - Lưu ứng viên DOI/URL vào `sources/scout-<topic>.md`, không tự nạp Zotero hoặc NotebookLM.
- **Đối chiếu 2 pha:**
  - Pha 1 (NotebookLM, chỉ bài đã công bố): rút bảng chuẩn đối chiếu kèm trích dẫn và kiểm lại bài gốc trong Zotero.
  - Pha 2 (nhóm tin cậy cục bộ): đặt bảng chuẩn Pha 1 cạnh `results/<task>/data/*.csv` để PI cùng `lab-head`, `Codex` và `agy` biện luận tương đồng/khác biệt.

## 4. Ràng buộc kiểm chứng

- Python 3.11+ chỉ thư viện chuẩn; mọi thao tác ghi dùng `write_atomic` (UTF-8, LF, không BOM).
- Tuân thủ `CODE001–CODE004`, kiểm thử không dùng `try/except`.
- Không ghi tên model ngoài bảng model, không ghi đường dẫn ngoài, không dùng thuật ngữ vai trò đã ngừng.
- Mỗi đợt hoàn tất phải đạt `paper lint` (0 lỗi) và `unittest` xanh trên cả Windows và WSL.
