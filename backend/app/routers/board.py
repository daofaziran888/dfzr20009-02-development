"""经费排课看板与经费核销接口：把各班用款与档期同时呈现，并确认开班用款承诺。"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.schemas import ActionResult
from app.services import service_for
from app.services.fund_commitment import CommitmentService
from app.store import store

router = APIRouter(prefix="/api", tags=["经费排课看板"])


class WriteOffPayload(BaseModel):
    commitment_id: int
    amount: float
    receipt_no: str


def _enrich_commitment(row: dict[str, Any],
                       commitments: CommitmentService) -> dict[str, Any]:
    funding = store.find("funding", row.get("funding_id"))
    training = store.find("training", row.get("training_id"))
    requested = float(row.get("申请金额", 0) or 0)
    spent = float(row.get("已用金额", 0) or 0)
    return {
        **row,
        "拨款来源": funding.get("拨款来源") if funding else None,
        "拨款状态": funding.get("status") if funding else None,
        "拨款金额": funding.get("金额") if funding else None,
        "课程登记编号": training.get("登记编号") if training else None,
        "授课师傅": training.get("授课师傅") if training else None,
        "课程状态": training.get("status") if training else None,
        "承诺剩余": round(max(0.0, requested - spent), 2),
        "回执明细": row.get("receipts", []),
    }


@router.get("/schedule-board")
def schedule_board() -> dict[str, Any]:
    """经费排课看板：拨款余额、用款承诺与各班档期同屏可见。"""
    commitments = CommitmentService()
    funds: list[dict[str, Any]] = []
    for funding in store.rows("funding"):
        funding_id = int(funding["id"])
        withdrawn = funding.get("status") == "已撤回"
        amount = float(funding.get("金额", 0) or 0)
        spent = commitments.spent_total(funding_id)
        reserved = commitments.reserved_total(funding_id)
        funds.append({
            **funding,
            "已用金额": spent,
            "在途预留": reserved,
            "可承诺余额": 0.0 if withdrawn else round(amount - spent - reserved, 2),
            "余额可用": not withdrawn,
        })

    raw_commitments = list(store.rows(commitments.MODULE))
    commitment_rows = [_enrich_commitment(row, commitments) for row in raw_commitments]

    # 档期：培训课程与对应承诺同时呈现。
    schedule: list[dict[str, Any]] = []
    for training in store.rows("training"):
        linked = next(
            (row for row in raw_commitments
             if row.get("training_id") == training.get("id")),
            None,
        )
        schedule.append({
            "training_id": training.get("id"),
            "课程名称": training.get("课程名称"),
            "登记编号": training.get("登记编号"),
            "授课师傅": training.get("授课师傅"),
            "学时安排": training.get("学时安排"),
            "课程状态": training.get("status"),
            "进场日期": linked.get("进场日期") if linked else None,
            "材料送齐日": linked.get("材料送齐日") if linked else None,
            "承诺编号": linked.get("登记编号") if linked else None,
            "承诺状态": linked.get("status") if linked else None,
            "申请金额": linked.get("申请金额") if linked else None,
            "funding_id": linked.get("funding_id") if linked else training.get("funding_id"),
        })

    return {
        "funds": funds,
        "commitments": commitment_rows,
        "schedule": schedule,
    }


@router.post("/funding/{funding_id}/write-off", response_model=ActionResult)
def write_off(funding_id: int, payload: WriteOffPayload) -> ActionResult:
    """传承经费工作台凭开班用款承诺办理实际核销，重复回执只扣一次。"""
    service = service_for("funding")
    if service is None or service.get_entry(funding_id) is None:
        raise HTTPException(status_code=404, detail=f"经费记录 {funding_id} 不存在或已归档")
    receipt_no = payload.receipt_no.strip()
    if not receipt_no:
        return ActionResult(ok=False, message="付款回执编号不能为空")
    entry, message = service.write_off(
        funding_id, payload.commitment_id, float(payload.amount), receipt_no)
    return ActionResult(ok=entry is not None, message=message, entry=entry)
