<!-- Nguồn academic/docs/GATES.md · 2026-12-19 -->
# Năm cổng nghiên cứu

Theo [luật lab](../rules/LAB-RULES.md), chép `templates/gates/<G>/` vào `lab/gates/<id>/`. Dùng mã `<id>` từ G1 đến G5. Mỗi cổng có `gate.json` ghi loại G1–G4 và `brief.md` ghi câu hỏi cùng danh sách `## Inputs` (mỗi dòng `- đường/dẫn` tính từ thư mục cha của `lab/`). G5 áp dụng cho từng cổng qua `report.html` và `manifest.json` theo [quy tắc HTML](HTML-REPORT.md).

## Hồ sơ cần có

- G1 cần `design.md` với chín mục Câu hỏi, Giả thuyết, Dữ liệu, Baseline, Chia giai đoạn, Chỉ số, Phép kiểm thống kê, Tiêu chí bác bỏ và Phương án thay thế.
- G1 và G3 cần hai bài `independent/codex.md`, `independent/agy.md`, hai phản biện `cross/codex-on-agy.md`, `cross/agy-on-codex.md`, biên bản `discussion.md` và `approval.md`. Nếu một người hết hạn mức, ghi lý do trong `single-view.md` để PI cân nhắc dùng một bài và bỏ phản biện chéo. G3 cần PI viết `pi-reading.md` trước khi mở bài độc lập.
- G2 cần danh sách `checks` trong `qa.json`. Mỗi mục có `name`, `status`, `note`. Kiểm đủ `missing`, `sentinels`, `units`, `calendar`, `ranges`, `duplicates`, `leakage`. Chỉ `pass` và `accepted` có lý do mới đạt.
- G4 cần `claims.csv` có cột `claim,paper,zotero_key,location,verdict` và `numbers.csv` có cột `manuscript_location,value,src,row,col`. Tính `src` từ gốc dự án, đếm dòng dữ liệu từ 1.

## Đọc độc lập và duyệt

Claude hỏi PI từng câu trước khi đề xuất. Tạo một thư mục chụp riêng cho mỗi người. Chạy từ `.harness/` với các tham số trong ngoặc được thay bằng giá trị thực.

```bash
python3 -B scripts/lab_check.py snapshot <lab> <id> codex <đích>
python3 -B scripts/lab_check.py snapshot <lab> <id> agy <đích-khác>
python3 -B scripts/lab_check.py release <lab> <id>
python3 -B scripts/lab_check.py gate <lab> <id>
```

`snapshot` chép `brief.md` thành `BRIEF.md` cho bộ chạy WSL, kèm `gate.json`, `design.md` nếu có và các tệp được liệt kê. Lệnh dựng trong thư mục tạm cùng cấp, chỉ đổi tên khi chép xong và dọn bản tạm nếu lỗi. Lệnh từ chối đích không trống, tệp ngoài gốc, ghi chú riêng trong `lab/notes/`, bài độc lập, phản biện và `pi-reading.md` của các cổng.

`release` chép `lab/notes/<tên>/<id>.md` vào `independent/` khi đủ bài có nội dung, không ghi đè. Ghi rõ `Khuyến nghị` trong bài. Tệp trống, chỉ có chú thích hoặc nhãn khuyến nghị trống không tính là đã nộp. Không dùng symlink cho ghi chú hoặc bài độc lập. G3 từ chối nếu thiếu cách đọc riêng của PI hoặc còn nguyên mẫu. Chụp lần hai vào thư mục mới. Chỉ khi cả hai bài có nội dung và G3 đã có cách đọc của PI thì mỗi người mới nhận bài kia trong `cross/` và phản biện một vòng.

Cả nhóm bàn trên HTML. Biên bản phải điền đủ năm mục Câu hỏi đã làm rõ, Cách làm và vì sao, Phương án đã bỏ, Điểm còn mở, Thống nhất. Dưới `## Ý kiến`, ghi cho Claude và từng người tham gia theo mẫu `- codex: đồng ý` hoặc `- agy: không đồng ý — lý do`. Giữ bất đồng trên HTML. PI tự ghi `- agy: lý do` dưới `## PI bác` nếu bác ý kiến đó.

Chỉ khi hết lỗi, `gate` mới có thể trả mã 0. G1 và G3 còn cần một dòng bắt đầu bằng `PI duyệt` trong `approval.md`. Cảnh báo và một góc nhìn có giải trình không chặn duyệt.

## Mã kiểm tra

| Mã | Nguyên nhân |
|---|---|
| `GATE001` | Không đọc được loại cổng G1–G4 |
| `GATE002` | Thiếu đề bài |
| `G101` | Thiếu mục hoặc nội dung thiết kế |
| `G102` | Thiếu bài độc lập G1 hoặc lý do chỉ có một bài |
| `G103` | Thiếu phản biện G1 |
| `G104` | Thiếu tệp duyệt G1 |
| `DISC01` | Thiếu biên bản hoặc mục bị trống |
| `DISC02` | Thiếu ý kiến, sai mẫu hoặc phản đối không nêu lý do |
| `DISC03` | Thiếu lý do PI bác |
| `G201` | QA sai định dạng, thiếu hoặc trùng phép kiểm |
| `G202` | Phép kiểm thất bại hoặc trạng thái không hợp lệ |
| `G203` | Chấp nhận ngoại lệ nhưng thiếu ghi chú |
| `G301` | Thiếu cách đọc của PI, tệp trống hoặc còn nguyên mẫu |
| `G302` | Thiếu bài, phản biện G3 hoặc lý do chỉ có một bài |
| `G303` | Thiếu tệp duyệt G3 |
| `G401` | Bảng khẳng định sai cột, thiếu dòng hoặc có ô trống |
| `G402` | Bảng số sai cột, thiếu dòng hoặc có ô trống |
| `G403` | Số sai, nguồn không hợp lệ hoặc nằm ngoài dự án |
| `LAB001` | Cấu hình lab không đọc được hoặc thiếu thư mục đã khai báo |

## Kiểm mã Python

Chạy `python3 -B scripts/lab_check.py code <thư-mục>`. Lệnh `check` và chế độ `hook` cũng kiểm `code_roots` trong `lab.json`. Bộ kiểm tra dùng AST, bỏ qua môi trường ảo, thư mục gói Node, bộ nhớ đệm Python và siêu dữ liệu kho mã.

| Mã | Nguyên nhân |
|---|---|
| `CODE000` | Không tìm thấy hoặc không phân tích được mã |
| `CODE001` | Dòng `try:` có bắt lỗi nhưng thiếu nhãn `# boundary: io`, `# boundary: orchestration`, `# boundary: process` hoặc `# boundary: ui` |
| `CODE002` | Dùng `except:` trống kiểu hoặc chỉ có `pass`, `...`, `continue` |
| `CODE003` | Dùng `try/except` trong tệp kiểm thử |
| `CODE004` | Cảnh báo hàm dài hơn 50 dòng |

Có thể dùng `try/finally` để dọn tài nguyên.
