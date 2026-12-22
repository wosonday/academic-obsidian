<!-- Nguồn academic/docs/HTML-REPORT.md · 2026-12-19 -->
# Báo cáo HTML

Theo [luật lab](../rules/LAB-RULES.md), mỗi gói kết quả, thư mục cổng và báo cáo phân tích trong `lab/reports/<id>/` đều cần trang HTML. Câu trả lời ngắn trong chat được miễn.

<!-- harness:result-output:start -->
| Quy tắc | Giá trị | Phạm vi |
|---|---|---|
| `result-output` | `html-required` | Mỗi kết quả có report.html |
| `html-self-contained` | `enforced` | Trang tĩnh, nhúng hình và kiểu trình bày |
| `number-provenance` | `enforced` | Đối chiếu số với CSV và mã băm |
| `publish-online` | `forbidden` | Chỉ mở trên máy |
<!-- harness:result-output:end -->

## Cách dựng trang

Dùng mẫu `templates/report-sample/`. Điền đủ các phần theo ID gồm `question` (câu hỏi), `reading` (hình và cách đọc), `certainty` (độ chắc chắn), `disagreement` (bất đồng), `literature` (đối chiếu), `concepts` (khái niệm) và `pi-questions` (câu hỏi cho PI). Nếu manifest khai báo `script`, thêm `code` với sơ đồ luồng, hàm chính và điểm cần kiểm.

Đặt SVG có nét vẽ hoặc ảnh `data:image/` trong `figure`, kèm `figcaption` giải thích cách đọc. Dùng `title` trong SVG cho chú thích khi rê chuột.

Đánh dấu số như `<span data-src="data/m.csv" data-row="1" data-col="nse">0.73</span>`. Đường dẫn tính từ thư mục kết quả và phải nằm trong dự án. Dòng đầu sau tiêu đề là 1. So theo độ chính xác hiển thị, chấp nhận dấu trừ Unicode và dấu phẩy thập phân. Bỏ dấu phần trăm cuối mà không đổi thang đo. Trong `manifest.json`, ánh xạ từng nguồn sang SHA-256 dạng hex ở `report_inputs`, kể cả dữ liệu chỉ dùng vẽ hình.

## Báo cáo đánh giá mô hình

Khi so mô phỏng với quan trắc, chép `templates/report-model/` thay cho mẫu trên. Thay `data/series.csv` (cột `date`, `period`, `observed`, `simulated`, ngày dạng `2001-01-31` tăng dần, ô trống là thiếu số đo), sửa lời trong `report.html` rồi chạy `python3 -B build_report.py`. Script tự tính chỉ số, vẽ hình, điền số đã đánh dấu và ghi manifest, nên agent không viết mã hình.

1. Ghi `"report_type": "model-evaluation"` trong manifest. Trang cần đủ năm hình đánh dấu `data-figure` gồm `hydrograph`, `residuals`, `scatter`, `flow-duration`, `metrics`. Thiếu thì có cảnh báo `HTML008W`.
2. Tiêu đề trên mỗi hình là một kết luận ngắn. Đặt kết luận chung và điều chưa chắc ở đầu trang.
3. Script không sửa lời. Đổi số liệu thì đọc lại mọi kết luận.
4. Vẽ đơn giản, chỉ giữ nét mang thông tin. Không thêm cảnh nền hay trang trí.

Khi giải thích cơ chế hoặc thuật toán, chủ động dựng trang từng bước bằng skill `visual-html`, không đợi được hỏi. Trang đó có mã chạy nên đặt ngoài gói kết quả và không thay `report.html`.

## Mã lỗi

| Mã | Nguyên nhân |
|---|---|
| `HTML001` | Thiếu report.html |
| `HTML002` | Trang có mã chạy, sự kiện, chuyển hướng, biểu mẫu gửi dữ liệu hoặc tải tài nguyên ngoài. Cấm `iframe`, `frame`, `object`, `embed`, `base` và meta refresh. Chỉ cho phép `data:` với ảnh trong `img[src]` hoặc ảnh và phông chữ trong `url()` của CSS nội tuyến. Cho phép liên kết DOI thông thường. |
| `HTML003` | Không có hình nhúng |
| `HTML004` | Thiếu mục hoặc để trống |
| `HTML005` | Hình thiếu chú thích |
| `HTML006` | Số đã đánh dấu sai hoặc tham chiếu CSV không hợp lệ |
| `HTML006W` | Cảnh báo số thập phân chưa đánh dấu, chưa thể kiểm |
| `HTML007` | Manifest sai, thiếu nguồn hoặc mã băm không khớp, kể cả CSV trong data/ |
| `HTML008W` | Cảnh báo báo cáo đánh giá mô hình thiếu hình, hoặc `report_type` lạ |

Chạy `python3 -B scripts/lab_check.py html <kết-quả> [--project <gốc>]` hoặc [kiểm cả lab](LAB-VAULT.md). Lỗi trả mã 1. Claude kiểm trước khi nhận bài của agy.
