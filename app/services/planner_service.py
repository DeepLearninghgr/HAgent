#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/31 16:10
# @Author : hgr
# @File : planner_service.py
# @Software: PyCharm
"""
desc:
Planner 与 PlanService 之间的协调服务。
负责调用 Planner Agent、转换规划结果，并持久化 Plan。
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.planner_graph import planner_agent
from app.agents.schemas import PlannerOutput
from app.models import Task, TaskStatus
from app.schemas.plan import (
    PlanCreate,
    PlanStepCreate,
    PlanStepDependencyCreate,
)
from app.services.plan_service import (
    create_plan,
    fail_plan_generation,
    TaskNotFoundError,
    TaskStateError,
)


async def generate_and_persist_plan(
    db: AsyncSession,
    task_id: UUID,
) -> dict:
    """
    为指定 Task 生成计划并持久化。

    前置条件：Task 状态必须为 planning。
    成功后：Plan 变为 active，Task 状态变为 ready。
    """

    result = await db.execute(
        select(Task).where(Task.id == task_id)
    )
    task = result.scalar_one_or_none()

    if task is None:
        raise TaskNotFoundError(f"Task 不存在：{task_id}")

    if task.status != TaskStatus.PLANNING.value:
        raise TaskStateError(
            f"Task 当前状态为 {task.status}，不能生成计划"
        )

    try:
        # 1. 调用 Planner Agent
        planner_result = await planner_agent.ainvoke(
            {"task_input": task.input}
        )

        # 2. 校验 Planner 输出
        planner_output = PlannerOutput.model_validate(
            planner_result["planner_output"]
        )

        # 3. 将 PlannerStep 转换为 PlanStepCreate
        steps = [
            PlanStepCreate(
                step_key=step.step_key,
                name=step.name,
                description=step.description,
                display_order=index,
                execution_type=step.execution_type,
            )
            for index, step in enumerate(planner_output.steps)
        ]

        # 4. 将依赖关系转换为 PlanStepDependencyCreate
        dependencies = [
            PlanStepDependencyCreate(
                step_key=step.step_key,
                depends_on_step_key=dependency,
            )
            for step in planner_output.steps
            for dependency in step.dependencies
        ]

        # 5. 构造 PlanCreate
        payload = PlanCreate(
            steps=steps,
            dependencies=dependencies,
        )

        # 6. 调用 PlanService 校验并持久化
        plan = await create_plan(
            db=db,
            task_id=task_id,
            payload=payload,
        )

        return {
            "task_id": str(task_id),
            "plan_id": str(plan.id),
            "plan_version": plan.version,
            "plan_summary": planner_output.plan_summary,
            "step_count": len(steps),
            "planner_output": planner_output.model_dump(),
            "model": planner_result.get("model"),
            "usage": planner_result.get("usage", {}),
        }

    except Exception as exc:
        # Planner 或 Plan 持久化失败时，将 Task 标记为 failed。
        try:
            await fail_plan_generation(
                db=db,
                task_id=task_id,
                error_message=str(exc),
            )
        except TaskStateError:
            # 如果 Task 状态已被其他流程改变，不覆盖其状态。
            pass

        raise