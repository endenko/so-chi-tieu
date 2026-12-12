"""so-chi-tieu — API FastAPI + phục vụ giao diện tĩnh.

Chạy:  uvicorn app.main:app --reload --port 8000
Docs:  /docs
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from . import db, services

app = FastAPI(title="Sổ Chi Tiêu", version="1.0.0")

BASE_DIR = Path(__file__).resolve().parent
db.init_db()


# ----------------------------- Schemas -----------------------------
class CategoryIn(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    kind: str = Field(pattern="^(expense|income)$")
    icon: str = "📦"


class TxIn(BaseModel):
    ts: str
    amount: int = Field(gt=0, description="Số tiền (đồng), số nguyên")
    kind: str = Field(pattern="^(expense|income)$")
    category_id: int
    note: str = ""

    @field_validator("ts")
    @classmethod
    def valid_date(cls, v: str) -> str:
        date.fromisoformat(v)  # raise nếu sai định dạng
        return v


class BudgetIn(BaseModel):
    month: str = Field(pattern=r"^\d{4}-\d{2}$")
    category_id: int
    limit_amount: int = Field(gt=0)


# ----------------------------- Categories -----------------------------
@app.get("/api/categories")
def list_categories():
    conn = db.connect()
    try:
        return [dict(r) for r in conn.execute(
            "SELECT * FROM categories ORDER BY sort, id")]
    finally:
        conn.close()


@app.post("/api/categories", status_code=201)
def create_category(body: CategoryIn):
    conn = db.connect()
    try:
        try:
            cur = conn.execute(
                "INSERT INTO categories(name, kind, icon, sort) VALUES (?,?,?,999)",
                (body.name.strip(), body.kind, body.icon),
            )
            conn.commit()
        except Exception:
            raise HTTPException(409, "Danh mục đã tồn tại")
        return {"id": cur.lastrowid}
    finally:
        conn.close()


# ----------------------------- Transactions -----------------------------
@app.get("/api/transactions")
def list_transactions(
    month: str | None = Query(None, pattern=r"^\d{4}-\d{2}$"),
    kind: str | None = Query(None, pattern="^(expense|income)$"),
    category_id: int | None = None,
    q: str | None = None,
    limit: int = Query(100, le=500),
    offset: int = 0,
):
    sql = """SELECT t.*, c.name AS category, c.icon
               FROM transactions t JOIN categories c ON c.id = t.category_id
              WHERE 1=1"""
    args: list = []
    if month:
        sql += " AND substr(t.ts,1,7) = ?"
        args.append(month)
    if kind:
        sql += " AND t.kind = ?"
        args.append(kind)
    if category_id:
        sql += " AND t.category_id = ?"
        args.append(category_id)
    if q:
        sql += " AND (t.note LIKE ? OR c.name LIKE ?)"
        args += [f"%{q}%", f"%{q}%"]
    count_sql = sql.replace(
        "SELECT t.*, c.name AS category, c.icon", "SELECT COUNT(*)", 1
    )
    sql += " ORDER BY t.ts DESC, t.id DESC LIMIT ? OFFSET ?"
    args += [limit, offset]

    conn = db.connect()
    try:
        total = conn.execute(count_sql, args[:-2]).fetchone()[0]
        rows = [dict(r) for r in conn.execute(sql, args)]
        return {"total": total, "items": rows}
    finally:
        conn.close()


@app.post("/api/transactions", status_code=201)
def create_transaction(body: TxIn):
    conn = db.connect()
    try:
        cat = conn.execute(
            "SELECT kind FROM categories WHERE id = ?", (body.category_id,)
        ).fetchone()
        if not cat:
            raise HTTPException(404, "Danh mục không tồn tại")
        if cat["kind"] != body.kind:
            raise HTTPException(422, "Loại giao dịch không khớp danh mục")
        cur = conn.execute(
            "INSERT INTO transactions(ts, amount, kind, category_id, note) VALUES (?,?,?,?,?)",
            (body.ts, body.amount, body.kind, body.category_id, body.note.strip()),
        )
        conn.commit()
        return {"id": cur.lastrowid}
    finally:
        conn.close()


@app.put("/api/transactions/{tx_id}")
def update_transaction(tx_id: int, body: TxIn):
    conn = db.connect()
    try:
        cur = conn.execute(
            "UPDATE transactions SET ts=?, amount=?, kind=?, category_id=?, note=? WHERE id=?",
            (body.ts, body.amount, body.kind, body.category_id, body.note.strip(), tx_id),
        )
        conn.commit()
        if cur.rowcount == 0:
            raise HTTPException(404, "Không tìm thấy giao dịch")
        return {"ok": True}
    finally:
        conn.close()


@app.delete("/api/transactions/{tx_id}")
def delete_transaction(tx_id: int):
    conn = db.connect()
    try:
        cur = conn.execute("DELETE FROM transactions WHERE id = ?", (tx_id,))
        conn.commit()
        if cur.rowcount == 0:
            raise HTTPException(404, "Không tìm thấy giao dịch")
        return {"ok": True}
    finally:
        conn.close()


# ----------------------------- Reports -----------------------------
@app.get("/api/report")
def report(month: str = Query(..., pattern=r"^\d{4}-\d{2}$")):
    conn = db.connect()
    try:
        return services.monthly_report(conn, month)
    finally:
        conn.close()


@app.get("/api/trend")
def trend(
    end_month: str = Query(..., pattern=r"^\d{4}-\d{2}$"),
    months: int = Query(6, ge=1, le=24),
):
    conn = db.connect()
    try:
        return services.trend(conn, end_month, months)
    finally:
        conn.close()


# ----------------------------- Budgets -----------------------------
@app.get("/api/budgets")
def list_budgets(month: str = Query(..., pattern=r"^\d{4}-\d{2}$")):
    conn = db.connect()
    try:
        rows = conn.execute(
            """SELECT b.*, c.name, c.icon,
                      COALESCE((SELECT SUM(t.amount) FROM transactions t
                                WHERE t.category_id=b.category_id
                                  AND t.kind='expense'
                                  AND substr(t.ts,1,7)=b.month),0) AS spent
                 FROM budgets b JOIN categories c ON c.id=b.category_id
                WHERE b.month=? ORDER BY c.sort""",
            (month,),
        )
        return [dict(r) for r in rows]
    finally:
        conn.close()


@app.post("/api/budgets", status_code=201)
def set_budget(body: BudgetIn):
    conn = db.connect()
    try:
        conn.execute(
            """INSERT INTO budgets(month, category_id, limit_amount) VALUES (?,?,?)
               ON CONFLICT(month, category_id) DO UPDATE SET limit_amount=excluded.limit_amount""",
            (body.month, body.category_id, body.limit_amount),
        )
        conn.commit()
        return {"ok": True}
    finally:
        conn.close()


@app.delete("/api/budgets/{budget_id}")
def delete_budget(budget_id: int):
    conn = db.connect()
    try:
        conn.execute("DELETE FROM budgets WHERE id = ?", (budget_id,))
        conn.commit()
        return {"ok": True}
    finally:
        conn.close()


# ----------------------------- CSV -----------------------------
@app.get("/api/export.csv", response_class=PlainTextResponse)
def export_month(month: str | None = Query(None, pattern=r"^\d{4}-\d{2}$")):
    conn = db.connect()
    try:
        data = services.export_csv(conn, month)
    finally:
        conn.close()
    filename = f"sochitieu-{month or 'all'}.csv"
    return PlainTextResponse(
        data,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@app.post("/api/import")
async def import_csv(payload: dict):
    text = payload.get("csv", "")
    if not text.strip():
        raise HTTPException(422, "CSV rỗng")
    conn = db.connect()
    try:
        return services.import_csv(conn, text)
    finally:
        conn.close()


# ----------------------------- Static UI -----------------------------
@app.get("/", include_in_schema=False)
def home():
    return RedirectResponse("/static/index.html")


app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
