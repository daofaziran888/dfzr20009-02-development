"""开班用款承诺领域服务：按分核算、不透支，凭承诺办理实际核销。

核心口径（同一笔拨款下）：
- 已用金额（已发生用款）：各承诺核销金额之和，已发生的用款始终保留在原课程。
- 在途预留：已确认承诺中尚未使用的部分（申请金额 - 已用金额）。
- 可承诺余额：拨款金额 - 已用金额 - 在途预留；剩余经费不得透支。
- 改期取消的班只释放尚未使用的承诺，已发生的用款保留在原课程。
- 原拨款已撤回时不得开新班，也不能把该拨款当作可用余额。
- 付款回执在同一拨款内去重，重复回执只扣一次。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class CommitmentService(BaseModuleService):
    MODULE = "fund_commitment"
    ENTITY = "开班用款承诺"
    OPERATION_TERM = "确认承诺"
    ACTION_HOLD = None
    LIST_FIELDS = [
        "登记编号", "课程名称", "申请金额", "申请说明", "材料送齐日",
        "进场日期", "负责人", "生效版本", "备注说明",
    ]
    REQUIRED_FIELDS = ["funding_id", "training_id", "课程名称", "申请金额"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已释放", "已驳回"]
    ACTION_RULES = {
        "确认承诺": "已确认",
        "提交确认": "待确认",
        "释放承诺": "已释放",
        "驳回申请": "已驳回",
    }
    NEGATIVE_ACTIONS = ["释放承诺", "驳回申请"]

    # ---------- 分核算口径 ----------

    def _rows_for_funding(self, funding_id: int) -> list[dict[str, Any]]:
        return [
            row for row in store.rows(self.MODULE)
            if row.get("funding_id") == funding_id
        ]

    def spent_total(self, funding_id: int) -> float:
        """该拨款下已发生的用款（核销）总额，始终保留在原课程。"""
        return round(
            sum(float(row.get("已用金额", 0) or 0)
                for row in self._rows_for_funding(funding_id)),
            2,
        )

    def reserved_total(self, funding_id: int) -> float:
        """在途预留：已确认但尚未使用的承诺额度。"""
        total = 0.0
        for row in self._rows_for_funding(funding_id):
            if row.get("status") == "已确认":
                total += max(0.0, float(row.get("申请金额", 0) or 0)
                             - float(row.get("已用金额", 0) or 0))
        return round(total, 2)

    def available_to_promise(self, funding_id: int) -> float:
        """可承诺余额；拨款已撤回时一律视为 0，不得再当作可用余额。"""
        funding = store.find("funding", funding_id)
        if funding is None or funding.get("status") == "已撤回":
            return 0.0
        amount = float(funding.get("金额", 0) or 0)
        return round(
            amount - self.spent_total(funding_id) - self.reserved_total(funding_id),
            2,
        )

    def receipt_used(self, funding_id: int, receipt_no: str,
                     exclude_id: int | None = None) -> bool:
        """同一拨款下付款回执是否已核销过（跨承诺去重）。"""
        for row in self._rows_for_funding(funding_id):
            if exclude_id is not None and row.get("id") == exclude_id:
                continue
            if receipt_no in [item.get("回执编号") for item in row.get("receipts", [])]:
                return True
        return False

    def receipt_used_in_commitment(self, commitment: dict[str, Any],
                                   receipt_no: str) -> bool:
        return any(
            item.get("回执编号") == receipt_no
            for item in commitment.get("receipts", [])
        )

    # ---------- 状态流转 ----------

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        with store.edit(self.MODULE):
            result = self._run_action(entry_id, action)
        if result[0] is None:
            return result
        # 改期取消联动课程：须在独立事务里改另一个模块，承诺事务先提交。
        if action == "释放承诺":
            training_id = result[0].get("training_id")
            if training_id is not None:
                with store.edit("training"):
                    training = store.find("training", training_id)
                    if training is not None and training.get("status") == "已确认":
                        training["status"] = "已撤回"
                        training["pending"] = False
                        training["abnormal"] = True
        return result

    def _run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        target = self.ACTION_RULES.get(action)
        if target is None:
            return None, f"动作「{action}」不属于{self.MODULE}可执行范围"

        if action == "确认承诺":
            funding = store.find("funding", entry.get("funding_id"))
            if funding is None:
                return None, "关联拨款不存在，无法确认开班用款承诺"
            if funding.get("status") == "已撤回":
                return None, "原拨款已撤回，不得开新班，也不能把该拨款当作可用余额"
            if funding.get("status") != "已确认":
                return None, (
                    f"关联拨款状态为{funding.get('status')}，"
                    "须先核销经费后才能确认开班用款承诺"
                )
            requested = float(entry.get("申请金额", 0) or 0)
            available = self.available_to_promise(entry["funding_id"])
            if requested > available:
                return None, (
                    f"剩余经费不足：申请{requested:.2f}元，"
                    f"可承诺余额仅{available:.2f}元，剩余经费不得透支"
                )

        if action == "释放承诺" and entry.get("status") != "已确认":
            return None, "仅已确认的承诺可以释放（改期/取消）"

        entry["status"] = target
        entry["pending"] = target in ("草稿", "待确认")
        entry["abnormal"] = action in self.NEGATIVE_ACTIONS

        if action == "释放承诺":
            # 改期取消：释放尚未使用的承诺，已发生的用款保留在原课程。
            entry["释放金额"] = round(
                max(0.0, float(entry.get("申请金额", 0) or 0)
                    - float(entry.get("已用金额", 0) or 0)),
                2,
            )
            return entry, (
                f"{self.ENTITY}已释放，释放未用承诺{entry['释放金额']:.2f}元，"
                f"已发生用款{float(entry.get('已用金额', 0) or 0):.2f}元保留在原课程"
            )

        return entry, f"{self.ENTITY}已{action}"

    # ---------- 实际核销：传承经费工作台凭承诺办理 ----------

    def write_off(
        self,
        funding_id: int,
        commitment_id: int,
        amount: float,
        receipt_no: str,
    ) -> tuple[dict[str, Any] | None, str]:
        """凭开班用款承诺办理实际核销；重复付款回执只扣一次。"""
        with store.edit(self.MODULE):
            commitment = store.find(self.MODULE, commitment_id)
            if commitment is None:
                return None, f"开班用款承诺 {commitment_id} 不存在或已归档"
            if commitment.get("funding_id") != funding_id:
                return None, "该承诺不属于所选拨款，无法核销"
            funding = store.find("funding", funding_id)
            if funding is None:
                return None, "拨款不存在，无法核销"
            if funding.get("status") == "已撤回":
                return None, "原拨款已撤回，不得办理新的核销"
            if commitment.get("status") != "已确认":
                return None, "用款承诺尚未确认，不能凭它办理实际核销"
            if amount <= 0:
                return None, "核销金额必须大于0"

            # 同一拨款下付款回执去重：重复回执只扣一次。
            if self.receipt_used(funding_id, receipt_no, exclude_id=commitment_id) or \
                    self.receipt_used_in_commitment(commitment, receipt_no):
                commitment.setdefault("receipts", []).append({
                    "回执编号": receipt_no,
                    "金额": 0.0,
                    "重复": True,
                    "说明": "重复付款回执，只扣一次",
                })
                return commitment, f"付款回执{receipt_no}已核销过，重复回执只扣一次，本次不扣款"

            remaining_commitment = round(
                float(commitment.get("申请金额", 0) or 0)
                - float(commitment.get("已用金额", 0) or 0),
                2,
            )
            if amount > remaining_commitment:
                return None, (
                    f"核销金额{amount:.2f}元超过承诺剩余额度"
                    f"{remaining_commitment:.2f}元，剩余经费不得透支"
                )

            commitment["已用金额"] = round(
                float(commitment.get("已用金额", 0) or 0) + amount, 2)
            commitment.setdefault("receipts", []).append({
                "回执编号": receipt_no,
                "金额": round(amount, 2),
                "重复": False,
            })
            return commitment, (
                f"已凭承诺{commitment.get('登记编号')}核销{amount:.2f}元，"
                f"承诺累计已用{commitment['已用金额']:.2f}元"
            )

    # ---------- 拨款撤回联动：释放其全部在途承诺，已用款保留 ----------

    def release_for_withdrawn_funding(self, funding_id: int) -> list[dict[str, Any]]:
        released: list[dict[str, Any]] = []
        with store.edit(self.MODULE):
            for row in self._rows_for_funding(funding_id):
                if row.get("status") == "已确认":
                    row["status"] = "已释放"
                    row["pending"] = False
                    row["abnormal"] = True
                    row["释放金额"] = round(
                        max(0.0, float(row.get("申请金额", 0) or 0)
                            - float(row.get("已用金额", 0) or 0)),
                        2,
                    )
                    released.append(row)
        return released

    def domain_snapshot(self) -> dict[str, Any]:
        base = super().domain_snapshot()
        rows = store.rows(self.MODULE)
        base["committed_amount"] = round(
            sum(float(r.get("申请金额", 0) or 0)
                for r in rows if r.get("status") == "已确认"),
            2,
        )
        base["spent_amount"] = round(
            sum(float(r.get("已用金额", 0) or 0) for r in rows), 2)
        return base
