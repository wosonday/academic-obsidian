# Code thí nghiệm, gói kết quả và cổng hình

Hướng dẫn gọn cho thư mục Project bên ngoài (gắn qua `paper project init/attach`). Xem thêm [cổng kiểm tra](GATES.md) và [báo cáo HTML](HTML-REPORT.md).

## 1. Code đơn giản, dễ kiểm bằng mắt

- Mỗi hàm làm một việc, đặt tên là động từ rõ nghĩa; tránh lớp trừu tượng hay tham số "để sau này dùng".
- Ở khâu sơ chế/chuẩn hóa/điền khuyết dữ liệu: ưu tiên 1 tệp gọn khớp trực tiếp theo metadata, chỉ ghi **trace log** (CSV các điểm/ngày đã điền) và xuất CSV đầu ra; không tự thêm QA hash (SHA-256 từng tệp), manifest phụ hay mô-đun QA thừa.
- Đặt tên thư mục mã tường minh theo từng bước công việc (ví dụ `download_gcm/`, `bias_correct/`, `run_swat/`, `analysis/`), không gom chung vào tên mơ hồ.
- Ưu tiên gọi trực tiếp **Python API** của thư viện cùng môi trường; chỉ dùng CLI/`subprocess` khi buộc phải tách môi trường Python khác phiên bản.
- Làm từng bước, không làm một lèo: sau mỗi bước, kiểm chứng và trình PI duyệt trước khi sang bước tiếp theo. Chỉ dựng báo cáo HTML cho bước phân tích/kiểm định cần báo cáo và **luôn dùng trực tiếp skill `report-html`** (`report.py new/build/check`, `visual-html` khi minh họa cơ chế); không tự viết file/script hay HTML/SVG thừa.
- Chỉ dùng `try/except` ở bốn ranh giới: `io`, `orchestration`, `process`, `ui`, kèm nhãn `# boundary: <tên>` ngay trên dòng `try:`. Logic tính toán để lỗi nổ sớm; tệp test không dùng `try/except`.
- Trước khi chốt kết quả, chạy `paper gate code <thư-mục-code>` để xử lý mọi lỗi `CODE001`–`CODE003`.
- Khi gắn Project qua `paper project init/attach`, harness tự đồng bộ `scripts/check_project.py` (chạy code lint + unit test + kiểm `manifest.json`/HTML trong `results/`), tạo `tests/test_smoke.py` nếu chưa có `test_*.py`, và bảo vệ `results/` trong `.gitignore`. Dùng `paper project sync <slug>` (hoặc `paper sync --all --projects`) để cập nhật lại script, `paper project check <slug>` để chạy kiểm trọn bộ, và `paper test` để chạy lint + unittest của chính harness.

## 2. Gói kết quả (`results/<task>/`)

Mỗi tác vụ xuất một thư mục theo tên chuẩn, đơn giản trùng tên thư mục bước (`results/download_gcm/`, `results/bias_correct/`, `results/run_swat/`). Không gắn hậu tố ngày vào tên thư mục `results/` đang dùng để tránh rối và tránh chạy kiểm lại nhiều bản cũ.

| Trường `manifest.json` | Ý nghĩa |
|---|---|
| `exp_id` / `bundle_id` | Trùng tên thư mục gói (`<task>`) |
| `created` | Dấu thời gian ISO 8601 |
| `git_sha` | Commit của code tại thời điểm chạy (nếu dùng Git) |
| `script` / `command` | Script đầu vào và lệnh chạy thực tế |
| `params` | Từ điển tham số **thực chạy** (đọc từ mô hình, không chép tay từ thiết kế) |
| `inputs` | Nguồn dữ liệu đầu vào kèm phiên bản hoặc DOI |
| `status` | `explore` · `selected` · `archived` |
| `files` | Danh sách tệp và mã băm SHA-256 |
| `report_inputs` | Ánh xạ CSV dùng trong `report.html` tới SHA-256 |

- Giai đoạn thăm dò (`stage: explore`): giữ 1 gói đang dùng cho mỗi tác vụ; khi đổi tham số thì cập nhật `manifest.json` và ghi thêm dòng vào `docs/EXPERIMENTS.md`. Nếu muốn lưu lại bản cũ, chuyển vào `results/_archive/` (các thư mục bắt đầu bằng `_` hoặc `.` sẽ được `check_project.py` và `lab_check.py` bỏ qua khi kiểm).
- Chọn kết quả vào bài: dùng `paper project select <slug> <task> ...` để cập nhật `selected_results` trong `WORKSPACE.md`. Khi đã là `selected`, khóa gói đó và không ghi đè.
- Báo cáo trong gói kết quả nên dựng bằng skill `report-html` (kèm `visual-html` khi cần giải thích cơ chế, kết hợp 4 skill vẽ hình cấp máy) để đảm bảo HTML tự chứa và đối chiếu chặt số liệu với CSV.

## 3. Cổng hình 4 bước (dùng skill cấp máy)

Giữ `.harness` gọn nhẹ: các skill vẽ hình chuyên ngành đặt ở thư mục skill dùng chung cấp máy (`sci-figure-contract`, `hydromet-viz`, `climate-viz`, `rs-viz`).

1. **Gate 0 — Câu hỏi trước:** khóa câu hỏi khoa học, bẫy dữ liệu và phép so sánh công bằng trước khi chọn loại biểu đồ.
2. **Gate 1 — Hợp đồng hình:** gom hằng số, màu sắc và kiểu chữ vào một nơi; chọn chế độ làm việc hoặc nộp bài theo preset tạp chí (`springer`, `elsevier`, `agu`, `nature`).
3. **Gate 2 — Bất biến lĩnh vực:** nạp đúng skill lĩnh vực cho từng panel.
4. **Gate 3 — Truy nguồn và kiểm tra:** xuất CSV đúng giá trị đã vẽ + `manifest.json`, chạy kiểm tra số, render tự động và mở xem tận mắt ảnh đã xuất.
