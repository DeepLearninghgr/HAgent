#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/31 11:44
# @Author : hgr
# @File : test_plan_service.py
# @Software: PyCharm
"""
desc:
    验证规划成功、规划失败和重复启动
"""


import asyncio
import uuid

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.core.dev import DEV_USER_ID
from app.models import Task, TaskStatus, Plan, PlanStatus
from app.schemas.plan import PlanCreate
from app.services.plan_service import (
    start_plan_generation,
    create_plan,
    fail_plan_generation,
    TaskStateError,
)


async def create_test_task() -> uuid.UUID:
    """创建独立测试 Task，避免影响已有数据。"""
    async with AsyncSessionLocal() as db:
        task = Task(
            user_id=DEV_USER_ID,
            input="测试 Plan Service 生命周期",
            status=TaskStatus.PENDING.value,
        )
        db.add(task)
        await db.commit()
        await db.refresh(task)
        return task.id


def build_test_plan() -> PlanCreate:
    """构造一个包含两个 Step 的测试 Plan。"""
    return PlanCreate.model_validate({
        "steps": [
            {
                "step_key": "analyze",
                "name": "任务分析",
                "description": "分析用户任务",
                "display_order": 1,
            },
            {
                "step_key": "write",
                "name": "生成报告",
                "description": "根据分析结果生成报告",
                "display_order": 2,
            },
        ],
        "dependencies": [
            {
                "step_key": "write",
                "depends_on_step_key": "analyze",
            }
        ],
    })


async def get_task(task_id: uuid.UUID) -> Task:
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(Task).where(Task.id == task_id)
        )
        return result.scalar_one()


async def test_success_flow():
    print("\n========== 测试一：规划成功 ==========")

    task_id = await create_test_task()
    print(f"测试 Task：{task_id}")

    async with AsyncSessionLocal() as db:
        task = await start_plan_generation(db, task_id)
        assert task.status == TaskStatus.PLANNING.value
        print("1. pending → planning：通过")

    async with AsyncSessionLocal() as db:
        plan = await create_plan(
            db,
            task_id,
            build_test_plan(),
        )
        print(f"2. 创建 Plan V{plan.version}：通过")

    task = await get_task(task_id)
    assert task.status == TaskStatus.READY.value
    assert task.current_plan_id == plan.id
    print("3. planning → ready：通过")
    print("4. current_plan_id 更新：通过")

    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(Plan).where(Plan.id == plan.id)
        )
        saved_plan = result.scalar_one()
        assert saved_plan.status == PlanStatus.ACTIVE.value

    print("5. Plan 状态为 active：通过")


async def test_fail_flow():
    print("\n========== 测试二：规划失败 ==========")

    task_id = await create_test_task()

    async with AsyncSessionLocal() as db:
        await start_plan_generation(db, task_id)

    async with AsyncSessionLocal() as db:
        task = await fail_plan_generation(
            db,
            task_id,
            "模拟 Planner 生成失败",
        )
        assert task.status == TaskStatus.FAILED.value
        print("1. planning → failed：通过")
        assert task.error_message == "模拟 Planner 生成失败"
        print("2. error_message 保存：通过")


async def test_duplicate_start():
    print("\n========== 测试三：重复启动规划 ==========")

    task_id = await create_test_task()

    async with AsyncSessionLocal() as db:
        await start_plan_generation(db, task_id)

    try:
        async with AsyncSessionLocal() as db:
            await start_plan_generation(db, task_id)
    except TaskStateError:
        print("1. 第二次启动被拒绝：通过")
    else:
        raise AssertionError("重复启动规划没有被拒绝")

    task = await get_task(task_id)
    assert task.status == TaskStatus.PLANNING.value
    print("2. Task 状态仍为 planning：通过")


async def test_replan_flow():
    print("\n========== 测试四：重新规划与 Plan 版本管理 ==========")

    task_id = await create_test_task()

    # 第一次规划：生成 Plan V1
    async with AsyncSessionLocal() as db:
        await start_plan_generation(db, task_id)

    async with AsyncSessionLocal() as db:
        plan_v1 = await create_plan(
            db,
            task_id,
            build_test_plan(),
        )

    assert plan_v1.version == 1
    assert plan_v1.status == PlanStatus.ACTIVE.value
    print("1. 首次规划生成 Plan V1：通过")

    # 第二次规划：重新进入 planning
    async with AsyncSessionLocal() as db:
        task = await start_plan_generation(db, task_id)

    assert task.status == TaskStatus.PLANNING.value
    print("2. Task 重新进入 planning：通过")

    # 第二次规划成功：生成 Plan V2
    async with AsyncSessionLocal() as db:
        plan_v2 = await create_plan(
            db,
            task_id,
            build_test_plan(),
        )

    assert plan_v2.version == 2
    print("3. 第二次规划生成 Plan V2：通过")

    # 检查两个 Plan 的状态
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(Plan).where(Plan.task_id == task_id)
        )
        plans = result.scalars().all()

        plans_by_version = {
            plan.version: plan for plan in plans
        }

        assert plans_by_version[1].status == PlanStatus.SUPERSEDED.value
        assert plans_by_version[2].status == PlanStatus.ACTIVE.value

    print("4. Plan V1 变为 superseded：通过")
    print("5. Plan V2 保持 active：通过")

    # 检查 Task 指向最新 Plan
    task = await get_task(task_id)

    assert task.current_plan_id == plan_v2.id
    assert task.status == TaskStatus.READY.value

    print("6. current_plan_id 指向 Plan V2：通过")
    print("7. Task 状态为 ready：通过")


async def main():
    await test_success_flow()
    await test_fail_flow()
    await test_duplicate_start()
    await test_replan_flow()

    print("\n========== 所有测试通过 ==========")


if __name__ == "__main__":
    asyncio.run(main())

