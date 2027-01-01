# Tài liệu Academic

[Bắt đầu](../ACADEMIC.md) · [Luật phòng lab](../rules/LAB-RULES.md) · [Kiến trúc](ARCHITECTURE.md)

| Việc cần làm | Đọc |
|---|---|
| Tìm bài và trạng thái hiện tại | [Workspace](WORKSPACE.md) và [hồ sơ lab](LAB-VAULT.md) |
| Điều phối lộ trình bước và phiên thảo luận | [Workflow 4 chặng](WORKFLOW.md) |
| Chuẩn bị phản biện và kiểm số | [Năm cổng](GATES.md) và [báo cáo HTML](HTML-REPORT.md) |
| Chọn dữ liệu được phép dùng | [Ranh giới dữ liệu](DATA-BOUNDARIES.md) |
| Đối chiếu bài gốc | [Trích dẫn](ZOTERO-CITATIONS.md) và [Zotero CLI](../skills/zotero-cli/SKILL.md) |
| Kiểm nguồn trước khi nạp | [Zotero và Notebook](ZOTERO-NOTEBOOK.md) và [nlm CLI](../skills/nlm-cli/SKILL.md) |
| Gắn Project, code và gói thí nghiệm | [Code thí nghiệm & hình](EXPERIMENTS-CODE.md) |
| Sửa bản thảo và phản hồi phản biện | [Sửa bản thảo](REVISION.md) |
| Kiểm nguồn sâu theo nhu cầu | [Tìm nguồn công khai & hpr](HYPERRESEARCH-OPTIONAL.md) |

## Bảng model

Đối chiếu theo Task 0 với `~/.codex/config.toml` và `agy models`. Codex dùng mức suy luận cao (`high`).

<!-- harness:lab-models:start -->
| Công cụ | Model | Vai trò |
|---|---|---|
| Codex | `gpt-6-luna` | Nghiên cứu phương pháp (method-researcher) |
| agy | `gemini-4-neon-high` | Nghiên cứu đối chứng (check-researcher) |
| agy | `gemini-4-hydrogen-high` | Dự phòng |
| agy | `claude-opus-5-5-high` | Dự phòng |
| agy | `claude-sonnet-5-5-high` | Dự phòng |
| gemini-api | `deep-research-preview-04-2026` | Tìm nguồn công khai sâu (lit-researcher, chỉ câu hỏi công khai) |
| gemini-api | `gemini-4-hydrogen` | Hỏi nhanh công khai (lit-researcher, chỉ câu hỏi công khai) |
<!-- harness:lab-models:end -->
