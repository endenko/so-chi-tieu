"""Kết nối SQLite + schema + migration.

Nguyên tắc thiết kế (tham khảo Wally / ExpenseOwl / Firefly III):
- Tiền lưu bằng SỐ NGUYÊN ĐỒNG (INTEGER), không dùng float -> không sai số.
- Mọi thay đổi schema đi qua MIGRATIONS + PRAGMA user_version để nâng cấp an toàn.
- foreign_keys bật trên từng connection.
- Ngày giao dịch lưu dạng TEXT 'YYYY-MM-DD' (ISO 8601) -> sort & so sánh chuỗi là đủ.
"""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path

# Nội dung migration theo từng version. Version hiện tại = PRAGMA user_version.
MIGRATIONS: dict[int, list[str]] = {
    1: [
        """
        CREATE TABLE categories (
            id      INTEGER PRIMARY KEY AUTOINCREMENT,
            name    TEXT    NOT NULL UNIQUE,
            kind    TEXT    NOT NULL CHECK (kind IN ('expense', 'income')),
            icon    TEXT    NOT NULL DEFAULT '💰',
            sort    INTEGER NOT NULL DEFAULT 0
        )
        """,
        """
        CREATE TABLE transactions (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            ts          TEXT    NOT NULL,              -- 'YYYY-MM-DD'
            amount      INTEGER NOT NULL CHECK (amount > 0),  -- đồng, số nguyên
            kind        TEXT    NOT NULL CHECK (kind IN ('expense', 'income')),
            category_id INTEGER NOT NULL REFERENCES categories(id),
            note        TEXT    NOT NULL DEFAULT '',
            created_at  TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
        )
        """,
        "CREATE INDEX idx_tx_ts   ON transactions(ts)",
        "CREATE INDEX idx_tx_cat  ON transactions(category_id)",
        "CREATE INDEX idx_tx_kind ON transactions(kind)",
        """
        CREATE TABLE budgets (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            month        TEXT    NOT NULL,   -- 'YYYY-MM'
            category_id  INTEGER NOT NULL REFERENCES categories(id) ON DELETE CASCADE,
            limit_amount INTEGER NOT NULL CHECK (limit_amount > 0),
            UNIQUE (month, category_id)
        )
        """,
    ],
}

DEFAULT_CATEGORIES: list[tuple[str, str, str]] = [
    # (tên, kind, icon)
    ("Ăn uống", "expense", "🍜"),
    ("Đi lại", "expense", "🛵"),
    ("Nhà cửa", "expense", "🏠"),
    ("Hóa đơn", "expense", "🧾"),
    ("Sức khỏe", "expense", "💊"),
    ("Giải trí", "expense", "🎮"),
    ("Giáo dục", "expense", "📚"),
    ("Mua sắm", "expense", "🛍️"),
    ("Quà tặng", "expense", "🎁"),
    ("Khác", "expense", "📦"),
    ("Lương", "income", "💼"),
    ("Thu nhập khác", "income", "🪙"),
]


def db_path() -> Path:
    """Đường dẫn DB. Đổi bằng biến môi trường SOCHITIEU_DB (dùng cho test)."""
    return Path(os.environ.get("SOCHITIEU_DB", "data/sochitieu.db"))


def connect() -> sqlite3.Connection:
    path = db_path()
    if path.parent and str(path.parent) != ".":
        path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def migrate(conn: sqlite3.Connection) -> None:
    """Áp dụng lần lượt các migration còn thiếu dựa trên PRAGMA user_version."""
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    for v in sorted(MIGRATIONS):
        if v <= version:
            continue
        with conn:  # transaction
            for stmt in MIGRATIONS[v]:
                conn.execute(stmt)
            conn.execute(f"PRAGMA user_version = {v}")
        version = v


def seed(conn: sqlite3.Connection) -> None:
    """Tạo sẵn danh mục tiếng Việt cho lần chạy đầu tiên."""
    count = conn.execute("SELECT COUNT(*) FROM categories").fetchone()[0]
    if count:
        return
    with conn:
        for i, (name, kind, icon) in enumerate(DEFAULT_CATEGORIES):
            conn.execute(
                "INSERT INTO categories(name, kind, icon, sort) VALUES (?,?,?,?)",
                (name, kind, icon, i),
            )


def init_db() -> None:
    conn = connect()
    try:
        migrate(conn)
        seed(conn)
    finally:
        conn.close()
