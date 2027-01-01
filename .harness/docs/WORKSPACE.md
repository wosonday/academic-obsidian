# Workspace của một bài

Mỗi bài có một thư mục `workspace/<slug>/` trong vault Academic. Chạy các lệnh sau từ `.harness/` với Python 3.11 trở lên. Trên Windows, dùng `python` hoặc `py -3` thay cho `python3`.

```sh
python3 -B scripts/paper_ws.py new mua-2026 --title "Biến động lượng mưa năm 2026"
python3 -B scripts/paper_ws.py check mua-2026
```

Có thể thêm `--collection K` để ghi khóa Zotero và `--project-root P` để dùng dự án sẵn có. Lệnh `new` kiểm tra đầu vào trước khi tạo thư mục. Nếu ghi thất bại, lệnh dọn cây workspace vừa tạo và báo lỗi. Lệnh từ chối ghi đè cả thư mục trống.

- Slug dài từ 1 đến 40 ký tự, gồm chữ thường từ `a` đến `z`, chữ số và dấu `-`. Ký tự đầu và cuối phải là chữ hoặc số. Tránh các tên thiết bị Windows bị cấm gồm `con`, `prn`, `aux`, `nul`, `com1` đến `com9` và `lpt1` đến `lpt9`.
- Tiêu đề phải có nội dung. Khóa Zotero được để trống hoặc gồm đúng 8 ký tự A–Z hay 0–9.
- Khi chỉ định `project_root`, dùng đường dẫn tuyệt đối Windows hoặc POSIX tới một thư mục hiện có. Bỏ hẳn tùy chọn này nếu muốn tạo hồ sơ lab tại workspace.

## Bố cục

```text
Academic/
  .harness/
  .gitignore
  .gitattributes
  HOME.md
  CLAUDE.md
  AGENTS.md
  workspace/<slug>/
    .gitignore
    WORKSPACE.md
    PAPER.md
    CLAUDE.md
    AGENTS.md
    sources/
      refs.bib
      citekeys.json
    literature/
      SOURCES.md
      papers.base
      papers/@<citekey>.md
    draft/
    lab/
      decisions/
      gates/
      notes/
      reports/<id>/report.html
      learning/
      HANDOFF.md
      lab.json
```

- `new` tạo `WORKSPACE.md` để theo dõi tiến độ và `PAPER.md` để ghi quy tắc riêng. Đặt bản thảo trong `draft/`.
- Lúc mới tạo, `sources/` là thư mục rỗng. Task 5 quy định lược đồ và tạo `sources/sources-map.json`. Lệnh `zotero-cli export --format bibtex` hiện hỏng. Để tạo `sources/refs.bib`, dùng `export_bib` trong `scripts/paper_zotero.py` qua API cục bộ chỉ đọc của [Zotero](ZOTERO-NOTEBOOK.md).
- Workspace có `zotero_collection` dùng `paper_ws.py sources` để sinh `sources/refs.bib`, `sources/citekeys.json` và thư mục `literature/`. Xem mục [Nguồn và ghi chú bài báo](#nguồn-và-ghi-chú-bài-báo).
- `HOME.md` tổng hợp công việc ở Task 3. Các tệp `CLAUDE.md` và `AGENTS.md` do bước đồng bộ ở Task 6 sinh ra.

### Vị trí hồ sơ lab

Khi không có `project_root`, lệnh `new` gọi `lab_gates.init_vault` ngay tại workspace để tạo [hồ sơ lab](LAB-VAULT.md). Khi có `project_root`, lệnh chỉ ghi đường dẫn vào phần đầu `WORKSPACE.md`. Các công cụ kiểm cổng dùng thư mục cha của `lab/` làm gốc dự án.

Với dự án có sẵn ngoài vault, đặt `project_root` trỏ đến thư mục dự án đó. Giữ nguyên `lab/` và `code/` tại đó. Không tạo thêm `lab/` trong workspace. Giữ `lane: unpublished` ở G1. Chỉ tra cứu bài đã công bố của người khác qua danh sách tin cậy. Tuyệt đối không gửi nội dung của dự án lên Notebook.

## Nguồn và ghi chú bài báo

Lệnh `python3 -B scripts/paper_ws.py sources <slug>` đọc cây collection Zotero của bài, kể cả collection con, qua API cục bộ chỉ đọc. Lệnh cần Better BibTeX để có citekey. Mặc định lệnh chỉ in kế hoạch. Thêm `--apply` để ghi.

| Tệp | Chủ sở hữu | Nội dung |
|---|---|---|
| `sources/refs.bib` | Lệnh | BibTeX của mọi bài trong cây, khóa là citekey Better BibTeX. Bài đã rời cây mà bản thảo còn trích vẫn được giữ để biên dịch, kèm cảnh báo không đạt G4. |
| `sources/citekeys.json` | Lệnh | Ảnh chụp `item key → citekey`, ngày thấy lần đầu và `sync_id`. |
| `literature/papers/@<citekey>.md` | PI, trừ khóa máy | Ghi chú đọc. Lệnh chỉ cập nhật khóa máy trong phần đầu tệp. Thân tệp, `read_status` và khóa PI tự thêm được giữ nguyên. |
| `literature/SOURCES.md` | Lệnh | Bài theo chương, nơi trích trong `draft/` và `manuscript_path`, khóa lạ, bài retracted, DOI trùng. |
| `literature/papers.base` | PI | Bảng Obsidian Bases. Lệnh chỉ tạo khi chưa có. |

Ghi chú được nhận diện theo `zotero_key`, không theo tên tệp. Khi Better BibTeX đổi citekey của một bài đã có trong `citekeys.json`, lệnh dừng và liệt kê nơi bản thảo còn trích khóa cũ.

- `--apply`: ghi theo thứ tự `citekeys.json`, ghi chú, `papers.base`, `refs.bib`, `SOURCES.md`.
- `--accept-rekey ITEM ...`: `ITEM` là khóa mục Zotero 8 ký tự, không phải citekey. Chấp nhận citekey mới của các mục nêu tên rồi đổi tên ghi chú. Sửa trích dẫn trong bản thảo bằng tay.
- `--rebind`: đổi sang `zotero_collection` mới. Ghi chú của collection cũ được giữ với `in_collection: false`.
- `--adopt-refs`: thay `sources/refs.bib` do `export_bib` tạo trước đây.

Các cờ trên không tự ghi nếu thiếu `--apply`. Khi workspace đã có `citekeys.json` hoặc ghi chú mang `zotero_key`, `export_bib` từ chối ghi `refs.bib`.

## Git

Vault Academic dùng một kho GitHub công khai ở gốc. Chỉ dùng `git add` với đường dẫn tường minh. Không bao giờ dùng `git add -f` hoặc chạy `git add .` ở gốc vault. Quy tắc bỏ qua không bảo vệ tệp đã được Git theo dõi.

- Hai dòng `/workspace/*` và `/workspace/*/` trong `.gitignore` ở gốc bảo vệ cả thư mục bài, tệp rời và liên kết ngay dưới `workspace/`. Khi tạo bài, `new` ghi thêm `workspace/<slug>/.gitignore` chứa dòng `*` trước khi tạo hồ sơ. Quy tắc này chỉ áp dụng trong workspace. Nó không bảo vệ `project_root` ngoài vault. Kho chứa dự án đó phải tự thiết lập quy tắc bỏ qua và kiểm tra các tệp đang được theo dõi.
- Hai dòng `/HOME.md` và `/HOME-GHI-CHU.md` giữ riêng bảng tiến độ thật và ghi chú của PI. Chỉ công khai `HOME-sample.md` với dữ liệu giả. Chạy `python3 -B scripts/paper_home.py sample` trong `.harness/` để tạo mẫu ở gốc vault. Dùng `--out <đường dẫn>` để chọn tệp khác. Lệnh chỉ ghi đè tệp có dấu bản mẫu ở dòng đầu. Các liên kết tương đối minh họa cấu trúc của một vault giả.
- Trong `.obsidian/`, danh sách cho phép chỉ gồm bốn tệp cấu hình chung `app.json`, `appearance.json`, `core-plugins.json` và `community-plugins.json`. Git bỏ qua trạng thái phiên và thư mục plugin. Các tệp hướng dẫn `CLAUDE.md` và `AGENTS.md` ở gốc có thể đưa lên kho sau khi rà soát.

Trong kho Git, `init_vault` chỉ tạo `lab/` nếu cả thư mục dự án và `lab/` được bỏ qua theo quy tắc từ `.gitignore` trong cây làm việc và không chứa tệp đang được theo dõi. Quy tắc toàn cục hoặc `.git/info/exclude` riêng của máy không đủ. Nếu thiếu Git, lệnh lỗi hoặc quá 20 giây, thao tác dừng trước khi tạo hồ sơ. Ngoài kho Git, không cần bước kiểm tra này.

Từ gốc vault, xem nguồn và mẫu đang áp dụng bằng các lệnh sau. Mẫu bắt đầu bằng `!` là phủ định. Giữ dấu `/` cuối tên thư mục chưa tạo để Git xét quy tắc dành riêng cho thư mục.

```sh
git check-ignore -v --no-index -- workspace/bai-mau/ workspace/bai-mau/lab/
git ls-files -- workspace/bai-mau
```

Trước mỗi lần push, chạy `python3 -B scripts/lint_harness.py` từ `.harness/`. Khi có `.git` ở gốc vault, lint kiểm các quy tắc dưới đây. Cần Git trong PATH để kiểm hiệu lực thực tế và chỉ mục.

| Mã | Điều cần kiểm tra |
|---|---|
| `GIT001` | Có dòng `/workspace/*` đúng từ đầu dòng, không có phủ định phía sau làm lộ bài hoặc tệp rời. |
| `GIT002` | Có `* text=auto eol=lf` hoặc `* text eol=lf` trong `.gitattributes`, không ghi đè `eol` cho `*` ở dòng sau. |
| `GIT003` | Chỉ mục không chứa đường dẫn dưới `workspace/`, `HOME.md` hay `HOME-GHI-CHU.md`, kể cả biến thể hoa thường. |
| `GIT004` | Có đủ hai dòng bỏ qua HOME thật và ghi chú riêng, cả hai đều có hiệu lực. |

## Bảng theo dõi HOME.md

Từ `.harness/`, chạy `python3 -B scripts/paper_home.py write` để tạo hoặc cập nhật `HOME.md` ở gốc vault. Phần đầu tệp ghi `harness`, `vault`, danh sách `workspaces` và ngày `updated`. Mỗi mục có `slug`, `path`, `lane` và `stage`.

Bảng lấy dữ liệu từ `workspace/<slug>/WORKSPACE.md`. Nhấn tên bài để mở tệp và sửa `next_action` tại đó. Bảng bỏ khoảng trắng hai đầu hạn trước khi kiểm tra và hiển thị. Hạn theo dạng `YYYY-MM-DD` được xếp từ sớm đến muộn. Các bài cùng hạn xếp theo slug. Bài thiếu hạn hoặc có hạn sai định dạng nằm chung ở cuối, cũng xếp theo slug.

- Cột Zotero/NB hiển thị khóa collection hoặc `-` và thêm `NB` khi `notebook_id` có nội dung sau khi bỏ khoảng trắng hai đầu. Nếu thiếu hoặc sai `lane`, bảng dùng `unpublished`.
- Bài có lỗi vẫn hiện trong bảng. Cột việc tiếp theo kèm mã lỗi đầu tiên, chẳng hạn `⚠ WS001`. Nếu chỉ thiếu khóa Zotero, bảng hiện cảnh báo `⚠ WS010`.
- Cột **HTML gần nhất** liên kết đến `lab/reports/<id>/report.html` trong workspace hoặc tại `project_root` nếu đã khai báo. Lệnh xét các thư mục con trực tiếp của `reports/` theo tên giảm dần, lấy thư mục đầu tiên có tệp `report.html` và dùng `<id>` làm nhãn. Lệnh bỏ qua tệp HTML đặt thẳng trong `reports/`, tệp lạ và các bản sao Drive. Khi không có báo cáo phù hợp, ô này hiện `-`.

### Điều kiện ghi HOME.md

Lệnh tạo tệp khi chưa có `HOME.md`. Với tệp đã có, lệnh chỉ thay toàn bộ nội dung nếu dòng đầu là `---` và dấu `<!-- generated by paper home -->` chiếm trọn dòng ngay sau dòng `---` đóng phần đầu tệp. Lệnh chấp nhận BOM UTF-8 đầu tệp và xuống dòng CRLF, ghi lại bằng LF và bỏ BOM. Cảnh báo ngay dưới tiêu đề nhắc rằng chỉnh tay sẽ mất. Lưu ghi chú riêng trong `HOME-GHI-CHU.md`, tệp này không bao giờ bị lệnh ghi. Tệp rỗng, thư mục và liên kết tượng trưng mang tên `HOME.md` đều được giữ nguyên.

Lệnh dừng ghi khi có bản sao của `HOME.md`, `CLAUDE.md`, `AGENTS.md`, `.harness` hoặc `workspace` ở gốc vault. Trong cây `workspace/`, lệnh kiểm tra mọi bản sao Drive, kể cả trong thư mục liên kết, và tránh duyệt vòng lặp. Quy tắc chung `paper_paths.DRIVE_COPY` yêu cầu sau ` (N)` là dấu chấm hoặc hết tên. Nhờ vậy `HOME (1).md` chặn ghi còn `HOME (1) ghi chu.md` vẫn được coi là ghi chú riêng. Bản sao trong `project_root/lab/reports/` bên ngoài cây này chỉ bị loại khi chọn báo cáo.

### Giới hạn và hook

- Giữa lần kiểm tra cuối và `os.replace`, tiến trình ngoài vẫn có thể sửa hoặc tạo tệp đích. Việc bổ sung khóa trong `.paper/` được hoãn đến sau pilot.
- `--force` được thiết kế để vẫn giữ tệp viết tay. Lệnh trả mã `0` khi ghi thành công, `1` khi bỏ qua vì viết tay và `2` khi gặp xung đột Drive hoặc lỗi ghi. Hook coi mã `1` là bỏ qua bình thường và báo lỗi khi nhận mã `2`.
- `paper_front.parse_front` không đọc được danh sách `workspaces:` trong `HOME.md`. Ở Task 6, đọc trực tiếp từng `workspace/<slug>/WORKSPACE.md` bằng `paper_ws.load`.

## Trường trong WORKSPACE.md

Mỗi khóa xuất hiện một lần giữa hai dòng `---`. Mỗi giá trị phải nằm trên một dòng. Khi ghi chuỗi trong nháy kép, viết `\\` cho một dấu gạch chéo ngược và `\"` cho dấu nháy kép. Bọc định danh như `"00123456"` trong nháy kép để giữ số 0 đầu. Khi đọc chuỗi trong nháy đơn, hai dấu nháy đơn liền nhau biểu thị một dấu nháy đơn.

```yaml
title: "Mô hình \"SWAT\": #1 tại O'Brien"
next_action: 'Đọc bài của O''Brien'
zotero_collection: "00123456"
```

| Trường | Yêu cầu | Ý nghĩa |
|---|---|---|
| `paper_id` | Bắt buộc | Slug trùng tên thư mục của bài. |
| `title` | Bắt buộc | Tên bài, chuỗi có nội dung. |
| `lane` | Bắt buộc | Mặc định `unpublished`. Giá trị còn lại là `public`. |
| `stage` | Bắt buộc | Bắt đầu ở `idea`, sau đó dùng `explore`, `G1`, `G2`, `G3`, `G4`, `submitted` hoặc `revision`. |
| `next_action` | Bắt buộc | Chuỗi có nội dung mô tả việc cần làm tiếp theo. |
| `zotero_collection` | Bắt buộc | Khóa gồm 8 ký tự A–Z hoặc 0–9. Khi chưa có khóa, ghi `""`. |
| `project_root` | Tùy chọn | Đường dẫn tuyệt đối Windows hoặc POSIX tới thư mục dự án hiện có. |
| `zotero_collection_name` | Tùy chọn | Tên hiển thị của collection Zotero. |
| `csl_style` | Tùy chọn | Kiểu trích dẫn CSL. |
| `target_journal` | Tùy chọn | Tạp chí dự kiến gửi bài. |
| `deadline` | Tùy chọn | Hạn hoàn thành hoặc nộp bài theo `YYYY-MM-DD`. |
| `notebook_id` | Tùy chọn | Định danh notebook của bài. |
| `notebook_backend` | Tùy chọn | Kênh nạp nguồn, `nlm` hoặc `google-mcp`. |
| `manuscript_path` | Tùy chọn | Đường dẫn tới bản thảo chính. |
| `code_repo` | Tùy chọn | Vị trí kho mã. |
| `results_bundle` | Tùy chọn | Vị trí gói kết quả chỉ đọc. |
| `selected_results` | Tùy chọn | Danh sách `exp-id` PI đã chọn đưa vào G3/G4 và bản thảo (cầu nối `paper project select`). |

### Quyền dùng Notebook

- `lane: unpublished` là chế độ chặt nhất. Notebook chỉ nhận bài đã công bố của người khác qua danh sách tin cậy. Không bao giờ gửi nội dung của bài này, kể cả `draft/`, `lab/`, `results_bundle`, `code_repo`, `project_root`, prompt hay dữ liệu chưa công bố. Không gửi `literature/`, `sources/refs.bib`, `sources/citekeys.json` hay `sources/sources-map.json` lên Notebook, kể cả trích đoạn trong câu hỏi.
- `lane: public` nghĩa là bài của workspace đã công bố. Vẫn áp dụng cùng danh sách tin cậy.
- Nếu `lane` thiếu, sai giá trị, trùng khóa hoặc có dòng mơ hồ liên quan đến `lane`, trạng thái là `invalid`. Chặn mọi lệnh `nb` đến khi sửa metadata.

Cả hai chế độ đều yêu cầu DOI hợp lệ hoặc nhãn `verified-public` do PI gắn và không có nhãn cấm. Xem [chính sách Notebook](ZOTERO-NOTEBOOK.md) và [ranh giới dữ liệu](DATA-BOUNDARIES.md).

## Hàm dùng chung cho Task 3–6

Trong `paper_ws.py`, `root` là gốc vault Academic và `ws` là thư mục của một bài.

| Hàm | Kết quả |
|---|---|
| `workspace_path(root, slug)` | Kiểm tra slug và trả đường dẫn `workspace/<slug>` trong vault. |
| `list_workspaces(root)` | Liệt kê các thư mục con trực tiếp của `workspace/` có `WORKSPACE.md`, sắp theo tên và bỏ qua bản sao Drive. |
| `load(ws)` | Đọc các trường, trả `{}` nếu thiếu tệp. Giữ chẩn đoán cú pháp và khóa trùng để `lane_state` kiểm tra. |
| `lane_of(meta)` | Chỉ dùng để hiển thị, mặc định an toàn là `unpublished`. |
| `lane_state(meta, text_problems=None)` | Dùng trực tiếp kết quả `load` để kiểm tra trước mỗi lệnh `nb`. Trả `public`, `unpublished` hoặc `invalid`. |
| `lab_dir(ws, meta)` | Trả thư mục `lab/` dưới `project_root` sau khi chuyển đường dẫn bằng `paper_paths.local_path`. Nếu thiếu trường này, dùng `lab/` trong workspace. Giá trị rỗng, sai kiểu hoặc tương đối gây `ValueError`. |
| `collection_of(meta)` | Trả khóa Zotero hợp lệ hoặc `""`. |
| `update_meta(ws, updates)` | Nhận giá trị chuỗi chưa bọc nháy, tự bọc nháy và cập nhật bằng `set_front`. Ghi nguyên tử, giữ nội dung bài và số 0 đầu của định danh. |

Hàm `paper_front.duplicate_keys(text)` liệt kê mỗi khóa trùng một lần. Sửa các khóa trùng trước khi gọi `update_meta`.

## Mã kiểm tra

Lệnh `check` im lặng khi không có phát hiện. Lệnh in từng phát hiện và trả mã 1 khi có lỗi. Nếu không có lỗi hoặc chỉ có cảnh báo `WS010`, lệnh trả mã 0. Trong Python, dùng `check_workspace(ws, strict=True)` khi cần bắt buộc có khóa Zotero.

| Mã | Ý nghĩa | Cách xử lý |
|---|---|---|
| `WS001` | Thiếu trường hoặc giá trị bắt buộc, hoặc `title` hay `next_action` sai kiểu. | Điền trường được nêu. Khi kiểm nghiêm ngặt, phải có trường và giá trị khóa Zotero. |
| `WS002` | `stage` ngoài danh sách. | Chọn một giai đoạn trong bảng trên. |
| `WS003` | Thiếu hoặc sai `lane`. | Dừng mọi lệnh `nb` đến khi sửa giá trị. |
| `WS004` | `paper_id` khác tên thư mục. | Sửa định danh cho trùng slug. |
| `WS005` | Khóa Zotero sai kiểu hoặc định dạng. | Ghi đúng 8 ký tự và bọc trong dấu nháy. |
| `WS006` | `project_root` không phải đường dẫn tuyệt đối tới thư mục hiện có. | Kiểm tra đường dẫn và ổ đĩa trên máy đang chạy. |
| `WS007` | `deadline` sai sau khi cắt khoảng trắng hai đầu. | Ghi ngày có thật dạng `YYYY-MM-DD` hoặc bỏ trường. |
| `WS008` | `notebook_backend` không hợp lệ. | Chọn `nlm` hoặc `google-mcp`. |
| `WS009` | Có tệp hoặc thư mục xung đột Drive trong cây của bài hoặc ở cấp đầu của toàn bộ `workspace/`, kể cả bản sao của bài khác. | Dừng ghi, đối chiếu các bản sao rồi kiểm tra lại. |
| `WS010` | Thiếu trường `zotero_collection` hoặc khóa rỗng khi kiểm thường. | Bổ sung khóa khi có collection. |
| `WS011` | Khóa frontmatter xuất hiện nhiều lần. | Đối chiếu các giá trị và giữ đúng một dòng cho mỗi khóa. |
| `WS012` | Không có `WORKSPACE.md`. | Kiểm tra slug và khôi phục tệp của bài. |
| `WS013` | Dòng frontmatter mơ hồ hoặc sai cú pháp. | Sửa dòng được báo, dùng `key: value` ở đầu dòng, không dùng tab, dấu nháy quanh khóa hay khoảng trắng trước dấu hai chấm. |
| `WS014` | `sources/citekeys.json` hỏng. | Khôi phục tệp từ bản sao lưu rồi chạy lại `paper_ws.py sources`. |
| `WS015` | `citekeys.json` gắn với collection khác `zotero_collection`. | Sửa `zotero_collection` hoặc chạy `paper_ws.py sources <slug> --rebind --apply`. |
| `WS016` | `sync_id` của `literature/SOURCES.md` lệch `citekeys.json`, thường do lần ghi bị ngắt. | Chạy lại `paper_ws.py sources <slug> --apply`. |
| `WS017` | `selected_results` không phải danh sách mã thí nghiệm hợp lệ. | Ghi danh sách chuỗi ngắn, không chứa `/`, `\`, `..` hay ký tự điều khiển. |
