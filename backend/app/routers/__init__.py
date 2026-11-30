"""业务路由汇总：看板等固定路径优先注册，通用资源路由放在其后。"""
from __future__ import annotations

from app.routers import board, resource

# board 含 /api/schedule-board 等固定路径，必须排在动态的 /api/{module} 之前。
ROUTERS = [board, resource]
