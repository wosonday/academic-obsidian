# Ranh giới dữ liệu — {{slug}}

Khai báo rõ từng lớp dữ liệu của dự án để tránh đưa dữ liệu hạn chế hoặc kết quả chưa công bố ra ngoài.

```text
data:
  public:      data/public/**
  restricted:  data/restricted/**
  unpublished: data/derived/**, results/**
```

- `public`: đầu vào công khai nguyên bản có giấy phép phù hợp.
- `restricted`: dữ liệu theo thỏa thuận hoặc đối tác — không đưa lên dịch vụ ngoài, không commit vào kho công khai.
- `unpublished`: mọi kết quả dẫn xuất của nghiên cứu này — chỉ đọc trong phiên viết, không gửi lên Notebook hoặc kho công khai.
