# Lộ trình bước (`WORKFLOW.md`) và nhịp dừng 4 chặng

Tệp `workspace/<slug>/WORKFLOW.md` giúp PI và nhóm theo dõi thứ tự công việc của từng đề tài bằng sơ đồ Mermaid `flowchart TD`, bảng trạng thái bước và lịch sử điều chỉnh.

## 1. Ranh giới với `G1–G5` và `WORKSPACE.md`

- `WORKFLOW.md` chỉ quản lý **các bước vận hành tùy biến** của đề tài.
- `lab/gates/` vẫn là **nguồn chuẩn duy nhất** cho kiểm định các cổng `G1–G5`.
- Lệnh `paper workflow` **không tự sửa `stage`** trong `WORKSPACE.md`.
- Nếu bước có khai báo cổng `G1–G4`, lệnh `paper workflow set <slug> <step_id> --status approved` sẽ kiểm cổng bằng `lab_gates.check_gate` và `lab_gates.gate_passed` trước khi cho phép duyệt. Với `G5`, lệnh kiểm `report.html` của `task_dir` nếu đã có gói kết quả.

## 2. Ba preset khung gợi ý

Danh sách nằm ở `templates/workflow-presets.json`. Preset chỉ là điểm xuất phát — PI cùng nhóm có thể sửa tự do qua `paper workflow revise`.

- `modeling-hydro-climate`: thiết kế → chuẩn tài liệu → QA dữ liệu → hiệu chỉnh sai số → hiệu chỉnh mô hình → chạy kịch bản → diễn giải/đối chiếu → kiểm G4 → gói báo cáo G5.
- `empirical-analysis`: thiết kế → chuẩn tài liệu → QA dữ liệu → phân tích thống kê → kiểm định độ nhạy → diễn giải/đối chiếu → kiểm G4 → gói báo cáo G5.
- `systematic-review`: phạm vi/giao thức → tìm và sàng lọc → trích xuất bằng chứng → tổng hợp/phản biện → kiểm trích dẫn G4 → gói báo cáo G5.

## 3. Trạng thái và quy tắc bất biến

| Trạng thái | Ý nghĩa |
|---|---|
| `pending` | Chưa bắt đầu |
| `discussing` | Đang bàn thiết kế, ý nghĩa hoặc câu hỏi mở với PI |
| `coding` | Đang viết code / chạy mô hình sau khi PI duyệt đề xuất hàm và tham số |
| `verified` | Đã chạy kiểm chứng và xuất gói `results/<task>/`, chờ PI thảo luận và duyệt |
| `approved` | PI đã duyệt tường minh kèm ghi chú và thời điểm (**không sửa/xóa**) |
| `skipped` | Bỏ qua có chủ đích kèm lý do (**bắt buộc `--note`**) |
| `superseded` | Bước cũ đã bị thay thế bởi bước mới qua `revise --supersede` (**không sửa/xóa**) |

- Không cho chuyển sang `coding`, `verified` hoặc `approved` khi còn phụ thuộc trong `depends_on` chưa ở trạng thái `approved` hoặc `skipped`.
- `approved` bắt buộc có `--approved-by` và `--note`.
- `revise` bắt buộc có `--reason` và `--approved-by`, kiểm đồ thị DAG không có chu trình, từ chối sửa hoặc xóa bước đã `approved` hoặc `superseded`, và nối thêm dòng lịch sử vào cuối `WORKFLOW.md`.
- Khi cần thay đổi phương pháp ở một bước đã `approved`, dùng `--supersede OLD_ID=JSON` để đánh dấu bước cũ là `superseded`, chèn bước mới ngay sau và tự nối lại `depends_on` của các bước phía sau.

## 4. Nhịp 4 chặng và nơi lưu trữ

Mỗi bước mở một biên bản `lab/steps/<step_id>.md` từ `templates/step-note.md` bằng `paper workflow step <slug> <step_id>` (chỉ tạo khi chưa có, không ghi đè):

1. **Thiết kế bước & đề xuất code/tham số:** trình cấu trúc hàm Python API, tham số thực chạy và tiêu chí kiểm chứng để PI duyệt trước khi viết code.
2. **Con trỏ kết quả & cổng kiểm định:** dẫn liên kết tới `results/<task>/` và `lab/gates/<id>/`, không chép lặp biên bản cổng.
3. **Ý nghĩa khoa học, biện luận diễn giải & đối chiếu 2 pha:** trình bày ý nghĩa vật lý/khoa học, độ bất định, bất đồng và bảng đối chiếu tách riêng Pha 1 (công khai từ NotebookLM/Zotero) và Pha 2 (cục bộ trên số liệu nội bộ).
4. **Quyết định PI & mảnh nháp có truy nguồn:** ghi quyết định và đoạn nháp ngắn có gắn CSV/citekey (`chờ xác minh G4` nếu chưa qua G4). Ghép khung phương pháp/diễn giải vào `draft/` sau **G3**, khóa số liệu sau **G4** và rà báo cáo/hình cuối ở **G5**.

Giữa các buổi làm việc, ghi nối mạch vào `lab/SESSION.md` bằng `paper session` (tối đa 15 phiên gần nhất).

## 5. Lệnh CLI

```text
paper workflow presets
paper workflow init <slug> [--preset NAME] [--force]
paper workflow show <slug>
paper workflow step <slug> <step_id>
paper workflow set <slug> <step_id> --status STATUS [--note TEXT] [--approved-by NAME]
paper workflow revise <slug> --reason TEXT --approved-by NAME [--add JSON] [--update JSON] [--remove ID] [--supersede OLD=JSON]
paper session <slug> --step ID --covered TEXT --next TEXT [--decisions TEXT] [--open TEXT]
```
