<!-- Nguồn academic/skills/zotero-cli/reference.md · 2026-12-19 -->
# Tra lệnh zotero-cli

Bản dịch theo danh mục sinh từ bộ phân tích đối số của CLI. Dùng `--json` để đọc stdout và `-v` để xem chẩn đoán trên stderr. Đặt cờ chung trước hoặc ngay sau tên lệnh cấp đầu, ví dụ `get --json metadata KEY`. Xem `zotero-cli --json-schema` để biết cấu trúc. Danh sách cờ không cấp quyền ghi. Tuân thủ [quy tắc sử dụng](SKILL.md).

## `config`

 - `--show-secrets` — Hiện toàn bộ khóa API. Không sử dụng trong lab.

## `search (tên ngắn s)`

 - `<query>` — Cụm từ tìm kiếm
 - `--mode` — chọn trong `items`, `tag`, `citekey`, `advanced`, `semantic`, `notes` — mặc định `items` — Chế độ tìm, mặc định items
 - `--qmode` — chọn trong `titleCreatorYear`, `everything` — mặc định `titleCreatorYear`
 - `--level` — chọn trong `articles`, `passages` — Tìm ngữ nghĩa theo đoạn khi bật chia đoạn, theo bài khi tắt
 - `--collection` — Giới hạn theo khóa collection
 - `--limit` — mặc định `10`
 - `--conditions` — Điều kiện JSON cho tìm nâng cao
 - `--join-mode` — chọn trong `all`, `any` — mặc định `all`
 - `--sort-by`
 - `--sort-direction` — chọn trong `asc`, `desc` — mặc định `asc`
 - `--filters` — Bộ lọc JSON cho tìm ngữ nghĩa
 - `--all-libraries` — Tìm mọi thư viện và ghi tên thư viện từng kết quả. Cần SQLite, dùng với items, advanced hoặc semantic.
 - `--detail` — chọn trong `keys_only`, `summary`, `full` — mặc định `summary` — Mức chi tiết khi xuất JSON

## `get (tên ngắn g)`

### `get metadata`

 - `<item_key>`
 - `--no-abstract`
 - `--output-format` — chọn trong `markdown`, `bibtex` — mặc định `markdown`

### `get fulltext`

 - `<item_key>`

### `get bibtex`

 - `<item_key>`

### `get collections`

 - `--limit` — mặc định `500`

### `get collection-items`

 - `<collection_key>`
 - `--detail` — chọn trong `keys_only`, `summary`, `full` — mặc định `summary`
 - `--limit` — mặc định `50`
 - `--offset` — Chỉ số mục đầu của trang, dùng cùng --limit

### `get children`

 - `<item_key>`
 - `--item-keys` — Các khóa ngăn bằng dấu phẩy

### `get tags`

 - `--limit` — mặc định `500`

### `get recent`

 - `--limit` — mặc định `10`
 - `--collection`

### `get libraries`

### `get feeds`

### `get feed-items`

 - `<library_id>`
 - `--limit` — mặc định `20`

## `annotations (tên ngắn ann)`

### `annotations list`

 - `--item-key`
 - `--pdf-extraction`
 - `--limit` — mặc định `100`
 - `--format` — chọn trong `markdown`, `json` — mặc định `markdown`
 - `--positions` — Thêm page_index, rects theo điểm PDF và rect dạng x,y,w,h vào JSON

### `annotations update`

 - `<annotation_key>`
 - `--text`
 - `--comment`
 - `--color`
 - `--rect` — Di chuyển hoặc đổi kích thước theo x,y,w,h chuẩn hóa 0–1
 - `--page` — Chuyển khung sang trang này
 - `--add-tags` — Nhãn cần thêm, dùng mảng JSON nếu tên chứa dấu phẩy
 - `--remove-tags` — Nhãn cần bỏ, dùng mảng JSON nếu tên chứa dấu phẩy

### `annotations delete`

 - `<annotation_key>`

### `annotations create`

 - `--attachment-key` — **bắt buộc**
 - `--page` — **bắt buộc**
 - `--text` — Nguyên văn cần tô
 - `--underline` — Gạch dưới thay cho tô màu
 - `--rect` — Khung x,y,w,h chuẩn hóa 0–1. Dùng layout để lấy tọa độ, auto để căn theo --near.
 - `--near` — Gợi ý x,y,w,h khi dùng --rect auto. Giữ gợi ý nếu lệch cạnh quá 0,03.
 - `--note` — Tâm ghi chú x,y chuẩn hóa 0–1, nội dung từ --comment
 - `--comment`
 - `--color` — mặc định `#ffd400` — Mã hex hoặc yellow, red, green, blue, purple, magenta, orange, gray
 - `--tags` — Danh sách nhãn cách bằng dấu phẩy hoặc mảng JSON
 - `--open` — Mở chú thích vừa tạo trong Zotero

### `annotations batch`

 - `--attachment-key` — **bắt buộc** — Tệp đính kèm mặc định cho dòng không chỉ định
 - `--file` — mặc định `-` — JSONL hoặc mảng JSON gồm page, text/rect/note, underline, comment, color, tags. Dấu - đọc stdin.
 - `--dry-run` — Xác định vùng tô và gạch dưới mà chưa ghi
 - `--render` — Với --dry-run, vẽ bản dự kiến trên PNG trong thư mục đích
 - `--on-existing` — chọn trong `skip`, `replace` — Bỏ qua hoặc thay mục cùng trang và 40 ký tự đầu nhận xét

### `annotations preview`

 - `--attachment-key` — **bắt buộc**
 - `--pages` — mặc định `all` — Mặc định all, có thể chọn 3, 3-6 hoặc 1,4,6-9
 - `--out` — Thư mục chứa PNG, mặc định tạo thư mục tạm
 - `--scale` — mặc định `1.5` — Số điểm ảnh trên một điểm PDF

## `layout`

 - `<attachment_key>`
 - `--pages` — mặc định `all` — Trang cần quét, mặc định all, có thể chọn 3, 3-6 hoặc 1,4,6-9
 - `--panels` — Khoanh thêm từng phần hình theo chữ cái A, B, C

## `notes (tên ngắn n)`

### `notes list`

 - `--item-key`
 - `--limit` — mặc định `20`
 - `--full`
 - `--raw-html`

### `notes create`

 - `--item-key` — **bắt buộc**
 - `--title`
 - `--text` — Markdown có toán, bảng, liên kết Zotero hoặc HTML ghi chú. Dấu - đọc stdin.
 - `--tags` — Danh sách nhãn cách bằng dấu phẩy hoặc mảng JSON

### `notes update`

 - `--item-key` — **bắt buộc**
 - `--text` — Markdown có toán, bảng, liên kết Zotero hoặc HTML ghi chú. Dấu - đọc stdin.
 - `--append` — Nối cuối ghi chú

### `notes delete`

 - `--item-key` — **bắt buộc**

## `add`

### `add doi`

 - `<doi>`
 - `--collections` — Khóa, tên hoặc đường dẫn collection cách bằng dấu phẩy
 - `-c, --collection` — Khóa, tên hoặc đường dẫn cha/con. Lặp cờ cho nhiều collection, giữ dấu phẩy trong tên.
 - `--tags` — Danh sách nhãn cách bằng dấu phẩy hoặc mảng JSON
 - `--if-exists` — chọn trong `file`, `skip`, `duplicate` — mặc định `file` — file dùng lại mục và bổ sung nhãn hoặc collection còn thiếu, skip giữ nguyên, duplicate tạo bản mới
 - `--create-collections` — Tạo collection còn thiếu kể cả cha/con
 - `--attach-mode` — chọn trong `auto`, `linked_url`, `import_file`, `none`, `required` — Mặc định auto, dùng none với --attach-file
 - `--attach-file` — Đính kèm PDF cục bộ thay vì tải

### `add folder`

 - `<folder>`
 - `-c, --collection` — Có thể lặp cờ collection
 - `--tags` — Danh sách nhãn cách bằng dấu phẩy hoặc mảng JSON
 - `--if-exists` — chọn trong `file`, `skip`, `duplicate` — mặc định `file`
 - `--dry-run` — Chỉ xem DOI mỗi PDF

### `add url`

 - `<url>`
 - `--collections` — Khóa, tên hoặc đường dẫn collection cách bằng dấu phẩy
 - `-c, --collection` — Khóa, tên hoặc đường dẫn cha/con. Lặp cờ cho nhiều collection, giữ dấu phẩy trong tên.
 - `--tags` — Danh sách nhãn cách bằng dấu phẩy hoặc mảng JSON
 - `--if-exists` — chọn trong `file`, `skip`, `duplicate` — mặc định `file` — file dùng lại mục và bổ sung nhãn hoặc collection còn thiếu, skip giữ nguyên, duplicate tạo bản mới
 - `--create-collections` — Tạo collection còn thiếu kể cả cha/con
 - `--attach-mode` — chọn trong `auto`, `linked_url`, `import_file`, `none`, `required` — mặc định `auto`

### `add file`

 - `--filepath` — **bắt buộc**
 - `--title` — Ghi tiêu đề khi không trích được
 - `--item-type` — mặc định `document` — Loại mục Zotero mới, mặc định document
 - `--collections` — Khóa, tên hoặc đường dẫn collection cách bằng dấu phẩy
 - `-c, --collection` — Khóa, tên hoặc đường dẫn cha/con. Lặp cờ cho nhiều collection, giữ dấu phẩy trong tên.
 - `--tags` — Danh sách nhãn cách bằng dấu phẩy hoặc mảng JSON
 - `--if-exists` — chọn trong `file`, `skip`, `duplicate` — mặc định `file` — file dùng lại mục và bổ sung nhãn hoặc collection còn thiếu, skip giữ nguyên, duplicate tạo bản mới
 - `--create-collections` — Tạo collection còn thiếu kể cả cha/con

### `add isbn`

 - `<isbn>`
 - `--collections` — Khóa, tên hoặc đường dẫn collection cách bằng dấu phẩy
 - `-c, --collection` — Khóa, tên hoặc đường dẫn cha/con. Lặp cờ cho nhiều collection, giữ dấu phẩy trong tên.
 - `--tags` — Danh sách nhãn cách bằng dấu phẩy hoặc mảng JSON
 - `--if-exists` — chọn trong `file`, `skip`, `duplicate` — mặc định `file` — file dùng lại mục và bổ sung nhãn hoặc collection còn thiếu, skip giữ nguyên, duplicate tạo bản mới
 - `--create-collections` — Tạo collection còn thiếu kể cả cha/con

### `add pmid`

 - `<pmid>` — Một hoặc nhiều PMID cách bằng dấu phẩy
 - `--collections` — Khóa, tên hoặc đường dẫn collection cách bằng dấu phẩy
 - `-c, --collection` — Khóa, tên hoặc đường dẫn cha/con. Lặp cờ cho nhiều collection, giữ dấu phẩy trong tên.
 - `--tags` — Danh sách nhãn cách bằng dấu phẩy hoặc mảng JSON
 - `--if-exists` — chọn trong `file`, `skip`, `duplicate` — mặc định `file` — file dùng lại mục và bổ sung nhãn hoặc collection còn thiếu, skip giữ nguyên, duplicate tạo bản mới
 - `--create-collections` — Tạo collection còn thiếu kể cả cha/con
 - `--attach-mode` — chọn trong `auto`, `linked_url`, `import_file`, `none`, `required` — mặc định `auto`

### `add bibtex`

 - `--bibtex` — BibTeX trực tiếp, dùng - đọc stdin
 - `--file` — Đường dẫn tệp .bib hoặc .bibtex
 - `--collections` — Khóa, tên hoặc đường dẫn collection cách bằng dấu phẩy
 - `-c, --collection` — Khóa, tên hoặc đường dẫn cha/con. Lặp cờ cho nhiều collection, giữ dấu phẩy trong tên.
 - `--tags` — Danh sách nhãn cách bằng dấu phẩy hoặc mảng JSON
 - `--if-exists` — chọn trong `file`, `skip`, `duplicate` — mặc định `file` — file dùng lại mục và bổ sung nhãn hoặc collection còn thiếu, skip giữ nguyên, duplicate tạo bản mới
 - `--create-collections` — Tạo collection còn thiếu kể cả cha/con
 - `--attach-mode` — chọn trong `auto`, `linked_url`, `import_file`, `none`, `required` — mặc định `auto`

### `add csl-json`

 - `--json` — CSL JSON trực tiếp, dùng - đọc stdin
 - `--file` — Đường dẫn tệp .json hoặc .csljson
 - `--collections` — Khóa, tên hoặc đường dẫn collection cách bằng dấu phẩy
 - `-c, --collection` — Khóa, tên hoặc đường dẫn cha/con. Lặp cờ cho nhiều collection, giữ dấu phẩy trong tên.
 - `--tags` — Danh sách nhãn cách bằng dấu phẩy hoặc mảng JSON
 - `--if-exists` — chọn trong `file`, `skip`, `duplicate` — mặc định `file` — file dùng lại mục và bổ sung nhãn hoặc collection còn thiếu, skip giữ nguyên, duplicate tạo bản mới
 - `--create-collections` — Tạo collection còn thiếu kể cả cha/con
 - `--attach-mode` — chọn trong `auto`, `linked_url`, `import_file`, `none`, `required` — mặc định `auto`

## `collections (tên ngắn coll)`

### `collections create`

 - `<name>`
 - `--parent`

### `collections update`

 - `<collection_key>`
 - `--name` — Tên mới
 - `--parent` — Khóa hoặc tên collection cha mới
 - `--top-level` — Tách khỏi collection cha

### `collections search`

 - `<query>`

### `collections manage`

 - `--item-keys` — **bắt buộc**
 - `--add-to`
 - `--remove-from`

## `edit`

 - `<item_key>`
 - `--title`
 - `--creators` — Mảng JSON tác giả
 - `--date`
 - `--publication-title`
 - `--abstract`
 - `--tags` — Thay toàn bộ nhãn bằng danh sách hoặc mảng JSON
 - `--add-tags` — Nhãn cần thêm, dùng mảng JSON nếu tên chứa dấu phẩy
 - `--remove-tags` — Nhãn cần bỏ, dùng mảng JSON nếu tên chứa dấu phẩy
 - `--collections` — Thay toàn bộ collection bằng danh sách khóa. Để chỉ thêm, dùng collections manage --add-to.
 - `--collection-names` — Thay toàn bộ collection bằng danh sách tên
 - `--doi`
 - `--url`
 - `--extra`
 - `--volume`
 - `--issue`
 - `--pages`
 - `--publisher`
 - `--issn`
 - `--language`
 - `--short-title`
 - `--edition`
 - `--isbn`
 - `--book-title`
 - `--field` — Gán trường metadata, có thể lặp và ưu tiên hơn cờ riêng. NAME= để xóa giá trị.

## `duplicates`

### `duplicates find`

 - `--method` — chọn trong `title`, `doi`, `both` — mặc định `both`
 - `--collection`
 - `--limit` — mặc định `50`

### `duplicates merge`

 - `--keeper-key` — **bắt buộc**
 - `--duplicate-keys` — **bắt buộc**
 - `--dry-run`

## `db`

### `db update`

 - `--automatic` — Cập nhật tự động, bỏ qua đoạn thiếu của mục chưa đổi đến lượt chạy thủ công
 - `--force-rebuild` — Xây lại toàn bộ cơ sở dữ liệu
 - `--limit` — Giới hạn số mục để thử, không đổi mốc đồng bộ
 - `--fulltext` — Trích toàn văn từ cơ sở dữ liệu cục bộ
 - `--allow-mass-deletion` — Cho phép xóa nhiều tài liệu khỏi chỉ mục trong một lượt, cần PI duyệt
 - `--config-path` — Tệp cấu hình tìm ngữ nghĩa
 - `--db-path` — Đường dẫn zotero.sqlite ưu tiên hơn cấu hình
 - `--extraction-workers` — Số tệp xử lý song song với --fulltext, tối đa bằng số CPU
 - `--clear-fulltext-cache` — Xóa bộ đệm toàn văn tạm để phân tích lại tệp
 - `--batch` / `--no-batch` — Chỉ chọn một cờ
 - `--batch-provider` — chọn trong `openai`, `gemini` — Nhà cung cấp xử lý lô, mặc định suy từ cấu hình nhúng
 - `--batch-max-tokens` — Giới hạn số token chờ xử lý, gửi phần còn lại khi lô trước xong
 - `--batch-max-requests` — Số yêu cầu tối đa mỗi tệp lô
 - `--auto-loop` — Tự kiểm trạng thái, nhập và gửi tiếp đến khi xong
 - `--poll-interval` — mặc định `60` — Khoảng cách giữa các lần kiểm, mặc định 60 giây
 - `--openai-batch` / `--no-openai-batch` — Chỉ chọn một cờ
 - `--gemini-batch` / `--no-gemini-batch` — Chỉ chọn một cờ

### `db batch-status`

 - `--batch-id` — ID lô cần kiểm, có thể lặp
 - `--provider` — chọn trong `openai`, `gemini` — Nhà cung cấp có manifest cần đọc, mặc định theo cấu hình
 - `--config-path` — Tệp cấu hình tìm ngữ nghĩa

### `db batch-import`

 - `--batch-id` — ID lô cần nhập, có thể lặp. Chỉ chạy không chỉ định ID mới gửi tiếp phần đang chờ.
 - `--provider` — chọn trong `openai`, `gemini` — Nhà cung cấp có manifest cần đọc, mặc định theo cấu hình
 - `--config-path` — Tệp cấu hình tìm ngữ nghĩa

### `db status`

 - `--config-path`

### `db inspect`

 - `--limit` — mặc định `20`
 - `--filter-text`
 - `--show-documents`
 - `--stats`
 - `--config-path`

## `library`

 - `<action>` — chọn trong `switch`, `list`, `reset`
 - `--library-id`
 - `--library-type` — chọn trong `user`, `group` — mặc định `group`

## `outline`

 - `<item_key>`

## `read`

 - `<item_key>`
 - `--start-page` — Trang đầu bắt buộc trừ khi dùng --find
 - `--end-page` — Mặc định bằng trang đầu hoặc trang cuối tài liệu nếu có --find
 - `--find` — Tìm đoạn trích theo trang, bỏ qua hoa thường, dấu câu và gạch nối
 - `--context` — mặc định `12` — Số từ ngữ cảnh mỗi phía từ 1 đến 60, mặc định 12
 - `--format` — chọn trong `text`, `image` — mặc định `text` — image tạo PNG tối đa 10 trang để đọc công thức, hình và bảng
 - `--rect` — Cắt vùng trang đầu theo x,y,w,h chuẩn hóa 0–1
 - `--grid` — Vẽ lưới tọa độ cách nhau 0,05
 - `--out` — Thư mục chứa ảnh, mặc định tạo thư mục tạm

## `attach`

 - `<item_key>`
 - `--file` — Đường dẫn tệp cục bộ cần tải lên hoặc liên kết
 - `--url` — URL cần đính kèm
 - `--filename` — Tên tệp lưu thay thế
 - `--link` — Với --file, chỉ liên kết tại chỗ, không tải bản sao lên

## `delete`

### `delete item`

 - `<item_key>`
 - `--allow-note` — Cho phép xóa ghi chú, mặc định từ chối

### `delete collection`

 - `<collection_key>`

### `delete annotation`

 - `<annotation_key>`

## `export`

 - `--item-keys` — Các khóa mục cách nhau bằng dấu phẩy
 - `--collection` — Xuất cả collection
 - `--style` — mặc định `apa` — Kiểu CSL, mặc định apa
 - `--format` — chọn trong `bib`, `citation`, `bibtex` — mặc định `bib`

## `related`

 - `<identifier>` — DOI, mã arXiv hoặc khóa Zotero
 - `--direction` — chọn trong `references`, `citations`, `both` — mặc định `both`
 - `--limit` — mặc định `20`

## `coverage`

 - `--collection` — Giới hạn trong một collection
 - `--limit` — mặc định `200`

## `synthesize`

 - `--collection`
 - `--tag` — Nhãn giới hạn phạm vi, dạng danh sách hoặc mảng JSON
 - `--limit` — mặc định `200`
 - `--format` — chọn trong `markdown`, `json` — mặc định `markdown`

## `path`

 - `<item_key>`

## `open`

 - `<item_key>` — Khóa mục hoặc tệp, có thể bỏ khi dùng --annotation
 - `--page` — Số trang bắt đầu từ 1
 - `--annotation` — Khóa chú thích cần mở

## `batch`

 - `--item-keys` — Các khóa mục cách nhau bằng dấu phẩy
 - `--query` — Chọn mục theo truy vấn
 - `--tag` — Nhãn chọn mục, dạng danh sách hoặc mảng JSON
 - `--add-tags` — Nhãn cần thêm, dùng mảng JSON nếu tên chứa dấu phẩy
 - `--remove-tags` — Nhãn cần bỏ, dùng mảng JSON nếu tên chứa dấu phẩy
 - `--set` — Đối tượng JSON chứa khóa Extra cần đặt
 - `--remove-keys` — Các khóa Extra cần bỏ, cách bằng dấu phẩy
 - `--limit` — mặc định `50` — Số mục tối đa theo truy vấn hoặc nhãn, không quá 1000
