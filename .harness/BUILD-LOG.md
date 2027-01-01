# BUILD-LOG: harness Academic

Thiết kế và kế hoạch nằm trong thư mục specs của đợt xây, ngoài vault (`DESIGN-harness.md` và `PLAN.md`).

## Task 0: kiểm công cụ thật (2026-12-18)

### Bước 1: phiên bản và đăng nhập (đạt)
- `nlm` 0.19.2; `nlm login --check` in "Authentication valid". Có thể truy cập notebook.
- `zotero-cli`: cờ `-v` chỉ in usage, không in số phiên bản (không ghi được phiên bản). `zotero-cli --json get recent --limit 1` trả `ok: true`; `get collections` đọc được danh sách collection (chế độ local, `ZOTERO_LOCAL=true`).

### Bước 2: cú pháp thật (đạt, khớp thiết kế)
| Việc | Lệnh thật | Ghi chú |
|---|---|---|
| Tạo collection | `zotero-cli collections create <name> [--parent KEY]` | Có `--json`. |
| Thêm bài theo DOI | `zotero-cli add doi <DOI> -c <key/tên/đường dẫn> --tags "a,b" [--create-collections] [--if-exists file\|skip\|duplicate] [--attach-mode auto\|linked_url\|import_file\|none\|required]` | Mặc định `--if-exists file`: dùng lại item có sẵn, chỉ thêm collection và tag. Dùng `--if-exists skip` khi không muốn đụng item cũ. |
| Đọc collection | `zotero-cli --json get collection-items <key> --detail keys_only\|summary\|full --limit N --offset N` | Phân trang bằng `--offset`. |
| Xuất BibTeX | `zotero-cli export --collection <key> --format bibtex [--style apa]` | Chưa thử chạy ghi ra tệp. |
| Tạo notebook | `nlm notebook create "<tiêu đề>" [-j]` | |
| Thêm nguồn | `nlm source add <nb_id> --url <url> [--title T] [--wait] [--wait-timeout 600] [-j]` | `--url` lặp được. Cũng có `--file`, `--text`. |
| Liệt kê nguồn | `nlm source list <nb_id> [-j]` | Tên trường JSON: chưa thấy (cần Bước 4). |
| Hỏi notebook | `nlm notebook query <nb_id> "<câu hỏi>" [-s id,id] [-t giây] [-j]` | |
| Xóa | `nlm source delete <id>... --confirm`, `nlm notebook delete <nb_id> --confirm` | Xóa vĩnh viễn: chỉ làm khi PI đồng ý. |

Khác biệt so với thiết kế: không có. `zotero-cli` không có cờ `--force` cho `add doi`; chống thêm trùng bằng `--if-exists`.

### Bước 3: ghi thử Zotero (đạt, sau khi PI cấp quyền)
PI mở Zotero và chạy `zotero-mcp authorize-local` chọn "Always Allow". Lưu ý: chạy qua `!` hai lần không lưu khóa (một lần chọn "Allow" = khóa dùng một lần, lần sau không lưu); chạy trong phiên của agent mới lưu được vào `~/.config/zotero-mcp/config.json`. Kiểm tra bằng `zotero-mcp authorize-local --status` (phải thấy `Write mode: local`).
- `zotero-cli --json collections create _paper-test` → ok, key `TEST0001`. Kết quả nằm trong `data.text` (chuỗi), phải tách key bằng regex "Collection key: `KEY`".
- `zotero-cli --json add doi 10.5194/hess-27-917-2023 -c TEST0001 --tags paper-test --if-exists skip` → item `ITEM9999`, journalArticle, **tự đính kèm PDF từ Unpaywall**. Hệ quả: `add doi` mặc định có thể tải PDF; quy tắc "link trước, PDF cần PI duyệt" phải xử lý bằng `--attach-mode none` (giá trị có sẵn: auto|linked_url|import_file|none|required; mặc định auto) hoặc coi PDF đính kèm là việc của Zotero, không đẩy lên Notebook.
- Thêm lại cùng DOI với `--if-exists skip` → "Already in library ... No changes made" (khớp theo DOI). Không tạo bản trùng.
- `get collection-items TEST0001 --detail summary` đọc lại đúng 1 mục, có `doi`, `tags`, `collections`.
- Dọn dẹp: collection `_paper-test` và item chưa xóa, chờ PI đồng ý.

### Bước 4: ghi thử Notebook (đạt)
- `nlm notebook create "paper-test" -j` → `{notebook_id, title, url, message}`. Notebook thử: `<notebook-thử>`.
- `nlm source add <nb> --url https://hess.copernicus.org/articles/27/917/2023/ --wait -j` → `{source_type, source_id, title}`. Tiêu đề nguồn do Notebook tự đặt, có tiền tố `HESS - `, KHÔNG trùng tiêu đề Zotero: ánh xạ phải theo URL/DOI, không theo tiêu đề.
- `nlm source list <nb> -j` → mảng `{id, title, type, url, status}`; `type: "web_page"`; `status: 2` khi xử lý xong (giá trị số, không phải chuỗi `ACTIVE`).
- **`nlm source add` KHÔNG chống trùng:** nạp lại cùng URL tạo nguồn thứ hai (`<nguồn-thử>`), danh sách có 2 nguồn cùng URL. Hệ quả cho Task 5: trước mỗi lần nạp phải `source list` và đối chiếu URL (Review Focus mục 2 là bắt buộc, không phải tùy chọn).
- `nlm notebook query <nb> "<câu hỏi>" -j -t 120` → JSON có trường `answer` (văn bản có chú thích `[1, 2]`); chạy được trên nguồn công khai.
- Dọn dẹp: notebook thử và nguồn trùng CHƯA xóa, chờ PI đồng ý (`nlm notebook delete <nb> --confirm`).

### Bước 5: bảng model đối chiếu với máy (có lệch)
- Danh sách từ `agy models` trên WSL khớp bảng model của Academic.
- Cấu hình mặc định của Codex khác lựa chọn cho `method-researcher` trong bảng Academic. Các lần chạy thử thành công khi chỉ định tường minh model theo bảng. Cần PI chốt lựa chọn trong `.harness/docs/README.md`.

## Task 1 — Khung, mã dùng chung và lint (2026-12-19)

### Tệp đã tạo (57)

- `./` gồm `ACADEMIC.md`
- `docs/` gồm `ARCHITECTURE.md`, `DATA-BOUNDARIES.md`, `GATES.md`, `HTML-REPORT.md`, `LAB-VAULT.md`, `README.md`, `WORKSPACE.md`, `ZOTERO-CITATIONS.md`, `ZOTERO-NOTEBOOK.md`
- `lib/` gồm `agm_run.sh`, `codex_profiles.py`, `harness_markdown.py`, `wsl_agent.sh`
- `rules/` gồm `LAB-RULES.md`
- `scripts/` gồm `lab_check.py`, `lab_code.py`, `lab_gates.py`, `lab_html.py`, `lint_harness.py`, `paper_front.py`, `paper_paths.py`
- `skills/nlm-cli/` gồm `SKILL.md`
- `skills/zotero-cli/` gồm `SKILL.md`, `reference.md`
- `templates/` gồm `PROVENANCE.md`
- `templates/gates/G1/` gồm `brief.md`, `design.md`, `discussion.md`, `gate.json`
- `templates/gates/G2/` gồm `brief.md`, `gate.json`, `qa.json`
- `templates/gates/G3/` gồm `brief.md`, `discussion.md`, `gate.json`, `pi-reading.md`
- `templates/gates/G4/` gồm `brief.md`, `claims.csv`, `gate.json`, `numbers.csv`
- `templates/report-sample/data/` gồm `discharge.csv`, `metrics.csv`
- `templates/report-sample/` gồm `manifest.json`, `metrics.py`, `report.html`
- `tests/` gồm `lab_fixture.py`, `test_front.py`, `test_lab_code.py`, `test_lab_code_hook.py`, `test_lab_docs.py`, `test_lab_gates.py`, `test_lab_html.py`, `test_lab_review_fixes.py`, `test_lab_vault.py`, `test_lint.py`, `test_paths.py`

### Kiểm chứng

- Trước khi chép mã, chạy `python3 -B -m unittest discover -s tests` trả mã 1 và `FAILED (errors=10)`. Thiếu các mô-đun `paper_front`, `paper_paths`, `lab_check` và `lint_harness`.
- Sau khi triển khai, `python3 -B scripts/lint_harness.py` in `Harness lint: 0 lỗi.` và trả mã 0.
- Chạy lại `python3 -B -m unittest discover -s tests` trên Python 3.12.3 đạt `Ran 149 tests`, `OK`. Mẫu xấu trong thư mục tạm làm lint trả mã 1 khi có đường dẫn kho ngoài, model sai chỗ, liên kết hỏng hoặc bắt lỗi thiếu nhãn. Các phép thử còn kiểm hợp đồng Zotero, Notebook, dữ liệu, vai trò và HTML.
- `snapshot` dùng thư mục cha của `lab/` làm gốc. Thử với tệp có thật nằm ngoài gốc qua đường dẫn tương đối và tuyệt đối, cùng mã cổng vượt ra ngoài, đều bị từ chối trước khi tạo đích.
- `python3 -B scripts/lab_check.py html templates/report-sample` in `lab_check: 0 errors, 0 warnings.` Chạy lại `metrics.py` trong bản sao tạm tái lập đúng từng byte của CSV. Hai tập lệnh shell đạt `bash -n`.
- Kiểm tra tệp UTF-8 với LF, không BOM. Phép thử ghi nguyên tử giữ bản cũ khi thay tệp thất bại và dừng khi có bản sao Drive.

### Quyết định và khác biệt

- Giữ nguyên 5.464 byte lịch sử Task 0 theo yêu cầu chỉ nối cuối. Phần này đã chứa đường dẫn kho ngoài và tên model. Lint chỉ miễn hai kiểm tra đó cho tiền tố khớp SHA-256 ban đầu, vẫn kiểm mọi dòng mới. Bảng sử dụng hiện hành nằm ở [docs/README.md](docs/README.md).
- Mã và tài liệu chép có ghi nguồn và ngày. Với 10 mẫu JSON và CSV, ghi từng dòng nguồn tại `templates/PROVENANCE.md` để giữ lược đồ, khóa, tiêu đề và số dòng. Đã bỏ BOM của CSV và cập nhật mã băm trong manifest.
- Dùng biến `AGM_EXE` hoặc tìm `agm.exe` trong PATH thay cho vị trí cá nhân. Không mang sang phần khởi chạy và kiểm thử điều phối riêng của Learning. Mỗi lần kiểm HTML chỉ đọc bảng số một lần cho các ô cùng nguồn.
- Giữ các kiểm thử hook có sẵn trong `lab_check.py`. Chuyển kiểm thử hợp đồng tài liệu sang lint mới. Bỏ `test_lab_roles.py` vì phụ thuộc `harness_routing` và danh sách model cũ ngoài phạm vi. Kiểm vai PI và bảng model qua `test_lab_docs.py` và `test_lint.py`.
- Dự án thử đặt trong thư mục tạm tại đây. Chỉ trong kiểm thử, cô lập dấu kho mã do môi trường gắn ngay ở gốc harness. Phép thử từ chối tạo lab trong kho mã vẫn chạy.

**Chưa làm / cần PI** — Chưa ghi ZIP vào thư mục sao lưu của kế hoạch vì nằm ngoài phạm vi ghi của brief. Các phần Task 2–6 chưa triển khai. Việc dọn dữ liệu thử Task 0 vẫn chờ PI.

### Task 1: kiểm lại trên Windows (Claude, 2026-12-19)
- Codex chạy test trong WSL: 149/149. Chạy lại trên Windows: 1 lỗi `test_paths.test_drive_relative_and_uri` vì Windows chuẩn hóa tên thư mục `study` thành `Study` (thư mục thật). Sửa test dùng thư mục không tồn tại `zz_paper_no_such_dir`; mã không đổi. Bài học: chạy test ở CẢ Windows và WSL.
- Sao lưu: `backup/harness-task1.zip` trong thư mục specs của đợt xây (ngoài vault) (tạo trước khi sửa test; sao lại sau khi agy review).
- PI đã chốt (2026-12-19): model Codex theo cấu hình máy (xem bảng ở docs/README.md); Task 0 đạt.

## Task 1 — đợt sửa

Ngày 2026-12-19, sau khi đối chiếu nhận xét của agy với luật và mã gốc.

- Khôi phục giới hạn của Trưởng lab, vai dự phòng, yêu cầu PI xử lý xác thực, quy định gói kết quả chỉ đọc và cách xử lý lỗi. Lint kiểm cả `captcha-human-boundary`.
- Lint phát hiện đường dẫn tuyệt đối, bảng sai định dạng và tiền tố Task 0 sai SHA-256. Giữ `SEC001` và `TRIAD001` vì lab giới hạn người xử lý tài liệu hạn chế và kết quả chưa công bố. Khi báo liên kết hỏng, lint giữ đích và che khóa API. Bỏ qua ba thư mục `__pycache__`, `.git`, `.venv`.
- Rút gọn ví dụ đường dẫn ở dòng 86 của nhật ký và trong chú thích của `lib/codex_profiles.py`. Giữ nguyên 5.464 byte đầu của Task 0, đã đối chiếu SHA-256.
- Bổ sung `drive_conflicts` để quét đệ quy, kiểm bản sao Drive ngay nơi ghi và kiểm vị trí `paper_paths.py`. Nêu rõ `write_atomic` chỉ dùng cho văn bản UTF-8.
- Khi cập nhật frontmatter, bỏ BOM, từ chối khóa trùng và giá trị có ký tự xuống dòng. Giữ nguyên số 0 đầu định danh có dấu nháy.
- Khôi phục kiểm thử vai trò và model đã ngừng dùng. Các kiểm thử mới tái hiện lỗi trước khi sửa. Kiểm tra lại qua CLI với tài liệu thiếu, hợp đồng sai, tiền tố bị đổi và mã bắt lỗi sai quy tắc.
- `python3 -B scripts/lint_harness.py` in `Harness lint: 0 lỗi.` và trả mã 0.
- `python3 -B -m unittest discover -s tests` trên WSL với Python 3.12.3 in `Ran 170 tests`, `OK` và trả mã 0.
- Đợt sửa xong (2026-12-19): lint 0 lỗi; 170 test xanh ở cả Windows và WSL (Claude chạy lại độc lập). Zip sao lưu tạo lại sau đợt sửa. Ghi chú còn mở: `write_atomic` chưa `fsync`; test tạo thư mục tạm trong `.harness` (nếu bị ngắt có thể để lại rác). Task 1 đóng.

## Task 2 — Workspace của một bài (2026-12-19)

- Thêm `scripts/paper_ws.py`, hai mẫu trong `templates/workspace/` và `tests/test_ws.py`. Cập nhật [hướng dẫn workspace](docs/WORKSPACE.md) với bố cục, bảng trường, mã kiểm tra và cách giữ hồ sơ lab tại dự án cũ.
- Lệnh `new` kiểm slug, từ chối ghi đè và tạo hồ sơ lab khi không có `project_root`. Lệnh `check` phát hiện xung đột Drive cả trong thư mục con. Chỉ chuỗi `public` chính xác mới cho `lane_of` trả về `public`.
- Khóa Zotero để trống gây cảnh báo `WS010`, riêng cảnh báo này không làm CLI trả mã lỗi. Kiểm với `strict=True` hoặc thiếu hẳn trường thì báo `WS001`. Hai mã `WS007` và `WS008` chưa dùng.

### Kiểm chứng trên WSL

- Viết kiểm thử trước. Lần đầu chạy `python3 -B -m unittest discover -s tests -p test_ws.py` trả mã 1, `FAILED (errors=1)` vì chưa có mô-đun `paper_ws`. Sau khi triển khai, cùng lệnh trả mã 0, `Ran 16 tests`, `OK`.
- Chạy thử CLI trong vault tạm từ thư mục khác. Kiểm tra đúng gốc vault, khóa có số 0 đầu, đường dẫn dự án có khoảng trắng, từ chối ghi đè và dừng khi có bản sao Drive. Thư mục dự án thử vẫn trống.
- `python3 -B scripts/lint_harness.py` in `Harness lint: 0 lỗi.` và trả mã 0.
- `python3 -B -m unittest discover -s tests` với Python 3.12.3 in `Ran 186 tests`, `OK` và trả mã 0.
- Giữ nguyên toàn bộ nhật ký trước Task 2. Chưa chạy trên Windows theo phân công. Không tạo workspace thật, không gọi dịch vụ ngoài.

## Task 2 — đợt sửa

Ngày 2026-12-19, sau khi đối chiếu review với kế hoạch Task 3–5.

- Thêm `duplicate_keys` và mã `WS011`. Khi khóa `lane` lặp, `load` áp dụng `unpublished` kể cả khi dòng cuối ghi `public`. Mã `WS012` báo thiếu tệp một lần.
- Ghi chuỗi trong nháy kép, xử lý dấu nháy và gạch chéo ngược khi đọc. Chặn ký tự tách dòng trong cả tên khóa lẫn giá trị khi cập nhật.
- Kiểm slug, tiêu đề, khóa Zotero và thư mục dự án trước khi tạo cây. Nếu khởi tạo lab hoặc ghi tệp thất bại, dọn riêng workspace vừa tạo. Giữ `sources/` rỗng để Task 5 tạo bản đồ nguồn.
- Kiểm kiểu của `title` và `next_action`, đường dẫn tuyệt đối và bản sao Drive ngay cạnh workspace. Theo quy ước mới, cả thiếu trường và khóa Zotero rỗng đều báo `WS010` khi kiểm thường, `WS001` khi kiểm nghiêm ngặt.
- Bổ sung `workspace_path`, `list_workspaces`, `lab_dir`, `collection_of`, `update_meta` và cập nhật [hướng dẫn workspace](docs/WORKSPACE.md).

### Kiểm chứng trên WSL

- Viết kiểm thử trước. Nhóm frontmatter và workspace trên mã cũ báo `Ran 54 tests`, `FAILED (failures=49, errors=8, skipped=1)`. Ca bổ sung cho tên khóa có ký tự tách dòng cũng thất bại trước khi sửa.
- Kiểm tra 37.449 chuỗi ngắn sau khi ghi và đọc lại, cùng 22 tên thiết bị Windows bị cấm. Thử CLI từ thư mục khác trong vault tạm. Khi sạch, `check` trả mã 0 và không in gì. Khi lặp khóa `lane`, lệnh trả mã 1 và báo `WS011`.
- `python3 -B scripts/lint_harness.py` in `Harness lint: 0 lỗi.` và trả mã 0.
- `python3 -B -m unittest discover -s tests` trên Python 3.12.3 in `Ran 208 tests`, `OK (skipped=1)` và trả mã 0. Có 207 ca đạt, bỏ qua một ca chỉ chạy trên Windows. Chưa chạy trực tiếp trên Windows.
- Giữ nguyên toàn bộ nội dung nhật ký trước đợt sửa, gồm 5.464 byte đầu của Task 0.
- Task 2 đóng (2026-12-19): lint 0 lỗi; 208 test xanh ở cả Windows và WSL (1 ca bỏ qua theo nền tảng), Claude chạy lại độc lập; agy review đã xử lý 4 lỗi chặn. Sao lưu: backup/harness-task2.zip (ngoài vault). Còn mở cho PI: nghĩa của lane unpublished với lệnh nb (chốt trước Task 5).

## Task 3 — Bảng theo dõi HOME.md (2026-12-19)

- Thêm `scripts/paper_home.py` và `tests/test_home.py`. Cập nhật [hướng dẫn workspace](docs/WORKSPACE.md) với cách tạo bảng, dấu sinh tự động và quy tắc giữ tệp viết tay.
- `build_home` xếp các bài theo hạn hợp lệ rồi theo slug. Bài sai hoặc thiếu hạn nằm chung ở cuối. Bảng vẫn hiển thị bài có lỗi, ưu tiên mã lỗi đầu tiên và hiện `WS010` nếu chỉ có cảnh báo thiếu khóa Zotero.
- `write_home` giữ nguyên tệp thiếu dấu sinh tự động, kể cả với `--force`. Thêm tham số kiểm tra tùy chọn cho `paper_paths.write_atomic` để HOME chỉ xét các bản sao liên quan ở gốc vault và mọi xung đột trong cây `workspace/`. Những nơi gọi khác vẫn dùng `check_drive`. Trước khi thay tệp, lệnh kiểm tra lại cả xung đột lẫn dấu sinh tự động.

### Kiểm chứng trên WSL

- Viết kiểm thử trước. Lần đầu chạy `python3 -B -m unittest discover -s tests -p test_home.py` trả mã 1, `FAILED (errors=1)` vì chưa có mô-đun `paper_home`. Sau khi triển khai và bổ sung hai ca thay đổi trong lúc ghi, cùng lệnh trả mã 0, `Ran 17 tests`, `OK`.
- Chạy CLI từ thư mục khác trong vault tạm. Ghi thành công trả 0, giữ tệp viết tay trả 1 và dừng do bản sao Drive trả 2. Đối chiếu 3.234 giá trị ngày với `date.fromisoformat`, tất cả đều khớp.
- `python3 -B scripts/lint_harness.py` in `Harness lint: 0 lỗi.` và trả mã 0.
- `python3 -B -m unittest discover -s tests` trên Python 3.12.3 in `Ran 225 tests`, `OK (skipped=1)` và trả mã 0. Có 224 ca đạt, bỏ qua `test_windows_project_root` vì chỉ chạy trên Windows.
- Giữ nguyên 16.671 byte nhật ký trước Task 3, gồm tiền tố Task 0. Chưa chạy trực tiếp trên Windows. Chỉ thử ghi HOME trong vault tạm.

## Task 3 — đợt sửa

Ngày 2026-12-19, sau hai lượt rà soát.

- Chỉ thay `HOME.md` nếu dấu sinh tự động chiếm trọn dòng ngay sau dòng đóng phần đầu tệp. Chấp nhận BOM UTF-8 và CRLF. Giữ tệp viết tay, tệp rỗng, thư mục và symlink kể cả khi dùng `--force`.
- Quét bản sao Drive qua symlink và tránh vòng lặp bằng cặp thiết bị và inode, hoặc đường dẫn thực trên Windows. Dùng chung `DRIVE_COPY` ở gốc vault để nhận bản sao hệ thống và tránh chặn nhầm `HOME (1) ghi chu.md`.
- Chọn `lab/reports/<id>/report.html` theo tên thư mục giảm dần, bỏ qua bản sao và dùng tên thư mục làm nhãn. Thoát ký tự trong ô và nhãn liên kết, chuẩn hóa khoảng trắng của hạn và định danh notebook.
- Cập nhật [hướng dẫn workspace](docs/WORKSPACE.md) về khoảng thời gian tiến trình ngoài có thể thay tệp trước `os.replace`, cách hook xử lý mã 1 và cách Task 6 đọc trực tiếp từng `WORKSPACE.md`.

### Kiểm chứng trên WSL

- Viết kiểm thử trước khi sửa. Trên mã cũ, nhóm HOME báo `Ran 32 tests`, `FAILED (failures=26, errors=2)` gồm cả các ca con. Kiểm thử quét qua symlink trong nhóm đường dẫn báo `FAILED (failures=1)`.
- Sau khi sửa, 32 ca HOME và 12 ca đường dẫn đều đạt. Thử thêm 3.906 chuỗi ghép từ dấu gạch chéo ngược, dấu phân cột, ngoặc vuông và chữ cái. Mọi hàng đều tách lại thành 7 ô.
- `python3 -B scripts/lint_harness.py` in `Harness lint: 0 lỗi.` và trả mã 0.
- `python3 -B -m unittest discover -s tests` với Python 3.12.3 in `Ran 241 tests`, `OK (skipped=1)` và trả mã 0. Có 240 ca đạt, chỉ bỏ qua `test_windows_project_root`. Các ca symlink đều chạy.
- Nhánh dùng `realpath` trên Windows đạt khi mô phỏng vòng lặp. Chưa chạy trực tiếp trên Windows vì sandbox chặn kết nối từ WSL và yêu cầu cấp quyền không thành công.
- Giữ nguyên 18.650 byte nhật ký trước đợt sửa, gồm 5.464 byte của Task 0. Chỉ thử ghi HOME trong vault tạm.
- Task 3 đóng (2026-12-19): lint 0 lỗi; 241 test xanh ở cả Windows và WSL (1 ca bỏ qua theo nền tảng), Claude chạy lại độc lập kèm thử trực tiếp (MARKER giữa tệp và trong frontmatter không bị ghi đè; tiêu đề có dấu đặc biệt vẫn ra bảng đúng). Hai lượt agy (neon: phá thử, hydrogen: người dùng) tìm 4 lỗi chặn, đã sửa. Cờ INCOMPLETE của codex-impl chỉ do nó thử chạy lệnh Windows trong sandbox (bị từ chối), công việc đã xong. Sao lưu: backup/harness-task3.zip (ngoài vault).
- Rà soát cuối + đợt vá (2026-12-19): hai báo cáo (Codex, agy) tại specs/final-out. Codex hết quota giữa đợt vá; việc đã xong gồm lane_state/front_problems, lab_dir, resolve_inside, fsync, HOME cảnh báo + HOME-GHI-CHU.md, kiểm gate_id, WS007/WS008/WS013, HTML002 siết, hai luật mới ở LAB-RULES; vault dọn thư mục lạ do lần chạy bị ngắt (.git/.codex/.aws/.agents rỗng và một bản sao tạm của test). Trạng thái: lint 0 lỗi, 262 test xanh ở Windows và WSL. Phá thử của agy (neon) tìm thêm các đường vượt còn mở (lane homoglyph/thụt lề/\x0b, UNC, hoa-thường NTFS ở snapshot, HTML002 CSS-escape/C0/SMIL), đã xác nhận bằng chạy thật; việc vá xếp ở brief-patch2, chờ Codex hết giới hạn sử dụng. KHÔNG sang Task 4 trước khi đợt vá 2 xanh.
- Đợt vá 2 xong (2026-12-19), do agy (Gemini, chế độ accept-edits có sandbox) cài đặt thay Codex đang hết quota; Claude chạy lại lint/test. Lần đầu 277 test, 1 lỗi (khóa `---` được VALID_KEY chấp nhận); agy sửa tiếp: khóa phải bắt đầu bằng chữ cái hoặc `_`. Kết quả: lint 0 lỗi; 278 test xanh ở Windows và WSL (1 ca bỏ qua theo nền tảng). Claude tự thử lại payload của agy: lane homoglyph/ZWSP/thụt lề sau khối/tab ---/\x0b/thiếu dòng đóng đều ra invalid; UNC (hai dạng), \\?\ và \mnt\d bị lab_dir từ chối; 12 payload HTML002 (C0 javascript, CSS escape, image-set, SVG set, imagesrcset, background, iframe srcdoc, svg+xml, meta refresh, form data) đều bị chặn; is_private_to_a_researcher không phân biệt hoa/thường (LAB/notes, INDEPENDENT, PI-READING). Chưa làm: junction NTFS chưa có test chạy thật trên Windows (chỉ kiểm bằng mã), fsync thư mục cha trên POSIX.
- Task 4 xong (2026-12-19): scripts/paper_zotero.py + tests/test_zotero.py (agy cài đặt, Claude chạy test; hai lượt phá thử agy neon/hydrogen, một đợt vá lớn và một sửa NUL). Lint 0 lỗi; 333 test xanh ở Windows và WSL. Thử với Zotero thật (collection _paper-test, ghi BibTeX vào thư mục tạm): list_items/meta_hash/is_preprint/normalize_tag đúng; add_doi với DOI giả báo lỗi (ok:true vẫn bị chặn); DOI hợp lệ có sẵn trả khóa cũ; find_collection khớp chính xác; create_collection ngoài allow-list bị từ chối, tên đã có trả khóa cũ không tạo trùng; export_bib dùng API cục bộ theo itemKey (1 mục, LF, không BOM), collection không tồn tại giữ nguyên tệp cũ. PHÁT HIỆN: `zotero-cli export --format bibtex` hỏng (trả ok:true kèm câu lỗi trong data.bibliography); `add doi` với DOI không tồn tại trả ok:true mã thoát 0 (text "DOI not found on CrossRef"); collection không tồn tại ở API cục bộ vẫn HTTP 200; `limit=1` của API BibTeX theo collection trả rỗng vì tính cả tệp đính kèm. Chưa làm: create_collection thật (chưa cần, đợi Task 7); dọn dữ liệu thử Task 0 vẫn chờ PI đồng ý riêng.

## Chính sách git

Ngày 2026-12-19, áp dụng cho kho công khai ở gốc vault.

- `new_workspace` ghi nguyên tử `.gitignore` chứa `*` trước khi tạo hồ sơ, kể cả khi dùng `project_root` và giữ hồ sơ ở dự án ngoài vault.
- `init_vault` tìm kho gần nhất từ dự án. Trong kho, chỉ tạo `lab/` khi `git check-ignore` xác nhận bỏ qua cả dự án và `lab/`. Giữ dấu `/` khi kiểm thư mục dự án đã có để Git xét cả quy tắc riêng của bài. Dừng nếu không kiểm được. Loại biến môi trường có thể trỏ Git sang cây khác.
- Thêm `GIT001` và `GIT002` cho quy tắc bỏ qua và xuống dòng ở gốc vault. Cập nhật [hướng dẫn Git](docs/WORKSPACE.md#git) và [hồ sơ lab](docs/LAB-VAULT.md). Thay tên đề tài chưa công bố trong tài liệu và kiểm thử Zotero bằng ví dụ trung tính.

### Kiểm chứng trên WSL

- Trước khi sửa, 10 trong 12 ca hồ sơ lab gặp lỗi khi vault có kho Git. Các ca mới về Git, thứ tự ghi tệp và hai mã lint đều phát hiện thiếu sót trên mã cũ.
- Kiểm thử dùng Git thật chỉ chạy `check-ignore` trong kho rỗng tối thiểu do kiểm thử dựng dưới thư mục tạm trong `.harness`. Vì giới hạn lệnh và phạm vi ghi, không chạy `git init` hay tạo kho ngoài `.harness`. Cấu hình Git toàn cục và hệ thống của tiến trình con đều trỏ tới `os.devnull`.
- `python3 -B scripts/lint_harness.py` báo 0 lỗi với vault thật. `python3 -B -m unittest discover -s tests` trên Python 3.12.3 chạy 347 ca, 346 đạt và chỉ bỏ qua `test_windows_project_root`. Cả 11 ca trong `test_git_policy.py` đều đạt.

## Sửa trước khi công khai

Ngày 2026-12-21, chuẩn bị bản công khai của vault Academic.

- Ẩn đường dẫn thiết kế, thông tin tài khoản và định danh thử trong Task 0. Thay khóa thật bằng khóa giả trong toàn bộ kiểm thử Zotero, giữ cả trường hợp viết thường và khóa thiếu ký tự. Các xác nhận giữ nguyên tiền tố trong những đợt trước áp dụng cho bản cũ. Bản công khai khóa lại 44 dòng đầu, gồm 5.305 byte UTF-8 với LF. `SEC001` quét cả tiền tố trước khi kiểm SHA-256.
- Khi tạo hồ sơ, kiểm nguồn và mẫu Git ở cả thư mục dự án và `lab/`, kể cả khi chưa tạo. Chỉ chấp nhận quy tắc từ `.gitignore` trong cây làm việc. Từ chối nếu chỉ mục đã có tệp bên trong. Lint kiểm thứ tự quy tắc, hiệu lực bỏ qua, thuộc tính xuống dòng và tệp riêng trong chỉ mục qua `GIT001`–`GIT004`.
- Thêm `paper_home.py sample` dùng hai workspace giả, một lỗi `WS005` và liên kết tương đối. Chỉ thay tệp có dấu bản mẫu. Chuẩn hóa đường dẫn cho `lab_check.py` trên WSL. Cập nhật luật kho công khai, phạm vi bảo vệ của workspace và cách xuất BibTeX qua API cục bộ.

### Kiểm chứng trước khi công khai

- Viết kiểm thử trước khi sửa. Mã cũ bỏ qua bí mật trong tiền tố, chấp nhận nguồn bỏ qua riêng của máy, bỏ sót phủ định và tệp riêng trong chỉ mục. Các ca kiểm HOME mẫu, đường dẫn Windows và hướng dẫn mới cũng chưa đạt.
- Kiểm thử Git dùng kho tạm trong `.harness`, gồm cả worktree có tệp `.git`. Chỉ kiểm đọc trên kho thật. Đã thử lệnh tạo mẫu với `--out` trong thư mục tạm, không tạo mẫu ở gốc vault.
- Trên WSL với Python 3.12.3, `python3 -B scripts/lint_harness.py` báo 0 lỗi. `python3 -B -m unittest discover -s tests` chạy 367 ca, 366 đạt, chỉ bỏ qua `test_windows_project_root` vì dành riêng cho Windows.
- Kiểm tra cuối trước khi công khai (2026-12-21): hai lượt Codex + agy song song trên đúng tập tệp sẽ công khai. Lượt 1 tìm 6 lỗi chặn (tệp/symlink ngay dưới workspace/, HOME thật có đường dẫn máy, dữ liệu phiên của plugin trong .obsidian, is_git_ignored tin cấu hình toàn cục, GIT001 cắt khoảng trắng và bỏ qua phủ định, định danh thật trong Task 0 và test); đã sửa. Lượt 2: không còn lỗi chặn. Claude bổ sung ignore bản sao xung đột Drive ở gốc vault. Kết quả: 77 tệp, lint 0 lỗi, 367 test đạt ở Windows và WSL, quét không còn định danh thật/email/bí mật/tên đề tài. Còn mở (không chặn): cảnh báo khi project_root nằm trong vùng git chưa bảo vệ; PI xác nhận quyền phân phối mã thư viện có ghi nguồn sao chép.
- Công khai mã harness (2026-12-21): PI đồng ý; tạo commit gốc mới (không nối lịch sử cũ) từ đúng tập tệp đã kiểm, email noreply chỉ cho kho này, force-push có lease gắn với commit cũ; GitHub còn đúng 1 commit. Commit cũ vẫn mở được qua SHA đến khi GitHub dọn (PI tự quyết việc nhờ GitHub Support).
- Dọn dữ liệu thử Task 0 (2026-12-21, PI đồng ý): đã xóa notebook thử trên NotebookLM (kèm hai nguồn trùng). Collection thử và mục thử trong Zotero CHƯA xóa được vì Zotero đang tắt (lệnh ghi báo từ chối kết nối); làm lại khi PI mở Zotero.

## Nguồn và ghi chú bài báo cho từng workspace

Ngày 2026-12-21, nhánh `feat/workspace-sources`, theo đặc tả `docs/specs/2026-12-21-workspace-sources-design.md` và kế hoạch cài đặt đi kèm.

- Lệnh mới `paper_ws.py sources <slug>` đọc cây collection Zotero qua API cục bộ chỉ đọc, lấy citekey Better BibTeX, sinh `sources/refs.bib`, `sources/citekeys.json`, ghi chú `literature/papers/@<citekey>.md`, `literature/SOURCES.md` và `literature/papers.base`. Mặc định chạy thử, chỉ ghi khi có `--apply`. Ghi chú nhận diện theo `zotero_key`, giữ nguyên thân và khóa PI tự thêm.
- Thêm `WS014`–`WS016`, chặn `export_bib` ở workspace đã quản lý nguồn, `citecheck` dùng cả cây collection. Khóa ranh giới Notebook cho `literature/` và ba tệp `sources/` bằng `SOURCES_RULE`.

### Kiểm chứng

- Hai vòng phản biện Codex + agy trên mã. Vòng 1: Codex 7 lỗi chặn (hoán đổi citekey, phục hồi sau ngắt, cửa sổ ghi đè chỉnh sửa của PI, liên kết từng tệp, bài rời cây đổi khóa, `sync_id` thiếu chỉ mục, danh tính mục API), agy 4 lỗi chặn (kiểm `lane` trong danh sách, Obsidian lưu lại thuộc tính, kiểm Drive mọi cấp, lỗi HTTP 404 của Better BibTeX báo nhầm). Vòng 2: cả hai cùng phát hiện một hồi quy mới ở kiểm `lane`, Codex thêm thời điểm chụp tệp đầu ra và cô lập test mạng. Mọi lỗi đã sửa có test đỏ trước, xanh sau; ba trường hợp giữ nguyên có lý do ghi trong sổ phiên.
- Trên Windows và WSL (Python 3.12.3), `lint_harness.py` báo 0 lỗi. `unittest discover` chạy 464 ca, chỉ còn 4 lỗi sẵn có của việc Task 5 chưa commit (`test_nb.py`, `test_lint.py`).
- Chạy thử chỉ đọc với Zotero thật: đọc được cây collection của workspace seminar, dừng đúng ở bước citekey với thông báo cài Better BibTeX, không tạo tệp nào. Còn chờ: PI cài Better BibTeX, thử sáu mục tiên quyết của đặc tả, chạy `--apply` cho workspace seminar.

## Mẫu báo cáo đánh giá mô hình

Ngày 2026-12-22. PI muốn báo cáo trực quan hơn, hình đơn giản và ít tốn token.

- Thêm `templates/report-model/` dùng dữ liệu giả. `build_report.py` tính NSE, KGE, PBIAS, đỉnh lũ, Q95, vẽ bốn hình SVG và một bảng, điền số đã đánh dấu, ghi manifest. Agent chỉ viết lời.
- Thêm cảnh báo `HTML008W` khi manifest khai `report_type: "model-evaluation"` mà thiếu một trong năm hình. Báo cáo cũ không khai thì không đổi. Luật cấm mã chạy `HTML002` giữ nguyên.
- Bỏ nút chuyển giai đoạn đã dự tính, vì đặt hai giai đoạn cạnh nhau dễ so hơn.

### Kiểm chứng

- NSE, KGE, PBIAS khớp phép tính riêng bằng NumPy. agy đọc lại độc lập, chỉ ra trục thiếu nhãn, ngày vắng dòng bị nối liền, điểm đơn lẻ không hiện, lưu lượng 0 bị bỏ không báo. Đã sửa, có test. `test_report_model.py` có 10 ca, đạt trên Windows và WSL. Cả bộ 474 ca chỉ còn 4 lỗi sẵn có của việc chưa commit (`test_nb.py`, `test_lint.py`).

## Hoàn thiện lõi và cầu nối Project (Phương án 1)

Ngày 2026-12-31, triển khai theo đặc tả `docs/specs/2026-12-31-obsidian-research-hub-design.md`.

- **Pha 1 (lõi):** hoàn thiện `scripts/paper_nb.py` (cổng hai lớp `unpublished`, chặn URL/IP nội bộ/cloud cá nhân, chống trùng URL sau timeout, allowlist 5 lệnh `nlm`, che bí mật trước khi cắt lỗi); đồng bộ 3 điều khoản bảo vệ trong `docs/ZOTERO-NOTEBOOK.md` và `scripts/lint_harness.py`; bổ sung thử lại ngắn trên Windows khi đổi tên thư mục tạm trong `lab_gates.py`. Thêm CLI thống nhất `scripts/paper.py`, `bin/paper`, `bin/paper.ps1`, `scripts/paper_sync.py`, skill `skills/paper-workspace/SKILL.md`, hướng dẫn `HUONG-DAN.md` ở gốc vault và `tests/test_cli.py`.
- **Pha 2 (cầu nối Project Cách 1):** mở rộng `paper_ws.py` thêm giai đoạn `explore`, trường `selected_results` (`WS017`) và ưu tiên `lab/` tại workspace Obsidian (giữ tương thích dự án cũ có `project_root/lab/`); mở rộng `lab_gates.py` và `lab_check.py` hỗ trợ `external_roots` khai báo tường minh trong `lab.json`; thêm `scripts/paper_project.py` (`init`, `attach`, `select`), mẫu `templates/project/` và `tests/test_project.py`.
- **Pha 3 (tài liệu gọn):** thêm `docs/EXPERIMENTS-CODE.md`, `docs/REVISION.md`, `docs/HYPERRESEARCH-OPTIONAL.md`; cập nhật `docs/README.md`, `docs/WORKSPACE.md`, `ACADEMIC.md` và `docs/ARCHITECTURE.md`. Bốn skill vẽ hình chuyên ngành (kèm preset tạp chí Springer) đặt ở cấp máy để giữ `.harness` nhẹ.
- **Đồng bộ script lint & test:** bổ sung mẫu `templates/project/check_project.py` và `templates/project/test_smoke.py`; `paper project init/attach/sync/check` tự đồng bộ `scripts/check_project.py`, tạo `test_smoke.py` khi chưa có test, thêm `results/` vào `.gitignore` (không ghi đè tệp viết tay); bổ sung `paper sync --projects` và `paper test`.

## Lộ trình bước (`WORKFLOW.md`), nhịp 4 chặng và nhật ký phiên — Đợt 1

Ngày 2027-01-01, triển khai theo đặc tả `docs/specs/2027-01-01-workflow-research-partner-design.md` đã chốt với PI.

- Thêm `templates/workflow-presets.json` (3 preset: `modeling-hydro-climate`, `empirical-analysis`, `systematic-review`) và `templates/step-note.md` (biên bản 4 chặng).
- Thêm `scripts/paper_workflow.py` và nối vào `scripts/paper.py` qua `paper workflow <presets|init|show|step|set|revise>` và `paper session`.
- Cập nhật `scripts/paper_sync.py`, `scripts/paper_project.py` và `templates/project/PROJECT-AGENTS.md` để hiển thị bước workflow hiện tại mà không tự sửa `stage` hay thay thế `G1–G5`.
- Thêm `docs/WORKFLOW.md`, cập nhật `rules/LAB-RULES.md`, `docs/README.md`, `docs/LAB-VAULT.md`, `docs/ARCHITECTURE.md`, `HUONG-DAN.md`, đăng ký `docs/WORKFLOW.md` trong `scripts/lint_harness.py` và thêm `tests/test_workflow.py`.
- Để dành Đợt 2 (vai `lit-researcher` tìm nguồn công khai qua `gemini-api`, quy trình đối chiếu 2 pha và cập nhật bảng model) chờ PI duyệt sau khi nghiệm thu Đợt 1.

## Sửa đường dẫn WSL trong `check_project.py` và hoàn tất Đợt 2 (`lit-researcher`)

Ngày 2027-01-01, sau khi PI duyệt Đợt 1 và yêu cầu khắc phục lỗi WSL cùng triển khai Đợt 2.

- Sửa `templates/project/check_project.py` tự chuyển đường dẫn ổ Windows sang dạng WSL khi chạy trên POSIX (`_local_path`), xử lý dứt điểm 2 lỗi `test_project.py` trong WSL.
- Thêm vai `lit-researcher` (`gemini-api`, ngoài nhóm tin cậy nội bộ) vào `rules/LAB-RULES.md`, `scripts/lint_harness.py` (`LAB_ROLES`), cập nhật bảng model duy nhất trong `docs/README.md` (7 dòng) và mở rộng `PLINT001` kiểm cả tác nhân nghiên cứu sâu.
- Thêm `scripts/paper_research.py` (đóng mặc định, chỉ nhận câu hỏi công khai ngắn, cấm tệp/stdin/đường dẫn nội bộ, sổ hạn mức ngày `lab/gemini-usage.md`, xuất ứng viên `sources/scout-<topic>.md` không tự nạp Zotero/NotebookLM), nối vào `scripts/paper.py` qua `paper research`.
- Cập nhật `docs/ZOTERO-NOTEBOOK.md` (quy trình đối chiếu 2 pha), `docs/HYPERRESEARCH-OPTIONAL.md`, `docs/DATA-BOUNDARIES.md`, `docs/LAB-VAULT.md`, `docs/ARCHITECTURE.md`, `HUONG-DAN.md` và thêm `tests/test_research.py`.
