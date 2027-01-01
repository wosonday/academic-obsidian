# Thiết kế: Biến vault Obsidian Academic thành trung tâm nghiên cứu chính (Phương án 1)

Ngày 2026-12-31. Trạng thái: **PI đã chọn Phương án 1** (cùng ngày) — tài liệu đặc tả ngắn để lập kế hoạch triển khai theo pha.

## 1. Mục đích và bối cảnh

Đưa toàn bộ ưu điểm của quy trình phòng lab nghiên cứu về vault Obsidian Academic làm **trung tâm duy nhất cho mọi đề tài mới**. Bản khung nghiên cứu cũ bên ngoài chỉ giữ lại cho các bài thử nghiệm nhỏ (testing), tránh duy trì hai nguồn sự thật song song và tránh phình to code.

## 2. Mục tiêu, Không làm và Điều không được xảy ra

### Mục tiêu
1. **Cách 1 — Ranh giới rõ giữa Obsidian và Project:**
   - **Vault Obsidian (`workspace/<slug>/`)** giữ toàn bộ "bộ não" nghiên cứu: `WORKSPACE.md`, `PAPER.md`, `sources/`, `literature/`, `draft/` và **`lab/` duy nhất** (`decisions/`, `gates/`, `notes/`, `reports/`, `learning/`, `HANDOFF.md`).
   - **Thư mục Project bên ngoài** chỉ giữ phần chạy nặng: `AGENTS.md`/`CLAUDE.md` tự sinh (trỏ ngược về `workspace/<slug>/`), `docs/` (tài liệu kỹ thuật), `code/` (hoặc `src/`), `data/` và `results/<exp-id>/`.
2. **Code và thí nghiệm tường minh, chống phình code:**
   - Mỗi lần chạy thí nghiệm tạo một gói bất biến `results/<exp-id>/` gồm `manifest.json` (khóa tham số thực chạy, lệnh chạy, commit Git nếu có, nguồn dữ liệu đầu vào), CSV số liệu và `report.html`.
   - Hỗ trợ tra cứu và chạy lại đúng thiết lập cũ (tránh lệch tham số giữa bảng báo cáo, file cấu hình và mô hình thực chạy).
3. **Linh hoạt hai chiều nghiên cứu:**
   - *Thiết kế trước:* khóa khung ở G1 → chạy thí nghiệm → diễn giải (G3) → viết bài (G4).
   - *Thăm dò rồi chọn lọc:* chạy nhiều thí nghiệm (`stage: explore`), so sánh các gói `results/<exp-id>/`, rồi PI đánh dấu các gói được chọn (`selected_results`) đưa vào G3/G4 và bản thảo.
4. **Tài liệu và đối chứng:** **Zotero + NotebookLM (`nlm`)** là luồng hằng ngày; `hyperresearch` (`hpr`) giữ ở mức **tùy chọn on-demand** khi cần tìm kiếm hoặc kiểm chứng sâu.
5. **Giữ `.harness` nhẹ:** 4 skill vẽ hình chuyên ngành (thủy văn, khí hậu, viễn thám, hợp đồng hình) đặt ở **skill dùng chung cấp máy** thay vì chép vào `.harness/skills/`.

### Không làm
- Không gộp nguyên khối tài liệu/script điều phối cũ vào `.harness`.
- Không tạo `lab/` thứ hai trong các Project mới.
- Không bắt buộc pipeline 16 bước `hpr` hay tích hợp backend Word add-in cục bộ vào kiểm tra bắt buộc của `.harness`.
- Không đóng gói 4 skill vẽ hình vào repo GitHub công khai của vault.

### Điều không được xảy ra
- Bản thảo, ghi chú `literature/`, `sources/`, dữ liệu hạn chế hay kết quả chưa công bố đi lên Notebook hoặc dịch vụ miễn phí.
- Dữ liệu riêng (`workspace/`, `HOME.md`, `HOME-GHI-CHU.md`) lọt vào kho GitHub công khai.
- Sửa trực tiếp bên trong gói kết quả `results/<exp-id>/` đã bàn giao (tạo `exp-id` mới nếu chạy lại).
- Phá vỡ khả năng đọc các dự án cũ đã lỡ đặt `lab/` ở `project_root`.

## 3. Các phương án đã cân nhắc

| Phương án | Mô tả | Ưu điểm | Đánh đổi | Quyết định |
|---|---|---|---|---|
| **1. Lõi gọn + Cầu nối Project + skill cấp máy** | Hoàn thiện lõi `.harness` (`paper_nb.py`, CLI `paper`, `paper_sync.py`), thêm cầu nối Project/thí nghiệm (`paper project`), đưa 4 skill vẽ hình ra cấp máy, `hpr` on-demand | Gọn, sạch repo công khai, giải quyết thẳng tái lập thí nghiệm & chọn lọc kết quả, triển khai cuốn chiếu | Sang máy mới cần chép kèm 4 skill vẽ hình cấp máy; `hpr` chạy độc lập | **PI đã chọn** |
| **2. All-in-One trong `.harness`** | Nhét cả 4 skill vẽ hình, wrapper `hpr` và toàn bộ doc điều phối vào `.harness` | Clone 1 repo có đủ mọi thứ | Dễ phình to, phụ thuộc WSL làm vỡ lint/test, lặp lại độ cồng kềnh cũ | Bỏ |
| **3. Tách 2 harness/CLI** | 1 CLI riêng cho thí nghiệm (`exp`), 1 CLI `paper` cho Obsidian | Tách rạch ròi phần tính toán và phần viết | Bảo trì 2 bộ luật & 2 CLI song song, tăng ma sát khi nối sang `lab/` | Bỏ |

## 4. Thiết kế kiến trúc (Phương án 1)

### Bố cục mục tiêu

```text
<vault-academic>/                          # Trung tâm nghiên cứu chính
├── HOME.md, CLAUDE.md, AGENTS.md          # Tự sinh
├── .harness/                              # 1 CLI `paper` duy nhất
└── workspace/<slug>/                      # 1 đề tài = 1 thư mục trọn gói
    ├── WORKSPACE.md, PAPER.md
    ├── CLAUDE.md, AGENTS.md               # Tự sinh từ LAB-RULES + PAPER.md + trạng thái
    ├── sources/                           # refs.bib, citekeys.json, sources-map.json
    ├── literature/                        # SOURCES.md, papers.base, papers/@<citekey>.md
    ├── draft/                             # Bản thảo và hồ sơ phản biện
    └── lab/                               # DUY NHẤT tại đây cho đề tài mới
        ├── decisions/
        ├── gates/
        ├── notes/
        ├── reports/
        ├── learning/
        ├── HANDOFF.md
        └── lab.json                       # Khai báo result_roots / code_roots (kể cả ở Project ngoài)

<project-dir>/                             # Project bên ngoài (gắn bằng `paper project`)
├── AGENTS.md, CLAUDE.md                   # Tự sinh: trỏ về workspace/<slug>/ + luật code/dữ liệu
├── docs/
│   ├── EXPERIMENTS.md                     # Sổ đăng ký các setup thí nghiệm (mục tiêu, lệnh chạy, trạng thái)
│   └── DATA.md                            # Phân lớp public / restricted / unpublished
├── code/ (hoặc src/)                      # Code phân tích, vẽ hình, đơn giản và tường minh
├── data/                                  # Tách dữ liệu khỏi git
└── results/<exp-id>/                      # Gói kết quả bất biến (manifest.json + data/*.csv + report.html)
```

### Quy ước `manifest.json` cho gói thí nghiệm

Bổ sung tối thiểu các trường tái lập để có thể kiểm và chạy lại đúng thiết lập cũ:

- `exp_id` / `bundle_id`: trùng tên thư mục gói.
- `created`: dấu thời gian ISO 8601.
- `git_sha`: commit của code (nếu Project dùng Git).
- `script` và `command`: script đầu vào và lệnh chạy thực tế.
- `params`: từ điển tham số **thực chạy** đã đọc vào mô hình (không chép tay từ thiết kế).
- `inputs`: danh sách nguồn dữ liệu đầu vào kèm phiên bản hoặc DOI.
- `status`: `explore` | `selected` | `archived`.
- `files` và `report_inputs`: băm SHA-256 cho mọi tệp và CSV của `report.html`.

### Mở rộng tương thích cho `WORKSPACE.md` và `lab_gates.py`

- **Trường tùy chọn trong `WORKSPACE.md`:** `selected_results` (danh sách `exp-id` PI chọn đưa vào báo cáo/bản thảo); mở rộng `STAGES` thêm `explore` cho giai đoạn chạy thử nhiều thí nghiệm trước khi khóa bài.
- **Đọc kết quả ngoài Obsidian:** Với Cách 1 (`lab/` nằm trong Obsidian, `results/` nằm ở Project ngoài), cập nhật `lab_gates.py` đọc các nguồn được khai báo tường minh trong `lab.json` (và `project_root`), vẫn giữ rào kiểm soát đường dẫn an toàn và không nhân bản dữ liệu. Dự án cũ đã có `project_root/lab/` tiếp tục hoạt động bình thường.

## 5. Lộ trình triển khai theo pha

### Pha 1 — Hoàn thiện lõi đang dở
- Hoàn thiện `scripts/paper_nb.py` (cổng `unpublished`, chống trùng URL, đối chiếu drift) để toàn bộ kiểm thử Notebook và lint xanh.
- Bổ sung CLI thống nhất `scripts/paper.py`, `bin/paper`, `bin/paper.ps1` và `scripts/paper_sync.py` (tự sinh `CLAUDE.md`/`AGENTS.md` ở gốc vault và từng workspace).
- Tham chiếu hiện hành: [docs/WORKSPACE.md](../WORKSPACE.md), [docs/ZOTERO-NOTEBOOK.md](../ZOTERO-NOTEBOOK.md), [docs/LAB-VAULT.md](../LAB-VAULT.md).

### Pha 2 — Cầu nối Project và Thí nghiệm tường minh
- Thêm lệnh `paper project init <slug> <đường-dẫn>` và `paper project attach <slug> <đường-dẫn>` để tạo `docs/EXPERIMENTS.md`, `docs/DATA.md`, `results/` và tự sinh `AGENTS.md`/`CLAUDE.md` tại Project (kèm kiểm tra không ghi đè tệp viết tay).
- Mở rộng `lab_gates.py` và `paper_ws.py` hỗ trợ `stage: explore`, `selected_results` và đọc gói kết quả từ `project_root/results/` theo cấu hình `lab.json`.
- Thêm kiểm chứng tự động (`unittest`) cho `paper_project.py`, tái lập `manifest.json` và rào đường dẫn `snapshot` / `G4` khi `lab/` tách khỏi `project_root`.

### Pha 3 — Tài liệu mở rộng gọn và skill cấp máy
- Thêm 3 tài liệu ngắn trong `docs/` (không phụ thuộc bên ngoài):
  - `EXPERIMENTS-CODE.md`: chuẩn code đơn giản, hợp đồng gói kết quả và cổng hình 4 bước (kèm preset cho Springer, Elsevier, AGU, Nature).
  - `REVISION.md`: quy trình sửa bản thảo từng đoạn (*patch, never regenerate*), quy tắc Track Changes cho `.docx`, và ma trận phản hồi phản biện.
  - `HYPERRESEARCH-OPTIONAL.md`: hướng dẫn gọi `hpr` theo nhu cầu để kiểm trích dẫn sâu hoặc bài rút (không đưa vào cổng bắt buộc).
- Đưa 4 skill vẽ hình chuyên ngành sang thư mục skill dùng chung cấp máy để mọi Project gọi được mà không phình `.harness`.
- Bảng model tiếp tục đặt tại một nơi duy nhất: [docs/README.md](../README.md).
- Ranh giới dữ liệu tiếp tục tuân theo [docs/DATA-BOUNDARIES.md](../DATA-BOUNDARIES.md) và [luật phòng lab](../../rules/LAB-RULES.md).

## 6. Ràng buộc kiểm chứng

- Python 3.11+, chỉ thư viện chuẩn; mọi ghi tệp qua `write_atomic` (UTF-8, LF, không BOM).
- `try/except` chỉ đặt ở bốn ranh giới có nhãn (`io`, `orchestration`, `process`, `ui`).
- Không ghi đường dẫn tuyệt đối, tên model, bí mật hoặc tên đề tài chưa công bố vào `.harness/`.
- Mỗi pha hoàn tất phải xanh `python3 -B scripts/lint_harness.py` (0 lỗi) và `python3 -B -m unittest discover -s tests`.
