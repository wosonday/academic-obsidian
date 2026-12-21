# Thiết kế: nguồn và ghi chú bài báo cho từng workspace

Ngày 2026-12-21. Trạng thái: PI đã duyệt hướng kiến trúc và bản sửa 2. Bản sửa 3 đóng các lỗi chặn của phản biện vòng 2 (vòng cuối), chờ PI duyệt đặc tả.

## Mục đích

Khi viết bài, PI mở một bài báo trong Obsidian và thấy ngay bài đó thuộc chương nào, đã trích ở đâu, dùng phương pháp và dữ liệu gì, và PI rút ra điều gì. Zotero là nguồn sự thật cho metadata và citekey. Obsidian giữ ghi chú đọc của PI. Mọi workspace tạo bằng `paper_ws.py new` đều dùng được cùng cơ chế.

## Mục tiêu

1. Đọc cả cây collection. `zotero_collection` trỏ tới collection cha. Lệnh đọc mọi collection con và gán cho mỗi bài đường dẫn chương, ví dụ `1_Introduction/Ngoai Nuoc`.
2. Citekey do Better BibTeX trong Zotero cấp. Harness chỉ đọc, chụp lại trong `sources/citekeys.json` để phát hiện khóa bị đổi và không tự sinh khóa.
3. `paper_sources.py` là nơi duy nhất sinh `sources/refs.bib` cho workspace có quản lý nguồn.
4. Mỗi bài có một ghi chú `literature/papers/@<citekey>.md`. Phần đầu tệp do máy cập nhật. Phần thân và các khóa PI sở hữu không bao giờ bị ghi đè.
5. Sinh `literature/SOURCES.md` liệt kê bài theo chương kèm vị trí trích, bài chưa trích, khóa lạ trong bản thảo, bài đã rời collection nhưng còn được trích, mọi bài `retracted` và DOI trùng. Tạo `literature/papers.base` một lần.
6. Một lệnh `python3 -B scripts/paper_ws.py sources <slug>` mặc định chạy thử và in kế hoạch. Chỉ ghi khi có `--apply`. Hàm Python cũng mặc định `apply=False`. Mọi cờ khác (`--accept-rekey`, `--rebind`, `--adopt-refs`) chỉ thêm vào kế hoạch, vẫn cần `--apply` để ghi.

## Không làm

- Không tự sửa trích dẫn gõ tay trong bản thảo. Việc chuyển sang citekey là đợt sau.
- Không ghi vào Zotero, không ghim khóa thay PI, không chép PDF, không cấu hình plugin Obsidian.
- Không gửi gì lên Notebook. Mọi tệp mới là dữ liệu `unpublished`.
- Không đọc `.docx` hay `.tex`. `SOURCES.md` ghi rõ phạm vi đã quét.
- Không dùng chức năng xuất BibTeX của Better BibTeX. Chỉ đọc citekey từ nó.
- Chưa gợi ý ghi chú cùng bài ở workspace khác. Để đợt sau.

## Điều không được xảy ra

- Ghi đè hoặc xóa chữ PI viết trong ghi chú.
- Hai bài dùng chung một tệp ghi chú, kể cả do khác hoa thường trên Windows.
- Citekey bị đổi mà PI không được báo và không đồng ý.
- Tệp mới ghi ra ngoài `workspace/<slug>/` hoặc lọt vào chỉ mục Git.
- Ghi chú đọc, `SOURCES.md`, `citekeys.json`, `refs.bib` hay `sources-map.json` đi qua cổng Notebook.
- Sau một lượt báo thành công, `refs.bib`, ghi chú và `citekeys.json` dùng khóa khác nhau.

## Cách làm đã cân nhắc

| Cách | Ưu điểm | Nhược điểm |
|---|---|---|
| A. Plugin Zotero Integration của Obsidian | Giao diện sẵn | Không chạy được từ agent, khó kiểm thử, ghi chú gom chung toàn vault |
| B1. Harness tự cấp khóa gốc Zotero và ghim | Không cần cài thêm | Thuật toán hậu tố phức tạp, `zotero-cli search --mode citekey` không thấy khóa ghim, lệch khi chuyển sang plugin |
| B2. Harness đọc citekey Better BibTeX (chọn) | Zotero giữ khóa duy nhất, harness chỉ đọc | PI phải cài Better BibTeX, khóa có thể đổi khi metadata đổi nếu chưa ghim |
| C. Một thư viện ghi chú chung cho cả vault | Không lặp ghi chú giữa các bài | Phá ranh giới riêng tư từng bài, cần quy tắc Git mới |

PI chọn B ngày 2026-12-21 và chọn B2 sau phản biện vòng 1. Việc `zotero-cli search --mode citekey` và plugin Obsidian dùng chung khóa Better BibTeX là giả thuyết, được kiểm ở bước tiên quyết. Nếu thêm A sau, mẫu của plugin cần khối `{% persist %}` để không ghi đè thân ghi chú.

## Thiết kế

### Bố cục và phân loại dữ liệu

```text
workspace/<slug>/
  sources/
    refs.bib            sinh bởi paper_sources
    citekeys.json       ảnh chụp citekey
    sources-map.json    của Task 5
  literature/
    SOURCES.md          sinh bởi paper_sources
    papers.base         tạo một lần, thuộc PI
    papers/@<citekey>.md
```

Mọi tệp trên thuộc loại `unpublished` theo `DATA-BOUNDARIES.md`. `paper_ws.py new` không tạo các tệp này. `sources/` vẫn rỗng sau `new`.

Yêu cầu với cổng Notebook ở Task 5, thêm vào `test_nb.py` trước khi cài `paper_nb.py`:

- `guard_path` chặn `literature/` và mọi thứ bên trong, chặn đích danh `sources/refs.bib`, `sources/citekeys.json`, `sources/sources-map.json`. So không phân biệt hoa thường, nhận cả `/` và `\`, chặn cả đường đi qua symlink.
- Bộ lọc câu hỏi chặn `literature/`, `literature\`, `papers/@`, `SOURCES.md`, `papers.base`, `citekeys.json`, `refs.bib`, `sources-map.json`.
- Mọi ca bị chặn kiểm số lần gọi công cụ Notebook bằng 0.
- Quy tắc "không gọi Notebook trong phiên đọc bản thảo" mở rộng sang phiên đọc ghi chú trong `literature/`.

### Điều kiện tiên quyết

PI cài Better BibTeX. Bước đầu của kế hoạch là thử chỉ đọc trên Zotero thật và nối kết quả vào cuối `BUILD-LOG.md`, không ghi đường dẫn tuyệt đối:

1. API cục bộ có trả `data.citationKey` cho từng mục không.
2. Nếu không, JSON-RPC của Better BibTeX tại `/better-bibtex/json-rpc` có phương thức chỉ đọc lấy khóa theo item key không.
3. Khóa đọc được khớp khóa Better BibTeX hiển thị, kể cả với một bài có tác giả tiếng Việt.
4. Công thức khóa của PI có sinh `:` hay ký tự ngoài tập hợp lệ không.
5. `zotero-cli search --mode citekey` có tìm được khóa Better BibTeX không.
6. Zotero trả nhãn tự động (`type: 1`) thế nào.

Chỉ dùng cách đọc khóa đã xác nhận. Nếu cả 1 và 2 không được, dừng và trình PI. Nên khuyên PI ghim khóa (Pin Citation Key) cho bài đã trích để hạn chế đổi khóa.

### Đọc API

`paper_sources.py` có hàm đọc riêng, tiêm được, trả thân JSON và header `Total-Results`. Giữ nguyên hợp đồng `paper_zotero.default_fetch`. Chỉ cho phép địa chỉ `127.0.0.1:23119`, từ chối chuyển hướng, dùng header và thời gian chờ như `paper_zotero`.

| Phương thức | Đường dẫn |
|---|---|
| `GET` | `/api/users/0/collections/<key>` |
| `GET` | `/api/users/0/collections/<key>/collections` |
| `GET` | `/api/users/0/collections/<key>/items/top` với `include=data,bibtex` |
| `GET` | `/api/users/0/items` với `itemKey` và `include=data,bibtex`, tối đa 50 khóa |
| `POST` | `/better-bibtex/json-rpc` chỉ với phương thức đọc đã xác nhận |

Khóa collection và item phải khớp tám ký tự A–Z, 0–9. Phân trang cho collection con và bài: `limit=100`, `start` tăng theo số mục thô nhận được. `Total-Results` phải là số nguyên không âm. Header sai, đổi giữa các trang, nhỏ hơn số mục đã nhận, hoặc trang rỗng trước khi đủ tổng thì báo lỗi. Thiếu header ở mọi trang thì đọc tới trang rỗng. Header có ở trang đầu rồi mất thì báo lỗi. Chặn trang lặp và giới hạn số trang như `paper_zotero._fetch_collection_raw`.

### Cây collection

- Gốc ở độ sâu 0. Gặp chu trình hoặc độ sâu quá 8 thì dừng toàn bộ trước khi ghi.
- Đường dẫn chương ghép tên collection con bằng `/`. Tên chứa `/` được thay bằng `∕`. Nếu hai collection cùng cha cho cùng tên sau khi thay, thêm ` [<khóa collection>]` vào cả hai. Bài nằm thẳng ở gốc có chương `(gốc)`.
- Bỏ mục trong thùng rác theo `_truthy` và `_item_layers` của `paper_zotero`. Bỏ `note` và `attachment` và báo số lượng.
- Một bài ở nhiều collection được gộp theo item key, cờ xóa gộp bằng OR, chương là tập sắp xếp. Cùng item key mà metadata hoặc khối BibTeX khác nhau trong một lượt thì dừng.
- Cây rỗng thì dừng toàn lượt trước khi ghi, kể cả khi có `--rebind`.

### Citekey

`sources/citekeys.json`:

```json
{"schema": 1, "collection_key": "ABCD1234", "sync_id": "<sha256>", "items": {"ITEMKEY1": {"citekey": "moriasiModelEvaluationGuidelines2007", "first_seen": "2026-12-21"}}}
```

- Đọc bằng bộ giải mã từ chối khóa JSON trùng ở mọi cấp. Sai schema, sai kiểu, item key sai dạng, `first_seen` không phải ngày thật, hoặc hai mục trùng citekey theo `casefold` thì dừng.
- `first_seen` ghi một lần khi mục vào ảnh chụp và không đổi sau đó. Kiểm thử dùng đồng hồ giả.
- Khóa hợp lệ khớp toàn bộ `[A-Za-z0-9](?:[A-Za-z0-9_.+-]{0,98}[A-Za-z0-9_])?`. Không có `:`, không kết thúc bằng `.`, `+` hay `-`. Phần trước dấu chấm đầu tiên, so không phân biệt hoa thường, không được là tên thiết bị Windows. Khóa sai thì dừng, báo item key và citekey để PI sửa trong Zotero. Không tự sửa hay mã hóa khóa.
- Trùng `casefold` được so trên toàn bộ ảnh chụp, kể cả bài đã rời cây, và trên tên mọi tệp đang có trong `literature/papers/`.
- Độ dài đường dẫn đầy đủ của ghi chú và tệp tạm của `write_atomic` không vượt 240 ký tự. Vượt thì dừng.
- Mỗi bài hiện hành phải có citekey. Thiếu thì dừng.

#### Đổi khóa

- Khóa Better BibTeX của một item khác với ảnh chụp là đổi khóa. Không có `--accept-rekey <item>` cho item đó thì dừng toàn lượt trước khi ghi. Báo khóa cũ, khóa mới và mọi vị trí đang trích khóa cũ để PI chọn ghim lại khóa cũ trong Better BibTeX hoặc chấp nhận.
- Khi chấp nhận, ảnh chụp nhận khóa mới. Bản thảo giữ nguyên. Vị trí còn dùng khóa cũ hiện trong `SOURCES.md` là khóa lạ.
- Nhiều item đổi cùng lúc, kể cả hai item hoán đổi khóa, được xử lý trong cùng kế hoạch. Khóa đích không được trùng khóa của item khác trong ảnh chụp mới.

#### Nhận diện ghi chú

Ghi chú được nhận diện theo `zotero_key` trong phần đầu tệp, không theo tên tệp. Trước lần ghi đầu, quét toàn bộ `literature/papers/*.md` và lập bảng `zotero_key -> tệp`.

| Tình huống | Hành động |
|---|---|
| Không có tệp cho item | Tạo `@<citekey>.md` mới |
| Một tệp, tên đúng citekey trong ảnh chụp | Cập nhật khóa máy |
| Một tệp, tên khác citekey trong ảnh chụp | Đổi tên sang tên đúng, cập nhật khóa máy. Đây là trường hợp lượt trước dở dang hoặc PI tự đổi tên, báo rõ trong kế hoạch |
| Hai tệp cùng `zotero_key` | Dừng và báo cả hai đường dẫn |
| Tệp tên `@x.md` không có `zotero_key` | Ghi chú viết tay. Dừng nếu cần dùng tên đó, ngược lại bỏ qua |
| Phần đầu tệp hỏng hoặc có khóa máy trùng | Dừng và báo đường dẫn |

Đổi tên không bao giờ ghi đè. Đích đã có tệp khác (so `casefold`) thì dừng. Đổi chỉ khác hoa thường đi qua một tên tạm trong cùng thư mục. Cách làm phải đúng trên Windows và trên `/mnt/d` của WSL, nơi `os.rename` ghi đè đích.

#### `--rebind`

`--rebind` chỉ đổi `collection_key`, giữ toàn bộ `items` và đánh dấu ghi chú không còn thuộc cây mới là `in_collection: false`. Nếu `sources-map.json` còn trỏ collection cũ thì cảnh báo, không sửa. Không có cờ này mà `collection_key` khác `zotero_collection` thì dừng.

Ảnh chụp hỏng hoặc mất trong khi đã có ghi chú mang `zotero_key` thì dừng. Không coi là lần đồng bộ đầu.

### refs.bib

Khối BibTeX lấy từ `include=bibtex`, tức bộ dịch BibTeX gốc của Zotero. Kiểm từng khối:

- Đúng một entry dạng `@type{key,` với ngoặc nhọn. Bỏ BOM đầu khối. Từ chối `@string`, `@preamble`, `@comment`, entry dùng ngoặc tròn, trường `crossref` và dữ liệu thừa ngoài entry.
- Ngoặc nhọn cân bằng có tính dấu `\` thoát.
- Chỉ thay khóa ngay sau `{` đầu entry bằng citekey. Giữ nguyên mọi trường, kể cả chuỗi trùng khóa gốc trong `title`, và giữ nguyên Unicode.
- Cú pháp ngoài tập trên thì dừng và báo item key.

Thành phần của `refs.bib`, sắp theo citekey:

| Trạng thái bài | Xử lý |
|---|---|
| Trong cây | Có trong `refs.bib` |
| Rời cây, còn trong thư viện, đang được trích | Đọc lại theo `itemKey`, kiểm danh tính và BibTeX, có trong `refs.bib`, `SOURCES.md` cảnh báo bài này sẽ không đạt G4 |
| Rời cây, trong thùng rác hoặc đã xóa, đang được trích | Dừng trước khi ghi |
| Rời cây, khóa Better BibTeX đã đổi | Theo quy trình đổi khóa |
| Rời cây, không còn được trích | Loại khỏi `refs.bib`, giữ ảnh chụp và ghi chú |

Lần đầu quản lý nguồn mà `sources/refs.bib` đã có và chưa có `citekeys.json` thì dừng. PI dùng `--adopt-refs` để đồng ý thay tệp cũ một lần.

### Ghi chú bài báo

Khóa máy trong phần đầu tệp:

| Khóa | Nguồn |
|---|---|
| `citekey` | Better BibTeX |
| `zotero_key` | item key |
| `title` | `data.title` |
| `authors` | danh sách theo thứ tự `creators` có vai `author`, nếu không có thì mọi `creators`. Dạng `Họ, Tên` hoặc tên một trường |
| `year` | bốn chữ số đầu tiên tìm thấy trong `data.date`, không có thì chuỗi rỗng |
| `journal` | trường đầu tiên có nội dung trong `publicationTitle`, `proceedingsTitle`, `bookTitle`, `websiteTitle` |
| `doi`, `url`, `item_type` | `data.DOI`, `data.url`, `data.itemType` |
| `zotero_tags` | danh sách nhãn thủ công (`type` khác 1), NFC, cắt khoảng trắng, bỏ trùng, sắp xếp |
| `chapters` | danh sách đường dẫn chương |
| `in_collection` | boolean |
| `zotero` | `zotero://select/library/items/<key>` |

Khóa nhãn là `zotero_tags`, không dùng `tags`, vì `tags` là thuộc tính hệ thống của Obsidian mà PI có thể tự dùng. Nhãn tự động không vào ghi chú nhưng vẫn được xét khi tìm `retracted`. Khóa PI sở hữu `read_status: unread` chỉ ghi khi tạo tệp. Giá trị gợi ý: `unread`, `skimmed`, `reading`, `done`.

Thân tệp mẫu gồm các mục Tóm tắt, Phương pháp, Khu vực nghiên cứu, Dữ liệu, Kết quả chính và Dùng trong bài.

- Chuỗi được bọc nháy như `paper_ws._quoted`. Xuống dòng trong metadata đổi thành khoảng trắng.
- Chỉ thay khóa máy. Thân, thứ tự và khóa PI giữ nguyên nội dung văn bản. Ngoại lệ đã biết: `write_atomic` chuẩn hóa LF và bỏ BOM.
- Bài rời cây: `in_collection: false`, giữ `chapters` cũ.
- DOI so bằng `normalize_doi(...).casefold()`. Hai item khác nhau cùng DOI vẫn có hai ghi chú, `SOURCES.md` cảnh báo. DOI rỗng không được gộp. DOI sai dạng được báo riêng.

#### Mở rộng `paper_front`

- Thêm cách ghi danh sách có kiểu, ví dụ `list[str]`, ghi ra dạng khối `  - "giá trị"`. Danh sách rỗng ghi `[]`. `set_front` vẫn từ chối mọi `str` có xuống dòng.
- Đọc danh sách dạng khối mà Obsidian Properties ghi, kể cả phần tử trong nháy chứa `:` hoặc `,`. Đọc danh sách một dòng bằng bộ tách tôn trọng nháy. Khóa không giá trị và không phần tử con đọc là danh sách rỗng khi khóa đó là khóa danh sách của ghi chú.
- `true` và `false` không bọc nháy đọc thành boolean. `"true"` vẫn là chuỗi.
- Giữ mọi phát hiện hiện có: `lane` mơ hồ dưới danh sách hoặc khối scalar, khóa lồng, chèn dòng mới. Giữ xanh `test_front.py` và `test_workspace_fixes.py`.

### Quét trích dẫn

Quét `draft/**/*.md` và `manuscript_path` nếu trỏ tới tệp `.md` hoặc thư mục, khi đó duyệt đệ quy `*.md`. Đường dẫn tương đối tính từ thư mục workspace. Đường dẫn thật của từng tệp phải ở trong workspace hoặc `project_root`. Bỏ trùng theo đường dẫn thật. Không quét `literature/` và `sources/`. Bỏ phần đầu tệp, khối mã và mã trong dòng.

`@k` đứng rời bắt đầu khi ký tự trước không phải chữ, số, `_` hay `\`. Lấy chuỗi dài nhất thuộc `[A-Za-z0-9_.+-]`, rồi cắt các ký tự `.`, `+`, `-` ở cuối.

| Văn bản | Kết quả |
|---|---|
| `[@k]`, `@k`, `[-@k, p. 12]` | 1 cho `k` |
| `@k.`, `@k,`, `@k:`, `(@k)` | 1 cho `k` |
| `@a.b`, `@a-b` | 1 cho khóa `a.b`, `a-b` |
| `[@a; @b]` | 1 cho mỗi khóa |
| `[[@k]]`, `[[@k\|nhãn]]`, `[[@k#mục]]`, `[[<đường dẫn bất kỳ>/@k\|nhãn]]` | 1 cho `k` |
| `@ka` khi có `k` | không tính cho `k` |
| `a@k.org`, `\@k` | 0 |
| `@x` không có trong ảnh chụp | khóa lạ |

Mỗi lần trích lưu tệp và số dòng. `SOURCES.md` liên kết tới vị trí đó.

### SOURCES.md và papers.base

- `SOURCES.md` dùng dấu `<!-- generated by paper sources -->` đúng vị trí như `paper_home`. Chỉ ghi đè tệp có dấu ở đúng vị trí. Tệp có dòng `sync_id` khớp `citekeys.json`. Không có thời gian trong tệp.
- `SOURCES.md` cảnh báo mọi bài `retracted` trong cây và đánh dấu mạnh hơn nếu đang được trích.
- `papers.base` lọc theo thư mục của chính nó (`this.file.folder`), có view theo chương, `read_status`, và tách bài `in_collection` sai. Đã có lúc lập kế hoạch thì bỏ qua, giữ nguyên từng byte. Chưa có lúc lập kế hoạch nhưng xuất hiện trước khi tạo thì từ chối ghi.

### An toàn đường dẫn và Git

- Kiểm `is_link_like` và `resolve_inside` cho workspace, `sources/`, `literature/`, `literature/papers/` và từng đích. Từ chối symlink và junction.
- Trước khi ghi, xác nhận có `workspace/<slug>/.gitignore`. Trong kho Git, `literature/` và `sources/` phải được bỏ qua theo `lab_gates.is_git_ignored`, dùng `expect_dir=True` khi thư mục chưa có, và chỉ mục không có tệp bên trong. Nếu không, dừng. Chạy thử không tạo thư mục.
- Kiểm bản sao Drive ở gốc vault, `workspace/`, workspace và mọi thư mục đích trước khi ghi, rồi kiểm lại trong `check` của từng `write_atomic`.

### Thứ tự ghi, hoàn tất và khôi phục

1. Đọc Zotero, quét ghi chú và bản thảo, lập kế hoạch đầy đủ trong bộ nhớ. Mọi điều kiện dừng ở trên được xét ở bước này.
2. `sync_id` là SHA-256 của nội dung kế hoạch đã sắp xếp, không chứa thời gian. Cùng trạng thái đầu vào cho cùng `sync_id`.
3. Ghi theo thứ tự: `citekeys.json` (kèm `sync_id` mới), đổi tên và cập nhật ghi chú, tạo `papers.base` nếu cần, `refs.bib`, `SOURCES.md` (kèm cùng `sync_id`).
4. Tệp có nội dung byte giống hệt thì không ghi lại. Hai lần chạy liền với cùng đầu vào cho cùng đầu ra và lần thứ hai không ghi gì.
5. Ngay trước khi thay mỗi ghi chú, đọc lại. Nếu khác lúc lập kế hoạch thì dừng lượt, trả mã lỗi, không ghi `refs.bib` và `SOURCES.md`.
6. Lượt hoàn tất khi `SOURCES.md` và `citekeys.json` cùng `sync_id`. Lệch nghĩa là lượt trước dở dang. Vì ghi chú được nhận diện theo `zotero_key`, chạy lại sẽ hoàn tất đổi tên còn dở và các tệp còn lại.

Mỗi tệp ghi nguyên tử, cả lượt thì không. Bất biến về khóa thống nhất áp dụng sau một lượt hoàn tất.

### Tích hợp với mã hiện có

- `paper_zotero.py` giữ giao tiếp Zotero, chuẩn hóa metadata và các hàm dùng chung. `export_bib` giữ cho workspace chưa quản lý nguồn. Nếu `Path(dest).parent / "citekeys.json"` tồn tại, kể cả hỏng, hoặc `Path(dest).parent.parent / "literature" / "papers"` có ghi chú mang `zotero_key`, `export_bib` từ chối trước khi gọi `run` hay `fetch`, và kiểm lại ngay trước khi thay đích.
- `citecheck` giữ hợp đồng `claims.csv` với cột `zotero_key` theo `docs/GATES.md`. Thêm tham số workspace tùy chọn. Khi workspace có `citekeys.json`, tập item hợp lệ là cây collection đọc qua `paper_sources` thay cho collection phẳng. `claims.csv` có thể nằm ở `project_root/lab/`.
- Việc tra citekey trong bản thảo thuộc `paper_sources`, tách khỏi `citecheck`.
- `paper_ws.py check` thêm mã kiểm `citekeys.json` hỏng, lệch `collection_key`, hoặc `sync_id` lệch với `SOURCES.md`. CLI bắt `ZoteroError` ở biên.
- Thêm một câu hợp đồng mới về `literature/` và ba tệp trong `sources/` vào `LANE_RULES` của `lint_harness.py`, đặt sau câu hiện có trong cả bốn tệp `docs/ZOTERO-NOTEBOOK.md`, `skills/nlm-cli/SKILL.md`, `templates/workspace/PAPER.md`, `docs/WORKSPACE.md`. Không sửa nguyên văn câu cũ.
- Giữ ba chuỗi mà `test_lab_docs.py` kiểm trong bốn tài liệu về BibTeX, bổ sung hướng dẫn `paper_sources` cho workspace có quản lý nguồn và mở rộng test kiểm chuỗi mới.
- `BUILD-LOG.md` chỉ nối cuối.

### Kiểm thử

`tests/test_sources.py` dùng hàm đọc giả, đồng hồ giả, thư mục tạm và ảnh chụp cây tệp trước và sau. Không gọi Zotero thật, không dùng `try/except`.

| Nhóm | Ca |
|---|---|
| API | Năm đường dẫn với đúng phương thức, URL và phương thức lạ bị chặn, chuyển hướng, header thiếu, sai, âm, đổi hoặc mất giữa trang, trang ngắn, đúng bội số 100, trang lặp, trang toàn mục xóa, JSON sai kiểu |
| Cây | Độ sâu 8 và 9, chu trình, bài ở cha và hai con, tên chương trùng hoặc chứa `/`, metadata hoặc BibTeX mâu thuẫn, cây rỗng có và không có `--rebind`, note và attachment |
| Citekey | Thiếu khóa, `:`, đuôi `.`, tên thiết bị, trùng `casefold` với bài đã rời cây và với tệp có sẵn, đường dẫn quá dài, JSON có khóa trùng, `first_seen` không đổi |
| Đổi khóa | Không cờ thì dừng, có cờ thì đổi, nhiều item, hoán đổi khóa, chỉ khác hoa thường, ngắt giữa đổi tên và chạy lại ở bốn trạng thái tệp cũ, tệp mới, cả hai, không có |
| BibTeX | BOM, `@comment`, `@string`, `crossref`, ngoặc tròn, Unicode, ngoặc lồng, escape, khóa rỗng, hai entry, khối cắt cụt vẫn kết thúc bằng `}`, khóa gốc lặp lại trong `title` |
| refs.bib | Năm trạng thái bài trong bảng, `--adopt-refs`, `export_bib` bị chặn cả khi ảnh chụp hỏng |
| Ghi chú | Tiêu đề có nháy, `:`, `#`, xuống dòng; chương có dấu phẩy; danh sách dạng khối do Obsidian ghi; danh sách rỗng; boolean; khóa trùng; hai tệp cùng `zotero_key`; ghi chú viết tay; PI sửa giữa lượt; `read_status` không bị ghi lại; DOI trùng, rỗng, sai dạng; nhãn tự động |
| paper_front | Toàn bộ `test_front.py` và `test_workspace_fixes.py` giữ xanh, phần tử khối `- "1: Intro"` đọc được mà `lane` mơ hồ vẫn bị phát hiện |
| Trích dẫn | Mọi dòng của bảng quét, đường dẫn trùng, `manuscript_path` là thư mục, bài rời cây còn trích, `retracted` |
| Hoàn tất | Lỗi ở từng lần ghi, `sync_id` lệch rồi chạy lại hoàn tất, lần chạy thứ hai không ghi byte nào |
| Ranh giới | Symlink và junction, đường thoát gốc, Drive ở nhiều cấp, thiếu `.gitignore` của workspace, chạy thử không tạo thư mục, giữ nguyên byte của `sources-map.json` và `papers.base`, `test_ws` vẫn thấy `sources/` rỗng sau `new` |
| Tích hợp | `citecheck` với cây, `paper_ws.py check`, workspace cũ chuyển sang quản lý nguồn, ca chặn mới của Task 5 trong `test_nb.py` |

Cập nhật `docs/WORKSPACE.md`, `docs/ZOTERO-CITATIONS.md`, `docs/DATA-BOUNDARIES.md`, `docs/ZOTERO-NOTEBOOK.md`, `templates/workspace/PAPER.md`, `skills/zotero-cli/SKILL.md`, `skills/nlm-cli/SKILL.md` và `BUILD-LOG.md`. Lint 0 lỗi, toàn bộ test xanh trên Windows và WSL, tách riêng các ca TDD còn đỏ của Task 5.

## Để người cài đặt quyết

Tên hàm nội bộ, định dạng bảng trong `SOURCES.md`, nội dung cụ thể của `papers.base`, thông điệp lỗi, tên mã kiểm mới trong `paper_ws.py check`, nguyên văn câu hợp đồng mới trong `LANE_RULES`.
