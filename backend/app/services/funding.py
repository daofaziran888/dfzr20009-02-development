"""传承经费领域服务：核销经费时校验拨款有效率，被培训课程引用。

经费工作台关联开班用款承诺，凭承诺办理实际核销；重复付款回执只扣一次。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class FundingService(BaseModuleService):
    MODULE = "funding"
    ENTITY = "经费记录"
    OPERATION_TERM = "核销经费"
    ACTION_HOLD = None
    LIST_FIELDS = ["拨款来源", "金额", "用途说明", "审核日期", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["拨款来源", "金额", "用途说明"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"核销经费": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def _commitment_service(self):
        # 延迟导入，避免与服务注册表互相引用形成循环。
        from app.services.fund_commitment import CommitmentService
        return CommitmentService()

    def list_entries(self, *args: Any, **kwargs: Any) -> tuple[list[dict[str, Any]], int]:
        items, total = super().list_entries(*args, **kwargs)
        commitments = self._commitment_service()
        for item in items:
            funding_id = int(item["id"])
            spent = commitments.spent_total(funding_id)
            reserved = commitments.reserved_total(funding_id)
            amount = float(item.get("金额", 0) or 0)
            withdrawn = item.get("status") == "已撤回"
            item["已用金额"] = spent
            item["在途预留"] = reserved
            # 已撤回拨款不得当作可用余额。
            item["可承诺余额"] = 0.0 if withdrawn else round(amount - spent - reserved, 2)
            item["余额可用"] = not withdrawn
        return items, total

    def write_off(
        self,
        funding_id: int,
        commitment_id: int,
        amount: float,
        receipt_no: str,
    ) -> tuple[dict[str, Any] | None, str]:
        """经费工作台凭开班用款承诺办理实际核销。"""
        return self._commitment_service().write_off(
            funding_id, commitment_id, amount, receipt_no)

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        with store.edit(self.MODULE):
            result = self._run_action(entry_id, action)
            if result[0] is None:
                return result
            entry = result[0]
            # 核销经费时标记为已验证
            if action == "核销经费":
                entry["is_verified"] = True
        # 撤回经费时联动撤回关联培训，并释放尚未使用的开班用款承诺。
        if action == "撤回记录":
            self._commitment_service().release_for_withdrawn_funding(entry_id)
            with store.edit("training"):
                trainings = store.cross_ref("training", "funding_id", entry_id)
                for tr in trainings:
                    if tr.get("status") == "已确认":
                        tr["status"] = "已撤回"
                        tr["pending"] = False
                        tr["abnormal"] = True
        return result

    def domain_snapshot(self) -> dict[str, Any]:
        base = super().domain_snapshot()
        rows = store.rows(self.MODULE)
        base["verified"] = sum(1 for r in rows if r.get("is_verified"))
        return base
