"""经费排课看板与开班用款承诺测试。

覆盖：
- 同一笔 3000 元拨款、两笔 2000 元申请，按分核算且不透支，先到先得；
- 原拨款撤回后不得开新班、不得当作可用余额；
- 改期取消释放未用承诺，已发生用款保留在原课程；
- 经费工作台凭承诺核销，重复付款回执只扣一次。
"""
from __future__ import annotations

import json
import sqlite3
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.seed import SEED_ROWS
from app.store import store

client = TestClient(app)


@pytest.fixture(autouse=True)
def setup_db(monkeypatch):
    tmpdir = tempfile.mkdtemp()
    db_path = f"{tmpdir}/test_board.sqlite3"
    monkeypatch.setenv("WORKBENCH_DB", db_path)
    p = Path(db_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(str(p))
    db.execute("CREATE TABLE IF NOT EXISTS modules (name TEXT PRIMARY KEY, records TEXT NOT NULL)")
    db.executemany(
        "INSERT OR IGNORE INTO modules VALUES (?,?)",
        [(name, json.dumps(rows, ensure_ascii=False)) for name, rows in SEED_ROWS.items()],
    )
    db.commit()
    db.close()
    store.path = p
    store.active.set(None)
    store.__init__()
    yield


def _board():
    resp = client.get("/api/schedule-board")
    assert resp.status_code == 200
    return resp.json()


def _fund_6():
    return next(f for f in _board()["funds"] if f["id"] == 6)


# ---------- 看板：用款与档期同屏可见 ----------

def test_board_shows_funds_commitments_and_schedule():
    data = _board()
    fund = next(f for f in data["funds"] if f["id"] == 6)
    assert fund["金额"] == 3000.0
    assert fund["已用金额"] == 0.0
    assert fund["在途预留"] == 0.0
    assert fund["可承诺余额"] == 3000.0
    assert fund["余额可用"] is True

    commitments = data["commitments"]
    assert {c["课程名称"] for c in commitments} == {"传统木雕A班", "传统木雕B班"}
    assert all(c["status"] == "待确认" for c in commitments)

    schedule = {row["课程名称"]: row for row in data["schedule"]}
    assert schedule["传统木雕A班"]["进场日期"] == "2026-12-01"
    assert schedule["传统木雕B班"]["进场日期"] == "2026-11-30"
    assert schedule["传统木雕A班"]["申请金额"] == 2000.0


# ---------- 同一笔拨款只剩 3000，两门各 2000，按分核算不透支 ----------

def test_only_one_commitment_fits_and_balance_is_earmarked():
    # A 班材料先送齐，先确认承诺。
    resp = client.post("/api/fund_commitment/1/actions", json={"action": "确认承诺"})
    assert resp.status_code == 200
    assert resp.json()["ok"] is True

    fund = _fund_6()
    assert fund["在途预留"] == 2000.0
    assert fund["可承诺余额"] == 1000.0

    # B 班今天进场也要 2000，但只剩 1000 可承诺，禁止透支。
    resp = client.post("/api/fund_commitment/2/actions", json={"action": "确认承诺"})
    assert resp.json()["ok"] is False
    assert "不得透支" in resp.json()["message"]

    b = store.find("fund_commitment", 2)
    assert b["status"] == "待确认"


# ---------- 获准班级在经费列表办理 600 元核销 ----------

def test_write_off_against_confirmed_commitment():
    assert client.post("/api/fund_commitment/1/actions", json={"action": "确认承诺"}).json()["ok"]

    resp = client.post("/api/funding/6/write-off", json={
        "commitment_id": 1, "amount": 600.0, "receipt_no": "RCP-600-01"
    })
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is True
    commitment = body["entry"]
    assert commitment["已用金额"] == 600.0

    fund = _fund_6()
    # 已用 600，在途预留降为 1400，可承诺余额仍为 1000。
    assert fund["已用金额"] == 600.0
    assert fund["在途预留"] == 1400.0
    assert fund["可承诺余额"] == 1000.0


def test_duplicate_receipt_only_deducted_once():
    assert client.post("/api/fund_commitment/1/actions", json={"action": "确认承诺"}).json()["ok"]
    payload = {"commitment_id": 1, "amount": 600.0, "receipt_no": "RCP-DUP"}
    first = client.post("/api/funding/6/write-off", json=payload).json()
    assert first["ok"] is True
    assert first["entry"]["已用金额"] == 600.0

    second = client.post("/api/funding/6/write-off", json=payload).json()
    assert second["ok"] is True
    assert "只扣一次" in second["message"]
    # 重复回执不增加已用金额。
    assert store.find("fund_commitment", 1)["已用金额"] == 600.0


def test_duplicate_receipt_deducted_across_commitments():
    # 同一拨款下，回执在不同承诺之间也只扣一次。
    assert client.post("/api/fund_commitment/1/actions", json={"action": "确认承诺"}).json()["ok"]
    first = client.post("/api/funding/6/write-off", json={
        "commitment_id": 1, "amount": 300.0, "receipt_no": "RCP-X"
    }).json()
    assert first["ok"] is True

    # A 班改期取消后 B 班接手；已用过的回执在 B 班核销时仍应去重。
    assert client.post("/api/fund_commitment/1/actions", json={"action": "释放承诺"}).json()["ok"]
    assert client.post("/api/fund_commitment/2/actions", json={"action": "确认承诺"}).json()["ok"]

    dup = client.post("/api/funding/6/write-off", json={
        "commitment_id": 2, "amount": 300.0, "receipt_no": "RCP-X"
    }).json()
    assert dup["ok"] is True
    assert "只扣一次" in dup["message"]
    assert store.find("fund_commitment", 2)["已用金额"] == 0.0


def test_write_off_cannot_exceed_commitment():
    assert client.post("/api/fund_commitment/1/actions", json={"action": "确认承诺"}).json()["ok"]
    resp = client.post("/api/funding/6/write-off", json={
        "commitment_id": 1, "amount": 2001.0, "receipt_no": "RCP-BIG"
    })
    assert resp.json()["ok"] is False
    assert "不得透支" in resp.json()["message"]


def test_write_off_requires_confirmed_commitment():
    resp = client.post("/api/funding/6/write-off", json={
        "commitment_id": 2, "amount": 100.0, "receipt_no": "RCP-EARLY"
    })
    assert resp.json()["ok"] is False
    assert "尚未确认" in resp.json()["message"]


# ---------- 改期取消释放未用承诺，已发生用款保留 ----------

def test_release_keeps_spent_amount_and_frees_balance():
    assert client.post("/api/fund_commitment/1/actions", json={"action": "确认承诺"}).json()["ok"]
    assert client.post("/api/funding/6/write-off", json={
        "commitment_id": 1, "amount": 600.0, "receipt_no": "RCP-600"
    }).json()["ok"]

    # 把对应课程置为已确认，释放承诺时应联动标记改期取消。
    with store.edit("training"):
        store.find("training", 6)["status"] = "已确认"

    resp = client.post("/api/fund_commitment/1/actions", json={"action": "释放承诺"})
    body = resp.json()
    assert body["ok"] is True
    commitment = body["entry"]
    assert commitment["释放金额"] == 1400.0
    assert commitment["已用金额"] == 600.0  # 已发生用款保留在原课程

    assert store.find("training", 6)["status"] == "已撤回"

    fund = _fund_6()
    # 现金口径：3000 - 已用 600 = 2400，且无在途预留。
    assert fund["已用金额"] == 600.0
    assert fund["在途预留"] == 0.0
    assert fund["可承诺余额"] == 2400.0


def test_other_class_takes_over_with_returned_balance():
    # A 班确认 → 核销 600 → 改期取消释放。
    assert client.post("/api/fund_commitment/1/actions", json={"action": "确认承诺"}).json()["ok"]
    assert client.post("/api/funding/6/write-off", json={
        "commitment_id": 1, "amount": 600.0, "receipt_no": "RCP-A"
    }).json()["ok"]
    assert client.post("/api/fund_commitment/1/actions", json={"action": "释放承诺"}).json()["ok"]

    # 返还后可承诺余额 2400，B 班 2000 可接手续课。
    resp = client.post("/api/fund_commitment/2/actions", json={"action": "确认承诺"})
    assert resp.json()["ok"] is True
    fund = _fund_6()
    assert fund["可承诺余额"] == 400.0  # 2400 - 2000
    assert fund["已用金额"] == 600.0


# ---------- 原拨款撤回：不得开新班、不得当作可用余额 ----------

def test_withdrawn_funding_cannot_back_new_commitment():
    resp = client.post("/api/funding/6/actions", json={"action": "撤回记录"})
    assert resp.json()["ok"] is True

    fund = _fund_6()
    assert fund["余额可用"] is False
    assert fund["可承诺余额"] == 0.0

    resp = client.post("/api/fund_commitment/1/actions", json={"action": "确认承诺"})
    assert resp.json()["ok"] is False
    assert "原拨款已撤回" in resp.json()["message"]


def test_withdrawn_funding_releases_existing_commitments():
    assert client.post("/api/fund_commitment/1/actions", json={"action": "确认承诺"}).json()["ok"]
    assert client.post("/api/funding/6/write-off", json={
        "commitment_id": 1, "amount": 600.0, "receipt_no": "RCP-W"
    }).json()["ok"]

    assert client.post("/api/funding/6/actions", json={"action": "撤回记录"}).json()["ok"]

    commitment = store.find("fund_commitment", 1)
    assert commitment["status"] == "已释放"
    assert commitment["已用金额"] == 600.0  # 已发生用款保留
    assert commitment["释放金额"] == 1400.0

    # 撤回拨款下也不能再核销。
    resp = client.post("/api/funding/6/write-off", json={
        "commitment_id": 1, "amount": 10.0, "receipt_no": "RCP-W2"
    })
    assert resp.json()["ok"] is False


def test_training_blocked_when_funding_withdrawn():
    assert client.post("/api/funding/6/actions", json={"action": "撤回记录"}).json()["ok"]
    resp = client.post("/api/training/6/actions", json={"action": "开课登记"})
    assert resp.json()["ok"] is False
    assert "原拨款已撤回" in resp.json()["message"]
