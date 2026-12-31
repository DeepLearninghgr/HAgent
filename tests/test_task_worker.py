#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/31 15:32
# @Author : hgr
# @File : test_task_worker.py
# @Software: PyCharm
"""
desc:
    
"""


import asyncio
import uuid

from sqlalchemy import select

from app.core.database import AsyncSessionLocal, engine
from app.models import (
    Plan,
    PlanStatus,
    PlanStep,
    StepAttempt,
    StepStatus,
    Task,
    TaskStatus,
)
from app.workers.factory import create_task_worker


async def main():
    task_id = uuid.uuid4()

    try:
        # 1. 创建测试 Task
        async with AsyncSessionLocal() as db:
            task = Task(
                id=task_id,
                user_id=uuid.uuid4(),
                input=(
                    "招聘一名 Python 后端工程师，"
                    "要求熟悉 FastAPI、PostgreSQL、Redis，"
                    "具有 3 年以上开发经验。"
                ),
                status=TaskStatus.PENDING.value,
            )

            db.add(task)
            await db.commit()

        # 2. 创建 Plan 和 Step
        async with AsyncSessionLocal() as db:
            task = await db.get(Task, task_id)

            plan = Plan(
                task_id=task_id,
                version=1,
                status=PlanStatus.ACTIVE.value,
            )

            db.add(plan)
            await db.flush()

            step = PlanStep(
                plan_id=plan.id,
                step_key="analyze",
                name="招聘需求分析",
                description=(
                    "分析招聘需求，提取岗位名称、"
                    "核心技能、工作年限和缺失信息。"
                    "返回结构化 JSON。"
                ),
                display_order=1,
                status=StepStatus.PENDING.value,
            )

            db.add(step)
            await db.flush()

            task.current_plan_id = plan.id
            task.status = TaskStatus.READY.value

            await db.commit()

        # 3. 创建真实 Worker 并执行
        worker = create_task_worker(
            session_factory=AsyncSessionLocal,
            max_concurrency=3,
        )

        result = await worker.run(task_id)

        print("\n========== Task Worker 执行结果 ==========")
        print(result)

        # 4. 检查数据库最终状态
        async with AsyncSessionLocal() as db:
            task = await db.get(Task, task_id)

            step_result = await db.execute(
                select(PlanStep).where(
                    PlanStep.plan_id == plan.id
                )
            )
            saved_step = step_result.scalar_one()

            attempt_result = await db.execute(
                select(StepAttempt).where(
                    StepAttempt.step_id == saved_step.id
                )
            )
            attempts = attempt_result.scalars().all()

            print("\n========== 数据库状态检查 ==========")
            print("Task 状态:", task.status)
            print("Step 状态:", saved_step.status)
            print("Attempt 数量:", len(attempts))

            for attempt in attempts:
                print("Attempt 状态:", attempt.status)
                print("Attempt 输出:", attempt.output_data)

            assert task.status == TaskStatus.COMPLETED.value
            assert saved_step.status == StepStatus.COMPLETED.value
            assert len(attempts) == 1
            assert attempts[0].status == StepStatus.COMPLETED.value

            print("\nTask Worker 端到端测试通过")

    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())

