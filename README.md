# 💰 Sổ Chi Tiêu (so-chi-tieu)

Ứng dụng web **ghi chi tiêu cá nhân hằng ngày** chạy trên máy của bạn — dữ liệu nằm trong một file SQLite duy nhất, không tài khoản, không cloud, không AI.

> Ý tưởng & cách trình bày tham khảo từ các dự án mã nguồn mở nổi tiếng:
> [ExpenseOwl](https://github.com/Tanq16/ExpenseOwl) (tối giản, báo cáo tháng),
> [Firefly III](https://github.com/firefly-iii/firefly-iii) (ngân sách theo danh mục, xuất/nhập CSV),
> [Wally](https://github.com/danko-david/wally-expense-tracker) (FastAPI + SQLite, API có tài liệu tự sinh).
> Toàn bộ code trong repo này được viết mới.

## Tính năng

- ✏️ Ghi giao dịch chỉ với vài phím bấm (có nút ghi nhanh 35k cơm / 15k cà phê / 20k xăng)
- 📋 Danh sách có **tìm kiếm**, lọc theo tháng & loại
- 📊 Báo cáo tháng: thu – chi – còn lại, **biểu đồ 6 tháng**, chi theo danh mục
- 🎯 Ngân sách theo danh mục: đã tiêu / hạn mức, cảnh báo **vượt hạn mức**
- ⬇⬆ Xuất / nhập **CSV** chuẩn Excel (có BOM, tiếng Việt hiển thị đúng)
- 🗄️ Database SQLite có **migration** (`PRAGMA user_version`), tiền lưu bằng số nguyên đồng chống sai số float

## Công nghệ

- Python 3.10+ · FastAPI · SQLite (thư viện chuẩn `sqlite3`, không ORM)
- Frontend HTML/CSS/JS thuần, không build step, không CDN

## Chạy thử

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Mở http://localhost:8000 — tài liệu API tự sinh ở http://localhost:8000/docs

Chạy test:

```bash
pip install -r requirements-dev.txt
pytest -q
```

## Cấu trúc

```
app/
  db.py        # schema + migration + seed danh mục tiếng Việt
  services.py  # báo cáo tháng, xu hướng, CSV (logic thuần, dễ test)
  main.py      # API FastAPI
  static/      # giao diện
tests/
  test_api.py  # 7 test: report, ngân sách vượt hạn mức, CSV roundtrip…
```

## Một số quyết định thiết kế

| Vấn đề | Cách xử lý |
|---|---|
| Sai số tiền tệ | Lưu `INTEGER` đồng, không dùng float |
| Nâng cấp schema | `MIGRATIONS` đánh version + `PRAGMA user_version` |
| Xuất CSV cho người Việt | UTF-8 **có BOM** để Excel không lỗi font |
| Logic báo cáo | Tách vào `services.py`, route chỉ mỏng |

## Gợi ý mở rộng

- Thêm biểu đồ tròn chi theo danh mục (Chart.js hoặc SVG thuần)
- Thêm giao dịch định kỳ (tiền nhà, internet hằng tháng)
- Đồng bộ nhiều thiết bị: đặt sau một reverse proxy có mật khẩu, hoặc dùng Tailscale

## Giấy phép

MIT — xem [LICENSE](LICENSE)
