# Thiết kế quy tắc vệ sinh đầu ra & bộ mã lint kết quả (`RES001`–`RES006`)

- **Trạng thái:** Bản nháp chờ người dùng rà soát & điều chỉnh (`draft`)
- **Ngày:** 2026-12-31
- **Phạm vi kho mã:** `.harness` (harness dùng chung)
- **Tài liệu liên quan:** `2026-12-31-bcflow-output-controls-design.md` (repo `bcflow`) và `2026-12-31-bias-output-hygiene-design.md` (dự án `2025_DEGREES`).

---

## 1. Nguyên tắc đầu ra hai mức (Zero Junk Output)

Mọi quy tắc viết cho dự án nghiên cứu phải được kiểm chứng bằng lint tất định (chạy qua `lab_check.py` và `scripts/check_project.py`).

1. **Mức A — Gói báo cáo `results/<task>/` hoặc chạy qua Streamlit/CLI:**
   - Giữ `manifest.json` (khóa tham số thực chạy, lệnh chạy, danh sách file), `data/*.csv`, và `report.html` tự chứa.
   - Chỉ giữ các artifact cần thiết; không để sót file mồ côi hoặc file tạm.
2. **Mức B — Xử lý dữ liệu điểm/trạm qua Python API (`data/processed/`):**
   - Chỉ xuất file CSV theo điểm/trạm cần dùng cho bước kế tiếp.
   - Cấm sinh kèm file NetCDF trùng nội dung, file chẩn đoán phụ, hoặc thư mục config nhân bản (`configs/generated/`).

---

## 2. Đặc tả bộ mã lint `RES001`–`RES006`

| Mã | Mức đề xuất | Phạm vi quét | Điều kiện kích hoạt lỗi | Ngoại lệ hợp lệ | Cách khắc phục |
|---|---|---|---|---|---|
| `RES001` | `ERROR` | `results/<task>/manifest.json` (bỏ qua thư mục bắt đầu bằng `_` hoặc `.`) | Thiếu `manifest.json`, lỗi đọc/parse JSON, không phải JSON object, hoặc thiếu một trong các khóa bắt buộc (`params`, `command`, `files`, `report_inputs`, và `exp_id` hoặc `bundle_id`) | Không có | Tạo/cập nhật `manifest.json` đầy đủ khóa bắt buộc |
| `RES002` | `ERROR` | Đường dẫn khai báo trong `files` và `report_inputs` (hỗ trợ cả `list[str]` và `dict[str, str]`) | Đường dẫn tuyệt đối, chứa `..` thoát khỏi thư mục gói, hoặc file không tồn tại thực trên đĩa | Không có | Sửa lại đường dẫn tương đối hợp lệ trong gói hoặc xóa mục khai báo cũ |
| `RES003` | `ERROR` | `results/` (bỏ qua `_archive`, `_*`, `.*`) và `data/processed/` | File tạm rác khớp `*.tmp`, `*.bak`, `*.orig`, `~$*`, `.bcflow-writing`, hoặc thư mục sót dạng `^run_\d{8}_\d{6}(_\d+)?$` | `results/_archive/` | Xóa file/thư mục tạm còn sót; dùng layout phẳng hoặc API Mức B |
| `RES004` | `ERROR` | `results/<task>/data/` | Tồn tại file trong `data/` nhưng không được khai báo trong `files` hoặc `report_inputs` của `results/<task>/manifest.json` | Thư mục rỗng | Khai báo file vào `manifest.json` hoặc xóa file mồ côi |
| `RES005` | `ERROR` | `data/processed/` | Chế độ dữ liệu điểm phát hiện rác bias correction: (1) cùng thư mục có cả `<stem>.csv` và `<stem>.nc`; (2) xuất hiện `adj.nc`, `evaluation.csv`, hoặc `change_signal.csv`; (3) `hist_eval.csv` hoặc `hist_eval.nc` nằm dưới thư mục kịch bản tương lai khác `historical` (ví dụ `ssp126`, `ssp245`, `ssp370`, `ssp585`, `G6sulfur`) | Dự án có dữ liệu lưới (raster) cần `.nc` (chờ chốt cơ chế miễn trừ ở Mục 4) | Chỉ xuất CSV điểm; bỏ các file chẩn đoán phụ và không lặp `hist_eval` sang kịch bản tương lai |
| `RES006` | `ERROR` | `configs/generated/` | Thư mục tồn tại và chứa file `.yaml`, `.yml`, hoặc `.json` sinh tự động | Không có (hoặc miễn trừ rõ ràng theo cấu hình dự án) | Truyền config dict trực tiếp qua Python API, khóa tham số tại config gốc và `results/<task>/manifest.json` |

**Nguyên tắc an toàn khi thiếu thư mục:** Nếu dự án chưa có `results/`, `data/processed/`, hoặc `configs/generated/`, `lint_results()` trả về `[]` (không báo lỗi giả).

---

## 3. Kế hoạch tích hợp vào `.harness` & đồng bộ xuống Project

### 3.1 Module mới `scripts/lab_results.py`
- Tuân thủ nghiêm ngặt `CODE001`–`CODE004`:
  - Mỗi hàm `<= 50` dòng.
  - `try/except` chỉ ở ranh giới I/O đọc JSON (`# boundary: io`), không bắt lỗi âm thầm.
  - Dùng `Finding(code, message, warning=...)` từ `lab_html`.
- Chữ ký chính: `lint_results(project: Path) -> list[tuple[str, Finding]]`.
- Các helper tách nhỏ: `_check_manifest_schema`, `_check_declared_files`, `_check_stray_entries`, `_check_orphan_data`, `_check_processed_bias_outputs`, `_check_generated_configs`.

### 3.2 Đấu nối CLI & template
- `scripts/lab_check.py`:
  - Import `lint_results` từ `lab_results`.
  - Thêm `print_result_findings(findings) -> int`.
  - Thêm subcommand `results <project>`.
- `templates/project/check_project.py`:
  - Trong `check_results(project)`, gọi `lab_check.py results <project>` khi `lab_script.is_file()` (giữ `_check_manifest()` làm fallback khi không tìm thấy `lab_script`).
- `rules/LAB-RULES.md`:
  - Thêm quy tắc ngắn gọn về vệ sinh đầu ra 2 mức (Mức A / Mức B) và tham chiếu `RES001`–`RES006`.
- `templates/project/PROJECT-AGENTS.md`:
  - Thêm quy tắc Mức A / Mức B cho Project ngoài và cập nhật dòng kiểm tra trước bàn giao để liệt kê `RES001–RES006`.
- Đồng bộ xuống dự án bằng:
  ```powershell
  python -B scripts/paper.py project sync <slug> --force
  ```

### 3.3 Kiểm thử & xác minh
- Tạo `tests/test_lab_results.py` (tuyệt đối không dùng `try/except`):
  - Project sạch → `[]`.
  - Từng mã `RES001`–`RES006` kích hoạt đúng khi vi phạm và biến mất khi sửa.
  - CLI `lab_check.py results <dir>` trả exit code `0` (sạch) và `1` (có lỗi).
- Lệnh kiểm chứng:
  ```powershell
  python -B scripts/lab_check.py code scripts/lab_results.py
  python -B scripts/lint_harness.py
  python -B -m unittest discover -s tests -v
  ```

---

## 4. Điểm cần người dùng rà soát & điều chỉnh trước khi code

- [ ] **Mức nghiêm trọng:** giữ cả 6 mã `RES001`–`RES006` là `ERROR`, hay hạ `RES005`/`RES006` xuống `WARN` ở giai đoạn chuyển tiếp?
- [ ] **Cơ chế miễn trừ cho dữ liệu lưới (raster):** có cần thêm trường tùy chọn trong `lab.json` / config project (ví dụ `exempt_rules` hoặc `processed_mode: "point" | "grid"`) để không báo nhầm `RES005` khi bài khác thực sự lưu `.nc` lưới không?
- [ ] **Danh sách tên thư mục kịch bản tương lai trong `RES005`:** mặc định dùng `{"ssp126", "ssp245", "ssp370", "ssp585", "g6sulfur", "g6solar", "rcp26", "rcp45", "rcp60", "rcp85"}` (so khớp không phân biệt hoa thường), hay quy tắc chặt hơn ("mọi thư mục khác `historical`")?
- [ ] **Phạm vi `RES003`:** có cần quét thêm ngoài `results/` và `data/processed/` (ví dụ `data/obs/`) không?
- [ ] **Quy tắc `RES005` đối với `hist_eval.csv` ở `historical/`:** cho phép tồn tại (tùy chọn giữ 21 file kiểm định) hay cấm hoàn toàn?
