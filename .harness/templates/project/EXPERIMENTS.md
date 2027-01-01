# Sổ thí nghiệm — {{slug}}

Mỗi dòng là một lần chạy độc lập, bất biến trong `results/<exp-id>/`. Khi đổi tham số hoặc mã, tạo `exp-id` mới; không sửa gói cũ.

| exp_id | Trạng thái | Mục tiêu | Lệnh chạy | Git SHA | Tham số chính thực chạy | Ghi chú tái lập |
|---|---|---|---|---|---|---|
| `exp-001` | `explore` | (điền) | (điền) | (điền) | (điền từ `manifest.json`) | (điền) |

## Trạng thái

- `explore`: thí nghiệm thăm dò, chưa chọn đưa vào bản thảo.
- `selected`: PI đã chọn đưa vào G3/G4 và bản thảo (ghi nhận trong `selected_results` của `WORKSPACE.md`).
- `archived`: giữ lại để đối chiếu lịch sử, không dùng trong bản thảo.

## Gói kết quả tối thiểu (`results/<exp-id>/`)

- `manifest.json`: khóa `exp_id`, `created`, `git_sha`, `script`, `command`, `params` (tham số thực chạy), `inputs`, `status`, `files`, `report_inputs`.
- `data/*.csv`: đúng các số liệu đã vẽ hoặc trích dẫn.
- `report.html`: trang báo cáo tự chứa đạt `HTML001`–`HTML007`.
