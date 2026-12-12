"""Test cho so-chi-tieu — chạy: pytest -q

Dùng DB tạm qua biến môi trường SOCHITIEU_DB, không đụng dữ liệu thật.
"""

import os
import tempfile

os.environ["SOCHITIEU_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_categories_seeded(client):
    r = client.get("/api/categories")
    assert r.status_code == 200
    names = [c["name"] for c in r.json()]
    assert "Ăn uống" in names and "Lương" in names


def test_create_and_report(client):
    cats = {c["name"]: c for c in client.get("/api/categories").json()}
    eat = cats["Ăn uống"]

    # 2 khoản chi + 1 thu nhập trong tháng 7/2026
    for amount, note in [(35000, "cơm trưa"), (15000, "cà phê")]:
        r = client.post("/api/transactions", json={
            "ts": "2026-07-05", "amount": amount, "kind": "expense",
            "category_id": eat["id"], "note": note})
        assert r.status_code == 201

    salary = cats["Lương"]
    client.post("/api/transactions", json={
        "ts": "2026-07-01", "amount": 5000000, "kind": "income",
        "category_id": salary["id"], "note": "lương tháng 7"})

    rep = client.get("/api/report?month=2026-07").json()
    assert rep["expense"] == 50000
    assert rep["income"] == 5000000
    assert rep["net"] == 4950000
    assert rep["by_category"][0]["name"] == "Lương"  # cao nhất lên đầu


def test_kind_must_match_category(client):
    cats = client.get("/api/categories").json()
    salary_id = next(c["id"] for c in cats if c["name"] == "Lương")
    r = client.post("/api/transactions", json={
        "ts": "2026-07-05", "amount": 1000, "kind": "expense",
        "category_id": salary_id, "note": "sai loại"})
    assert r.status_code == 422


def test_budget_over(client):
    cats = {c["name"]: c for c in client.get("/api/categories").json()}
    eat = cats["Ăn uống"]
    r = client.post("/api/budgets", json={
        "month": "2026-07", "category_id": eat["id"], "limit_amount": 40000})
    assert r.status_code == 201

    rep = client.get("/api/report?month=2026-07").json()
    b = rep["budgets"][0]
    assert b["spent"] == 50000 and b["over"] is True  # vượt 40k

    # đặt lại cùng tháng -> cập nhật, không nhân đôi
    client.post("/api/budgets", json={
        "month": "2026-07", "category_id": eat["id"], "limit_amount": 100000})
    rep2 = client.get("/api/report?month=2026-07").json()
    assert len(rep2["budgets"]) == 1 and rep2["budgets"][0]["over"] is False


def test_negative_amount_rejected(client):
    cats = client.get("/api/categories").json()
    r = client.post("/api/transactions", json={
        "ts": "2026-07-05", "amount": -5000, "kind": "expense",
        "category_id": cats[0]["id"], "note": ""})
    assert r.status_code == 422


def test_export_import_roundtrip(client):
    csv_text = client.get("/api/export.csv?month=2026-07").text
    assert "Ăn uống" in csv_text

    # sửa 1 dòng sang tháng khác rồi nhập lại vào DB hiện tại -> tạo mới
    r = client.post("/api/import", json={"csv": csv_text})
    assert r.status_code == 200
    assert r.json()["added"] == 3

    rep = client.get("/api/report?month=2026-07").json()
    assert rep["expense"] == 100000  # nhân đôi sau khi import


def test_delete_transaction(client):
    items = client.get("/api/transactions?month=2026-07&kind=expense").json()["items"]
    tx_id = items[0]["id"]
    assert client.delete(f"/api/transactions/{tx_id}").status_code == 200
    assert client.delete(f"/api/transactions/{tx_id}").status_code == 404
