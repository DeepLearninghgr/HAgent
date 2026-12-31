#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/31 10:56
# @Author : hgr
# @File : plan_service.py
# @Software: PyCharm
"""
desc:
    Plan 创建业务服务
    1. 校验Step和依赖关系
    2.检查DAG是否存在环
    3.创建plan、planstep 和planstepdependency
    4.更新task.current_plan_id
    5.管理Plan版本和旧plan状态
"""
import uuid
from collections import deque

from sqlalchemy import select, func, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Plan, PlanStatus, PlanStep, StepStatus, PlanStepDependency, Task, TaskStatus
from app.schemas.plan import PlanCreate


class TaskNotFoundError(Exception):
    """任务不存在"""

class InvalidPlanError(Exception):
    """Plan 数据不合法"""

class TaskStateError(Exception):
    """Task 当前状态不允许执行该操作"""

def validate_plan(payload: PlanCreate) -> None:
    """
    在写入数据库前，检查 Step 和 DAG 依赖关系。
    """

    # 1. 检查 Step key 是否重复
    step_keys = [step.step_key for step in payload.steps]

    if len(step_keys) != len(set(step_keys)):
        raise InvalidPlanError("Step 的 step_key 不能重复")

    step_key_set = set(step_keys)

    # 2. 检查依赖是否合法，并构建 DAG
    graph = {key: [] for key in step_keys}
    indegree = {key: 0 for key in step_keys}
    dependency_pairs = set()

    for dependency in payload.dependencies:
        current_key = dependency.step_key
        depends_on_key = dependency.depends_on_step_key

        if current_key not in step_key_set:
            raise InvalidPlanError(
                f"依赖关系中的 Step 不存在：{current_key}"
            )

        if depends_on_key not in step_key_set:
            raise InvalidPlanError(
                f"被依赖的 Step 不存在：{depends_on_key}"
            )

        if current_key == depends_on_key:
            raise InvalidPlanError(
                f"Step 不能依赖自己：{current_key}"
            )

        pair = (current_key, depends_on_key)

        if pair in dependency_pairs:
            raise InvalidPlanError(
                f"重复的依赖关系：{current_key} -> {depends_on_key}"
            )

        dependency_pairs.add(pair)

        # 边的方向：前置 Step -> 当前 Step
        graph[depends_on_key].append(current_key)
        indegree[current_key] += 1

    # 3. 使用 Kahn 算法检查 DAG 是否存在环
    queue = deque(
        key for key, degree in indegree.items()
        if degree == 0
    )

    visited_count = 0

    while queue:
        current = queue.popleft()
        visited_count += 1

        for next_key in graph[current]:
            indegree[next_key] -= 1

            if indegree[next_key] == 0:
                queue.append(next_key)

    if visited_count != len(step_keys):
        raise InvalidPlanError("Plan 的 Step 依赖关系存在环")

async def create_plan(
    db: AsyncSession,
    task_id: uuid.UUID,
    payload: PlanCreate,
) -> Plan:
    """
    为一个已经存在的 Task 创建一份新的执行计划，并将这份计划设置为当前生效计划。
    """

    # 先进行纯内存校验，避免非法数据进入数据库
    validate_plan(payload)

    try:
        # 1. 锁定 Task 行，避免同一个 Task 并发创建 Plan
        result = await db.execute(
            select(Task)
            .where(Task.id == task_id)
            .with_for_update()
        )
        task = result.scalar_one_or_none()

        if task is None:
            raise TaskNotFoundError(f"Task 不存在：{task_id}")

        # 只有正在规划中的任务状态，才允许构造plan
        if task.status != TaskStatus.PLANNING.value:
            raise TaskStateError(
                f"当前 Task 状态为{task.status}，不允许保存plan"
            )

        # 2. 查询当前 Task 已有的最大 Plan 版本号
        result = await db.execute(
            select(func.max(Plan.version))
            .where(Plan.task_id == task_id)
        )
        max_version = result.scalar_one()

        new_version = (max_version or 0) + 1

        # 3. 将旧的 ACTIVE Plan 标记为 SUPERSEDED
        await db.execute(
            update(Plan)
            .where(
                Plan.task_id == task_id,
                Plan.status == PlanStatus.ACTIVE.value,
            )
            .values(status=PlanStatus.SUPERSEDED.value)
        )

        # 4. 创建新的 Plan
        plan = Plan(
            task_id=task_id,
            version=new_version,
            status=PlanStatus.ACTIVE.value,
        )
        db.add(plan)
        await db.flush()

        # 5. 创建 Plan 下的所有 Step
        step_map = {}

        for step_data in payload.steps:
            step = PlanStep(
                plan_id=plan.id,
                step_key=step_data.step_key,
                name=step_data.name,
                description=step_data.description,
                execution_type=step_data.execution_type,
                display_order=step_data.display_order,
                status=StepStatus.PENDING.value,
            )
            db.add(step)
            step_map[step_data.step_key] = step

        # 先 flush，确保 Step 对应的数据库记录已经生成
        await db.flush()

        # 6. 创建 Step 之间的依赖关系
        for dependency in payload.dependencies:
            current_step = step_map[dependency.step_key]
            depends_on_step = step_map[
                dependency.depends_on_step_key
            ]

            db.add(
                PlanStepDependency(
                    step_id=current_step.id,
                    depends_on_step_id=depends_on_step.id,
                )
            )

        # 7. 更新 Task 当前生效的 Plan
        task.current_plan_id = plan.id

        # 8. Plan 创建成功，Task进入执行等待状态
        task.status = TaskStatus.READY.value
        task.error_message = None

        # 9.提交整个事务
        await db.commit()

        await db.refresh(plan)

        return plan

    except Exception:
        # 任意步骤失败，整个事务回滚
        await db.rollback()
        raise


async def start_plan_generation(
    db: AsyncSession,
    task_id: uuid.UUID,
) -> Task:
    """
    启动 Task 的 Plan 生成流程。

    通过 SELECT FOR UPDATE 锁定 Task，
    防止同一个 Task 并发启动多个规划任务。
    """

    allowed_statuses = {
        TaskStatus.PENDING.value,
        TaskStatus.COMPLETED.value,
        TaskStatus.FAILED.value,
        TaskStatus.CANCELED.value,
    }

    try:
        # 1. 锁定 Task，避免并发请求同时修改状态
        result = await db.execute(
            select(Task)
            .where(Task.id == task_id)
            .with_for_update()
        )
        task = result.scalar_one_or_none()

        if task is None:
            raise TaskNotFoundError(f"Task 不存在：{task_id}")

        # 2. 检查当前状态是否允许重新规划
        if task.status not in allowed_statuses:
            raise TaskStateError(
                f"当前 Task 状态为 {task.status}，不允许启动规划"
            )

        # 3. 将状态更新为 planning
        task.status = TaskStatus.PLANNING.value

        await db.commit()
        await db.refresh(task)

        return task

    except Exception:
        await db.rollback()
        raise

async def fail_plan_generation(
    db: AsyncSession,
    task_id: uuid.UUID,
    error_message: str,
) -> Task:
    """
    处理 Plan 生成失败。

    只有处于 planning 状态的 Task 才允许更新为 failed。
    避免已经取消或完成的 Task 被迟到的失败结果覆盖。
    """

    try:
        # 1. 锁定 Task，避免并发状态修改
        result = await db.execute(
            select(Task)
            .where(Task.id == task_id)
            .with_for_update()
        )
        task = result.scalar_one_or_none()

        if task is None:
            raise TaskNotFoundError(
                f"Task 不存在：{task_id}"
            )

        # 2. 只有 planning 状态允许处理规划失败
        if task.status != TaskStatus.PLANNING.value:
            raise TaskStateError(
                f"当前 Task 状态为 {task.status}，"
                "不允许更新规划失败状态"
            )

        # 3. 更新任务状态和错误信息
        task.status = TaskStatus.FAILED.value
        task.error_message = error_message

        # 4. 提交事务
        await db.commit()
        await db.refresh(task)

        return task

    except Exception:
        await db.rollback()
        raise
