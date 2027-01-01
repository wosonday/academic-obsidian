<!-- Nguồn academic/docs/LAB-VAULT.md · 2026-12-19 -->
# Hồ sơ lab

Mỗi dự án có một thư mục `lab/` dùng chung. Thư mục này có thể nằm trong cây làm việc của kho Git nhưng phải được Git bỏ qua và không có tệp nào được theo dõi. Mặc định `paper_ws.py new` tạo thư mục này ngay trong workspace Obsidian. Nếu khai báo `project_root`, dùng `project_root/lab/` có sẵn, có thể ở ngoài vault. Theo [luật lab](../rules/LAB-RULES.md), chỉ tạo khi PI yêu cầu.

| Nơi lưu | Người ghi và nội dung |
|---|---|
| `decisions/` | Claude ghi câu hỏi, thiết kế và kết luận PI đã duyệt |
| `gates/<id>/` | Mỗi người ghi phần của mình. PI ghi cách đọc và phê duyệt. |
| `notes/codex/`, `notes/agy/` | Chủ thư mục ghi bản riêng |
| `reports/<id>/` | Claude lưu báo cáo cuối kèm HTML |
| `learning/` | Claude và PI ghi điều đã học và chỗ còn vướng |
| `steps/` | Biên bản 4 chặng của từng bước trong `WORKFLOW.md` |
| `research/` | Siêu dữ liệu provenance cho các lượt `paper research scout` |
| `gemini-usage.md` | Sổ kiểm toán và hạn mức ngày cho `lit-researcher` (`gemini-api`) |
| `SESSION.md` | Nhật ký theo phiên (tối đa 15 phiên gần nhất) để nối mạch thảo luận |
| `HANDOFF.md` | Claude ghi việc dở dang, tối đa 30 dòng |
| `lab.json` | Cấu hình kiểm tra kết quả và mã |

## Tạo và kiểm

Chỉ chạy `init` khi chưa có `lab/`. Ví dụ chạy từ `.harness/` khi dự án có thư mục `code/results/`.

```bash
python3 -B scripts/lab_check.py init ../workspace/demo --results ../code/results --code ../code
python3 -B scripts/lab_check.py check ../workspace/demo/lab
```

`init` từ chối ghi đè. Trong kho Git, lệnh chỉ tạo hồ sơ khi Git bỏ qua cả thư mục dự án và `lab/`. Xem [chính sách Git](WORKSPACE.md#git). Đường dẫn cấu hình tính từ `lab/`.

```json
{"result_roots":["gates","reports","../code/results"],"code_roots":["../code"],"exempt":[]}
```

Mỗi thư mục con trực tiếp trong `result_roots` phải đạt [kiểm HTML](HTML-REPORT.md), trừ đường dẫn liệt kê trong `exempt`. Thiếu thư mục đã khai báo hoặc cấu hình không đọc được gây `LAB001`. Chế độ `hook` dùng cùng phép kiểm. Khung này chưa cài hook.

## Độc lập khi đọc

Ở G1 và G3 chỉ đọc bản chụp riêng theo [quy trình cổng](GATES.md). Claude giữ bài ngoài vault cho đến khi nhận đủ. Bản chụp giới hạn tài liệu được giao, quyền đọc trên máy vẫn phụ thuộc môi trường. Khi bàn giao chỉ gửi đường dẫn kèm một đến ba dòng mô tả.
