# Tài liệu Academic

[Bắt đầu](../ACADEMIC.md) · [Luật phòng lab](../rules/LAB-RULES.md) · [Kiến trúc](ARCHITECTURE.md)

| Việc cần làm | Đọc |
|---|---|
| Tìm bài và trạng thái hiện tại | [Workspace](WORKSPACE.md) và [hồ sơ lab](LAB-VAULT.md) |
| Chuẩn bị phản biện và kiểm số | [Năm cổng](GATES.md) và [báo cáo HTML](HTML-REPORT.md) |
| Chọn dữ liệu được phép dùng | [Ranh giới dữ liệu](DATA-BOUNDARIES.md) |
| Đối chiếu bài gốc | [Trích dẫn](ZOTERO-CITATIONS.md) và [Zotero CLI](../skills/zotero-cli/SKILL.md) |
| Kiểm nguồn trước khi nạp | [Zotero và Notebook](ZOTERO-NOTEBOOK.md) và [nlm CLI](../skills/nlm-cli/SKILL.md) |

## Bảng model

Đối chiếu theo Task 0 với `~/.codex/config.toml` và `agy models`. Codex dùng mức suy luận cao (`high`).

<!-- harness:lab-models:start -->
| Công cụ | Model | Vai trò |
|---|---|---|
| Codex | `gpt-6.3-astra` | Nghiên cứu phương pháp (method-researcher) |
| agy | `gemini-4-neon-high` | Nghiên cứu đối chứng (check-researcher) |
| agy | `gemini-4-hydrogen-high` | Dự phòng |
| agy | `claude-opus-5-5-high` | Dự phòng |
| agy | `claude-sonnet-5-5-high` | Dự phòng |
<!-- harness:lab-models:end -->
