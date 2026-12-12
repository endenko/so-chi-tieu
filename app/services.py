"""Logic báo cáo & ngân sách — tách khỏi route để dễ test.

Tham khảo cách trình bày (không copy code):
- ExpenseOwl: báo cáo tháng = thu / chi / net + biểu đồ theo danh mục.
- Firefly III: ngân sách theo danh mục có "đã tiêu / hạn mức / %".
"""

from __future__ import annotations

import csv
import io
from datetime import date
from typing import Any

import sqlite3


def month_of(d: date | None = None) -> str:
    d = d or date.today()
    return d.strftime("%Y-%m")


def shift_month(month: str, delta: int) -> str:
    y, m = map(int, month.split("-"))
    m += delta
    y += (m - 1) // 12
    m = (m - 1) % 12 + 1
    return f"{y:04d}-{m:02d}"


def monthly_report(conn: sqlite3.Connection, month: str) -> dict[str, Any]:
    """Tổng hợp 1 tháng: totals, theo danh mục, tiến độ ngân sách."""
    totals = {"income": 0, "expense": 0}
    for row in conn.execute(
        """SELECT kind, COALESCE(SUM(amount),0) AS total
           FROM transactions WHERE substr(ts,1,7) = ? GROUP BY kind""",
        (month,),
    ):
        totals[row["kind"]] = row["total"]

    by_cat = [
        dict(r)
        for r in conn.execute(
            """SELECT c.id, c.name, c.icon, t.kind,
                      COUNT(*) AS count, SUM(t.amount) AS total
               FROM transactions t JOIN categories c ON c.id = t.category_id
              WHERE substr(t.ts,1,7) = ?
              GROUP BY c.id, t.kind
              ORDER BY total DESC""",
            (month,),
        )
    ]

    budgets = []
    for r in conn.execute(
        """SELECT b.category_id, c.name, c.icon, b.limit_amount,
                  COALESCE(SUM(t.amount), 0) AS spent
             FROM budgets b
             JOIN categories c ON c.id = b.category_id
        LEFT JOIN transactions t
               ON t.category_id = b.category_id
              AND t.kind = 'expense'
              AND substr(t.ts,1,7) = b.month
            WHERE b.month = ?
            GROUP BY b.id
            ORDER BY c.sort""",
        (month,),
    ):
        pct = round(r["spent"] * 100.0 / r["limit_amount"], 1) if r["limit_amount"] else 0
        budgets.append({**dict(r), "pct": pct, "over": r["spent"] > r["limit_amount"]})

    return {
        "month": month,
        "income": totals["income"],
        "expense": totals["expense"],
        "net": totals["income"] - totals["expense"],
        "by_category": by_cat,
        "budgets": budgets,
    }


def trend(conn: sqlite3.Connection, end_month: str, months: int = 6) -> list[dict[str, Any]]:
    """Thu/chi của N tháng gần nhất (tính ngược từ end_month)."""
    out = []
    for i in range(months - 1, -1, -1):
        m = shift_month(end_month, -i)
        income = expense = 0
        for row in conn.execute(
            """SELECT kind, COALESCE(SUM(amount),0) AS total
               FROM transactions WHERE substr(ts,1,7) = ? GROUP BY kind""",
            (m,),
        ):
            if row["kind"] == "income":
                income = row["total"]
            else:
                expense = row["total"]
        out.append({"month": m, "income": income, "expense": expense})
    return out


def export_csv(conn: sqlite3.Connection, month: str | None = None) -> str:
    """Xuất CSV (có BOM để Excel hiển thị tiếng Việt đúng)."""
    sql = """SELECT t.ts, t.kind, c.name AS category, t.amount, t.note
               FROM transactions t JOIN categories c ON c.id = t.category_id"""
    args: tuple = ()
    if month:
        sql += " WHERE substr(t.ts,1,7) = ?"
        args = (month,)
    sql += " ORDER BY t.ts, t.id"

    buf = io.StringIO()
    buf.write("\ufeff")  # BOM cho Excel
    w = csv.writer(buf)
    w.writerow(["Ngày", "Loại", "Danh mục", "Số tiền (đ)", "Ghi chú"])
    kind_vn = {"expense": "Chi", "income": "Thu"}
    for r in conn.execute(sql, args):
        w.writerow([r["ts"], kind_vn[r["kind"]], r["category"], r["amount"], r["note"]])
    return buf.getvalue()


def import_csv(conn: sqlite3.Connection, text: str) -> dict[str, int]:
    """Nhập CSV cùng định dạng export. Trả về số dòng thêm / bỏ qua.

    Chấp nhận: Ngày, Loại (Thu/Chi hoặc income/expense), Danh mục, Số tiền, Ghi chú.
    Danh mục chưa có sẽ được tạo tự động.
    """
    added = skipped = 0
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    cats = {
        (r["name"], r["kind"]): r["id"]
        for r in conn.execute("SELECT id, name, kind FROM categories")
    }
    with conn:
        for row in reader:
            try:
                ts = (row.get("Ngày") or "").strip()
                raw_kind = (row.get("Loại") or "Chi").strip().lower()
                kind = "income" if raw_kind in ("thu", "income", "thu nhập") else "expense"
                cat = (row.get("Danh mục") or "Khác").strip()
                amount = int(
                    float(
                        (row.get("Số tiền (đ)") or row.get("Số tiền") or "0")
                        .replace(".", "")
                        .replace(",", "")
                        .replace(" ", "")
                    )
                )
                note = (row.get("Ghi chú") or "").strip()
            except (ValueError, TypeError):
                skipped += 1
                continue
            if not ts or amount <= 0:
                skipped += 1
                continue
            key = (cat, kind)
            if key not in cats:
                cur = conn.execute(
                    "INSERT INTO categories(name, kind, icon) VALUES (?,?,?)",
                    (cat, kind, "📦"),
                )
                cats[key] = cur.lastrowid
            conn.execute(
                "INSERT INTO transactions(ts, amount, kind, category_id, note) VALUES (?,?,?,?,?)",
                (ts, amount, kind, cats[key], note),
            )
            added += 1
    return {"added": added, "skipped": skipped}
