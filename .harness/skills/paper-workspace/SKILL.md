---
name: paper-workspace
description: Dùng khi làm việc với một bài báo trong vault Obsidian Academic, hoặc khi gọi /paper-workspace [slug].
---

# paper-workspace

1. Đọc `HOME.md` ở gốc vault để chọn bài báo (`workspace/<slug>/`). Hỏi PI nếu chưa rõ bài nào.
2. Chạy `paper check <slug>` và `paper sync <slug>` để làm mới `CLAUDE.md` và `AGENTS.md`.
3. Đọc `workspace/<slug>/CLAUDE.md` (hoặc `AGENTS.md`) và tuân thủ ranh giới dữ liệu trước khi động vào bản thảo, nguồn Zotero hay Notebook.
4. Gọi CLI qua `.harness/bin/paper.ps1` (Windows), `.harness/bin/paper` (WSL), hoặc `python -B .harness/scripts/paper.py`.
5. Không đưa dữ liệu chưa công bố lên Notebook hoặc kho Git công khai; mọi lệnh ghi Zotero/Notebook mặc định chạy thử, chỉ ghi khi có `--apply` và PI đồng ý.
