#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/31 16:21
# @Author : hgr
# @File : test_task_pipeline.py
# @Software: PyCharm
"""
desc:
    
"""

import asyncio
import uuid

from sqlalchemy import select

from app.core.database import AsyncSessionLocal, engine
from app.models import Plan, PlanStep, Task, TaskStatus
from app.services.task_orchestrator import run_task_pipeline


async def main():
    task_id = uuid.uuid4()

    try:
        # 1. 创建个人助手任务
        async with AsyncSessionLocal() as db:
            task = Task(
                id=task_id,
                user_id=uuid.uuid4(),
                input=(
                    "请根据你已有的知识，整理一份关于 Python asyncio "
                    "中协程、Task 和事件循环三者关系的中文学习说明。"
                    "要求说明三者的职责、相互关系，并给出一个简单示例。"
                ),
                status=TaskStatus.PENDING.value,
            )

            db.add(task)
            await db.commit()

        # 2. 启动完整任务链路
        result = await run_task_pipeline(
            task_id=task_id,
            session_factory=AsyncSessionLocal,
        )

        print("\n========== HAgent 完整任务执行结果 ==========")
        print(result)

        # 3. 检查最终数据库状态
        async with AsyncSessionLocal() as db:
            task = await db.get(Task, task_id)

            plan_result = await db.execute(
                select(Plan).where(
                    Plan.task_id == task_id
                )
            )
            plan = plan_result.scalar_one()

            step_result = await db.execute(
                select(PlanStep)
                .where(PlanStep.plan_id == plan.id)
                .order_by(PlanStep.display_order)
            )
            steps = step_result.scalars().all()

            print("\n========== 最终状态 ==========")
            print("Task 状态:", task.status)
            print("Plan 状态:", plan.status)
            print("Step 数量:", len(steps))

            for step in steps:
                print(
                    step.step_key,
                    step.status,
                    step.execution_type,
                )

            assert task.status == TaskStatus.COMPLETED.value
            assert len(steps) > 0
            assert all(step.status == "completed" for step in steps)

            print("\nHAgent 完整任务链路测试通过")

    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())