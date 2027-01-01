# Bước: {{title}} (`{{step_id}}`)

- **Cổng liên kết:** `{{gate}}`
- **Thư mục tác vụ / gói kết quả:** `{{task_dir}}`
- **Phụ thuộc:** `{{depends_on}}`

> Tệp này chỉ giữ biên bản 4 chặng của bước. Biên bản kiểm định cổng chính thức vẫn nằm tại `lab/gates/<id>/` — chỉ dẫn liên kết, không chép lặp.

## 1. Thiết kế bước & Đề xuất code/tham số (Chờ PI duyệt)

- **Mục tiêu khoa học:** (nêu câu hỏi cần trả lời ở bước này)
- **Dữ liệu đầu vào:** (liệt kê nguồn, phiên bản, phạm vi thời gian/không gian)
- **Giả định & giới hạn:** (nêu giả định phương pháp và bẫy dữ liệu cần tránh)
- **Đề xuất cấu trúc hàm Python API & tham số thực chạy:**
  - Mô-đun / hàm chính:
  - Đầu vào / đầu ra:
  - Tham số chính dự kiến:
- **Tiêu chí kiểm chứng:** (chỉ số, phép kiểm, unit test)
- **Xác nhận PI trước khi viết code:** (chưa duyệt / PI duyệt ngày ...)

## 2. Con trỏ kết quả & Cổng kiểm định

- **Gói kết quả:** (`results/<task>/manifest.json`, `results/<task>/report.html` hoặc `-`)
- **Hồ sơ cổng:** (`lab/gates/<id>/` hoặc `-`)
- **Lệnh kiểm chứng đã chạy:** (`check_project.py`, `paper gate check ...`)
- **Ghi chú kỹ thuật:** (ngoại lệ, sai lệch so với đề xuất ban đầu nếu có)

## 3. Ý nghĩa khoa học, Biện luận diễn giải & Đối chiếu 2 pha

- **Ý nghĩa vật lý / khoa học của kết quả:**
- **Điều dữ liệu ủng hộ:**
- **Điều dữ liệu chưa ủng hộ / không thể kết luận:**
- **Độ bất định, ngoại lệ và ý kiến bất đồng (giữ nguyên):**

### Bảng đối chiếu 2 pha

- **Pha 1 (công khai — NotebookLM / bài gốc Zotero):** chỉ dùng nguồn đã công bố.
- **Pha 2 (cục bộ — nhóm tin cậy):** đối chiếu với số liệu chưa công bố trong `results/<task>/data/*.csv`.

| Khía cạnh | Chuẩn công khai (Pha 1, citekey + vị trí) | Kết quả nội bộ (Pha 2, CSV + dòng/cột) | Tương đồng / khác biệt & biện luận |
|---|---|---|---|
| (điền) | (điền) | (điền) | (điền) |

## 4. Quyết định PI & Mảnh nháp có truy nguồn

- **Quyết định của PI:** (giữ / chạy lại / điều chỉnh workflow / duyệt bước)
- **Mảnh nháp cho bản thảo (chưa ghép cuối):**
  - Mục dự kiến (`Methods` / `Results` / `Discussion`):
  - Đoạn nháp gắn nguồn CSV và citekey (`chờ xác minh G4` nếu số chưa qua G4):
