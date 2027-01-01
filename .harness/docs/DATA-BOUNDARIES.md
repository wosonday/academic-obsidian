<!-- Nguồn academic/docs/DATA-BOUNDARIES.md · 2026-12-19 -->
# Ranh giới dữ liệu

Áp dụng [luật lab](../rules/LAB-RULES.md) theo loại nhạy cảm nhất mà nhiệm vụ chạm tới. Nhóm tin cậy gồm Claude, Codex và agy trên Windows và WSL.

<!-- harness:data-classes:start -->
| Loại | Quyền | Dữ liệu |
|---|---|---|
| `public` | `any-tier` | Đầu vào công khai nguyên bản có giấy phép phù hợp |
| `restricted` | `triad-only` | Số liệu theo thỏa thuận, dữ liệu đối tác, tài liệu hạn chế |
| `unpublished` | `triad-read-only` | Kết quả nghiên cứu kể cả dẫn xuất từ đầu vào công khai, bản thảo và hồ sơ lab. Khi làm mã, nhóm chỉ đọc. |
<!-- harness:data-classes:end -->

## Khai báo và kiểm soát

Ví dụ phạm vi trong chỉ dẫn dự án.

```text
data:
  public: data/public/**
  restricted: data/restricted/**
  unpublished: data/derived/**, results/**, draft/**, lab/**, literature/**, sources/refs.bib, sources/citekeys.json, sources/sources-map.json, results_bundle, code_repo, project_root
```

- Không đưa bản thảo, dữ liệu, kết quả, câu hỏi hay prompt chưa công bố lên Notebook hoặc gemini-api Free Tier. [Notebook](ZOTERO-NOTEBOOK.md) chỉ nhận bài đã công bố. Ghi chú đọc trong `literature/` và danh mục nguồn của bài cũng là nội dung chưa công bố. Không gửi dữ liệu hạn chế hay phản biện kín.
- Vai `lit-researcher` (`gemini-api`) nằm **ngoài** nhóm tin cậy ba bên, chỉ chạy với câu hỏi công khai (`public`) qua `paper research` (mặc định chạy thử, không nhận tệp hay stdin, cấm đường dẫn nội bộ và nội dung chưa công bố).
- Tách dữ liệu nhạy cảm khỏi thư mục giao bên ngoài. Chỉ giao thao tác mã đơn giản với tệp cho phép và dữ liệu giả sau khi đã kiểm chứng môi trường cô lập. Chưa kiểm chứng thì không giao.
- Dùng dữ liệu giả khi thử. Kiểm phạm vi tệp trước khi nhận kết quả. Dừng và chuyển về nhóm tin cậy nếu công việc cần dữ liệu bị bảo vệ. Không tải dữ liệu hoặc kết quả của lab lên dịch vụ ngoài.
