#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/31 14:36
# @Author : hgr
# @File : test_workflow_engine.py
# @Software: PyCharm
"""
desc:
    
"""

import asyncio
import uuid

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.core.dev import DEV_USER_ID
from app.models import Task, TaskStatus, PlanStep
from app.schemas.plan import PlanCreate
from app.services.plan_service import (
    start_plan_generation,
    create_plan,
)
from app.workflow.engine import WorkflowEngine, StepNode


async def create_workflow(payload: PlanCreate):
    """创建一份可供 Workflow Engine 执行的测试 Plan。"""

    async with AsyncSessionLocal() as db:
        task = Task(
            user_id=DEV_USER_ID,
            input="测试 Workflow Engine 的 DAG 执行",
            status=TaskStatus.PENDING.value,
        )
        db.add(task)
        await db.commit()
        await db.refresh(task)
        task_id = task.id

    async with AsyncSessionLocal() as db:
        await start_plan_generation(db, task_id)

    async with AsyncSessionLocal() as db:
        plan = await create_plan(db, task_id, payload)
        plan_id = plan.id

    return task_id, plan_id


def build_plan_one():
    """测试 DAG 顺序、并发和上下游数据传递。"""

    return PlanCreate.model_validate({
        "steps": [
            {
                "step_key": "research",
                "name": "资料研究",
                "description": "收集研究资料",
                "display_order": 1,
            },
            {
                "step_key": "collect",
                "name": "数据收集",
                "description": "收集相关数据",
                "display_order": 2,
            },
            {
                "step_key": "summarize",
                "name": "资料总结",
                "description": "总结研究资料",
                "display_order": 3,
            },
            {
                "step_key": "report",
                "name": "生成报告",
                "description": "综合资料和数据生成报告",
                "display_order": 4,
            },
        ],
        "dependencies": [
            {
                "step_key": "summarize",
                "depends_on_step_key": "research",
            },
            {
                "step_key": "report",
                "depends_on_step_key": "summarize",
            },
            {
                "step_key": "report",
                "depends_on_step_key": "collect",
            },
        ],
    })


def build_plan_two():
    """测试失败分支、跳过逻辑和独立分支继续执行。"""

    return PlanCreate.model_validate({
        "steps": [
            {
                "step_key": "fail_source",
                "name": "模拟失败节点",
                "description": "模拟一个执行失败的 Step",
                "display_order": 1,
            },
            {
                "step_key": "independent",
                "name": "独立任务",
                "description": "不依赖其他节点",
                "display_order": 2,
            },
            {
                "step_key": "blocked",
                "name": "受阻节点",
                "description": "依赖失败节点",
                "display_order": 3,
            },
            {
                "step_key": "downstream",
                "name": "下游节点",
                "description": "依赖被跳过的节点",
                "display_order": 4,
            },
            {
                "step_key": "final",
                "name": "独立分支最终节点",
                "description": "依赖独立任务",
                "display_order": 5,
            },
        ],
        "dependencies": [
            {
                "step_key": "blocked",
                "depends_on_step_key": "fail_source",
            },
            {
                "step_key": "downstream",
                "depends_on_step_key": "blocked",
            },
            {
                "step_key": "final",
                "depends_on_step_key": "independent",
            },
        ],
    })


async def test_dag_and_concurrency():
    print("\n========== 测试一：DAG、并发和数据传递 ==========")

    _, plan_id = await create_workflow(build_plan_one())

    active_count = 0
    max_active_count = 0
    lock = asyncio.Lock()
    execution_inputs = {}

    async def fake_executor(
        node: StepNode,
        input_data: dict,
    ) -> dict:

        nonlocal active_count, max_active_count

        async with lock:
            active_count += 1
            max_active_count = max(
                max_active_count,
                active_count,
            )

        try:
            print(f"开始执行：{node.step_key}")

            execution_inputs[node.step_key] = input_data

            await asyncio.sleep(0.3)

            print(f"执行完成：{node.step_key}")

            return {
                "step_key": node.step_key,
                "result": f"{node.name}执行成功",
            }

        finally:
            async with lock:
                active_count -= 1

    engine = WorkflowEngine(
        session_factory=AsyncSessionLocal,
        step_executor=fake_executor,
        max_concurrency=2,
    )

    result = await engine.run(plan_id)

    assert result["success"] is True
    assert result["completed"] == 4
    assert result["failed"] == 0
    assert result["skipped"] == 0

    print("1. 所有 Step 执行成功：通过")

    assert max_active_count >= 2
    print(
        f"2. 并发执行验证：通过，最大并发数 {max_active_count}"
    )

    assert "research" in execution_inputs["summarize"]["dependencies"]
    print("3. 上游 research 输出传递给 summarize：通过")

    report_dependencies = execution_inputs["report"]["dependencies"]

    assert "summarize" in report_dependencies
    assert "collect" in report_dependencies

    print("4. report 同时获取两个上游输出：通过")

    assert (
        report_dependencies["summarize"]["step_key"]
        == "summarize"
    )
    print("5. 上游输出内容正确：通过")

    async with AsyncSessionLocal() as db:
        rows = await db.execute(
            select(PlanStep).where(
                PlanStep.plan_id == plan_id
            )
        )
        steps = rows.scalars().all()

        assert all(step.status == "completed" for step in steps)

    print("6. 数据库 Step 状态全部为 completed：通过")


async def test_failure_and_skip():
    print("\n========== 测试二：失败、跳过和独立分支 ==========")

    _, plan_id = await create_workflow(build_plan_two())

    async def fake_executor(
        node: StepNode,
        input_data: dict,
    ) -> dict:

        print(f"开始执行：{node.step_key}")

        await asyncio.sleep(0.2)

        if node.step_key == "fail_source":
            raise RuntimeError("模拟 Step 执行失败")

        return {
            "step_key": node.step_key,
            "result": f"{node.name}执行成功",
        }

    engine = WorkflowEngine(
        session_factory=AsyncSessionLocal,
        step_executor=fake_executor,
        max_concurrency=3,
    )

    result = await engine.run(plan_id)

    assert result["completed"] == 2
    assert result["failed"] == 1
    assert result["skipped"] == 2
    assert result["success"] is False

    print("1. 失败节点数量正确：通过")
    print("2. 被阻塞节点数量正确：通过")
    print("3. 独立分支继续执行：通过")

    assert "independent" in result["outputs"]
    assert "final" in result["outputs"]

    assert "blocked" not in result["outputs"]
    assert "downstream" not in result["outputs"]

    print("4. 独立分支输出正确：通过")

    async with AsyncSessionLocal() as db:
        rows = await db.execute(
            select(PlanStep).where(
                PlanStep.plan_id == plan_id
            )
        )
        steps = rows.scalars().all()

        status_map = {
            step.step_key: step.status
            for step in steps
        }

    assert status_map["fail_source"] == "failed"
    assert status_map["independent"] == "completed"
    assert status_map["blocked"] == "skipped"
    assert status_map["downstream"] == "skipped"
    assert status_map["final"] == "completed"

    print("5. 数据库 Step 状态正确：通过")


async def main():
    await test_dag_and_concurrency()
    await test_failure_and_skip()

    print("\n========== Workflow Engine 全部测试通过 ==========")


if __name__ == "__main__":
    asyncio.run(main())
