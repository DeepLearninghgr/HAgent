#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/31 16:17
# @Author : hgr
# @File : test_planner_service.py
# @Software: PyCharm
"""
desc:
    
"""
#!/usr/bin/env python
# -*- coding: utf-8 -*-

import asyncio
import uuid

from sqlalchemy import select

from app.core.database import AsyncSessionLocal, engine
from app.models import (
    Plan,
    PlanStep,
    PlanStepDependency,
    Task,
    TaskStatus,
)
from app.services.plan_service import start_plan_generation
from app.services.planner_service import generate_and_persist_plan


async def main():
    task_id = uuid.uuid4()

    try:
        # 1. 创建一个个人助手任务
        async with AsyncSessionLocal() as db:
            task = Task(
                id=task_id,
                user_id=uuid.uuid4(),
                input=(
                    "研究 LangGraph 的核心概念，"
                    "整理一份学习报告，"
                    "报告需要介绍 State、Node、Edge 和 Checkpoint。"
                ),
                status=TaskStatus.PENDING.value,
            )

            db.add(task)
            await db.commit()

        # 2. 将 Task 状态改为 planning
        async with AsyncSessionLocal() as db:
            await start_plan_generation(
                db=db,
                task_id=task_id,
            )

        # 3. 调用 PlannerService
        async with AsyncSessionLocal() as db:
            result = await generate_and_persist_plan(
                db=db,
                task_id=task_id,
            )

            print("\n========== PlannerService 执行结果 ==========")
            print(result)

        # 4. 检查数据库持久化结果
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

            dependency_result = await db.execute(
                select(PlanStepDependency)
                .join(
                    PlanStep,
                    PlanStep.id == PlanStepDependency.step_id,
                )
                .where(PlanStep.plan_id == plan.id)
            )
            dependencies = dependency_result.scalars().all()

            print("\n========== 数据库持久化检查 ==========")
            print("Task 状态:", task.status)
            print("Plan ID:", plan.id)
            print("Plan 版本:", plan.version)
            print("Plan 状态:", plan.status)
            print("Step 数量:", len(steps))
            print("Dependency 数量:", len(dependencies))

            for step in steps:
                print(
                    f"Step: {step.step_key}, "
                    f"名称: {step.name}, "
                    f"执行类型: {step.execution_type}, "
                    f"状态: {step.status}"
                )

            # 5. 断言
            assert task.status == TaskStatus.READY.value
            assert plan.status == "active"
            assert len(steps) > 0
            assert all(
                step.execution_type in ("agent", "tool")
                for step in steps
            )

            print("\nPlannerService 集成测试通过")

    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())