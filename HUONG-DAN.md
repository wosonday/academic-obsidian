# Hướng dẫn nhanh — Vault Academic

Mỗi bài báo nằm gọn trong `workspace/<slug>/` và được theo dõi tập trung tại [HOME.md](HOME.md).

## Lệnh thường dùng

Chạy từ gốc vault bằng PowerShell (`.harness\bin\paper.ps1 ...`) hoặc Python (`python -B .harness\scripts\paper.py ...`):

| Việc | Lệnh |
|---|---|
| Tạo bài mới | `paper new <slug> --title "Tên bài" --collection <KEY>` |
| Xem trạng thái | `paper status` hoặc `paper status <slug>` |
| Cập nhật bảng theo dõi | `paper home` |
| Đồng bộ chỉ dẫn agent | `paper sync <slug>` (hoặc `--all`, `--root`) |
| Kiểm tra workspace | `paper check <slug>` |
| Đồng bộ Zotero → `refs.bib` & `literature/` | `paper sources <slug>` (thêm `--apply` để ghi) |
| Kiểm kế hoạch / nạp Notebook | `paper nb plan <slug>` · `paper nb sync <slug> --apply` |
| Kiểm sai lệch Notebook | `paper nb drift <slug> --remote` |
| Kiểm cổng nghiên cứu | `paper gate gate <slug> G1` · `paper gate check <slug>` |
| Quản lý lộ trình bước & thảo luận | `paper workflow <presets\|init\|show\|step\|set\|revise> ...` · `paper session <slug> ...` |
| Tìm nguồn công khai sâu (`lit-researcher`) | `paper research <scout\|collect\|ask\|usage> ...` (mặc định chạy thử, thêm `--apply` sau khi PI duyệt) |
| Gắn / đồng bộ Project | `paper project <init\|attach\|sync\|check\|select> <slug> ...` |
| Đồng bộ chỉ dẫn & script Project | `paper sync --all --projects` |
| Kiểm toàn bộ harness | `paper lint` · `paper test` |

## Quy tắc an toàn

- Giữ nguyên ghi chú tay trong `HOME-GHI-CHU.md` (lệnh `paper home` không bao giờ ghi đè tệp này).
- Mọi thao tác ghi Zotero/Notebook mặc định chạy thử; chỉ ghi khi thêm `--apply`.
- Chỉ đưa bài đã công bố qua cổng tin cậy lên Notebook; không bao giờ đẩy `workspace/`, `HOME.md`, `HOME-GHI-CHU.md` lên Git công khai.
