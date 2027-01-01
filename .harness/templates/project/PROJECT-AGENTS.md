# Cầu nối Project — {{slug}}

Project này là nơi chạy mã, dữ liệu và xuất gói kết quả. Toàn bộ hồ sơ nghiên cứu, quyết định, cổng G1–G5 và bản thảo nằm tại vault Obsidian:

- **Workspace:** `{{workspace_path}}`
- **Hồ sơ lab:** `{{lab_path}}`
- **Sổ thí nghiệm:** `docs/EXPERIMENTS.md`
- **Ranh giới dữ liệu:** `docs/DATA.md`
- **Bước workflow hiện tại:** {{workflow_step}}

## Quy tắc code và thí nghiệm

1. Viết code đơn giản, cụ thể, mỗi hàm một việc; không lớp trừu tượng hay cơ chế phụ thừa. Ở khâu sơ chế/điền khuyết, chỉ match theo metadata, xử lý/điền ngày trống, ghi **trace log** CSV gọn và xuất CSV — không tự thêm QA hash (SHA-256 từng tệp) hay mô-đun/manifest thừa.
2. `try/except` chỉ ở ranh giới `io`, `orchestration`, `process`, `ui`, có nhãn `# boundary: <tên>` ngay trên dòng `try:`; logic tính toán để lỗi nổ sớm; test không dùng `try/except`.
3. Mỗi tác vụ xuất một gói kết quả theo tên chuẩn, đơn giản trùng thư mục bước (`results/<task>/`, ví dụ `results/download_gcm/`, `results/bias_correct/`, `results/run_swat/`) gồm `manifest.json` (khóa tham số **thực chạy**, lệnh chạy, git SHA, nguồn dữ liệu), `data/*.csv` và `report.html`. Không gắn hậu tố ngày vào tên thư mục `results/` đang chạy.
4. Trong giai đoạn `explore`, giữ 1 gói đang dùng cho mỗi tác vụ (cập nhật `manifest.json` và ghi thay đổi tham số vào `docs/EXPERIMENTS.md`; bản lưu cũ nếu cần thì cất vào `results/_archive/` để không bị kiểm lại). Khi đánh dấu `selected`, khóa gói kết quả, không ghi đè.
5. Không đưa dữ liệu `restricted` hoặc kết quả `unpublished` lên Notebook hay kho Git công khai.
6. Đặt tên thư mục mã tường minh theo từng bước công việc (ví dụ `download_gcm/`, `bias_correct/`, `run_swat/`, `analysis/`), không gom chung vào tên mơ hồ.
7. Ưu tiên gọi trực tiếp **Python API** của thư viện đã cài cùng môi trường; chỉ dùng CLI/`subprocess` khi buộc phải tách môi trường Python khác phiên bản.
8. **Làm từng bước, không làm một lèo:** hoàn tất 1 bước → kiểm chứng và xuất kết quả để PI duyệt trước khi sang bước kế tiếp. Khi bước cần báo cáo HTML, **luôn dùng trực tiếp skill `report-html`** (`report.py new/build/check`, dùng `visual-html` khi minh họa cơ chế); không tự viết file/script phụ hay HTML/SVG thừa và không dựng gói HTML cho khâu sơ chế đơn giản nếu PI chưa yêu cầu.
9. **Vệ sinh đầu ra hai mức (`RES001`–`RES006`):** Mức A (`results/<task>/` hoặc chạy UI/CLI) giữ `manifest.json` hợp lệ, không file tạm/mồ côi; Mức B (Python API dữ liệu điểm trong `data/processed/` & `data/raw/`) chỉ xuất CSV theo trạm, cấm `.nc` trùng lặp, `adj.nc`, `evaluation.csv`, `change_signal.csv`, lặp `hist_eval` ở kịch bản tương lai, và `configs/generated/`.

## Kiểm tra trước khi bàn giao

1. `python -B scripts/check_project.py` (code lint `CODE001–CODE004` + result hygiene `RES001–RES006` + unit test + `results/` HTML)
2. `paper gate check {{slug}}`
