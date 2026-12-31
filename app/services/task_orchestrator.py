#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/31 16:20
# @Author : hgr
# @File : task_orchestrator.py
# @Software: PyCharm
"""
desc:
TaskOrchestrator

负责协调 Task 的完整生命周期：
1. 启动 Plan 生成
2. 调用 PlannerService 生成并持久化 Plan
3. 调用 TaskWorker 执行 Plan
"""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.services.plan_service import start_plan_generation
from app.services.planner_service import generate_and_persist_plan
from app.workers.factory import create_task_worker


async def run_task_pipeline(
    task_id: uuid.UUID,
    session_factory: async_sessionmaker[AsyncSession],
) -> dict:
    """
    执行 Task 的完整 Plan-Execute 流程。
    """

    # 第一阶段：Plan
    async with session_factory() as db:

        # 1. 将 Task 状态更新为 planning
        await start_plan_generation(
            db=db,
            task_id=task_id,
        )

        # 2. 调用 Planner，生成并保存 Plan
        planning_result = await generate_and_persist_plan(
            db=db,
            task_id=task_id,
        )

    # 第二阶段：Execute

    # 3. 创建 TaskWorker
    worker = create_task_worker(
        session_factory=session_factory,
        max_concurrency=3,
    )

    # 4. 执行已经持久化的 Plan
    execution_result = await worker.run(task_id)

    return {
        "task_id": str(task_id),
        "planning": planning_result,
        "execution": execution_result,
        "success": execution_result["task_status"] == "completed",
    }