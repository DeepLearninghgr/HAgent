#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/31 14:26
# @Author : hgr
# @File : engine.py
# @Software: PyCharm
"""
desc:
Workflow Engine

职责：
1. 加载 Plan、PlanStep 和依赖关系
2. 根据 DAG 判断可执行节点
3. 并发执行没有依赖冲突的 Step
4. 更新 StepAttempt 和 PlanStep 状态
5. 处理失败节点及其下游节点
"""

import asyncio
import uuid

from dataclasses import dataclass
from typing import Awaitable, Callable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import (
    Plan,
    PlanStatus,
    PlanStep,
    PlanStepDependency,
    StepStatus,
    Task,
    TaskStatus,
)

from app.services.step_attempt_service import (
    create_attempt,
    start_attempt,
    complete_attempt,
    fail_attempt,
)


# ============================================================
# 异常定义
# ============================================================

class WorkflowError(Exception):
    """Workflow Engine 基础异常。"""


class WorkflowNotFoundError(WorkflowError):
    """Plan 或 Task 不存在。"""


class WorkflowStateError(WorkflowError):
    """Plan 或 Step 状态不符合执行要求。"""


class WorkflowDeadlockError(WorkflowError):
    """存在无法调度的节点，可能是 DAG 结构异常。"""


# ============================================================
# Step 节点定义
# ============================================================

@dataclass
class StepNode:
    """
    Engine 内部使用的 Step 数据。

    不直接把 SQLAlchemy ORM 对象传给并发执行任务，
    避免 Session 生命周期和 ORM 对象状态带来的问题。
    """

    id: uuid.UUID
    step_key: str
    name: str
    description: str
    display_order: int


@dataclass
class StepExecutionResult:
    """单个 Step 的执行结果。"""

    step_id: uuid.UUID
    success: bool
    output_data: dict | None = None
    error_message: str | None = None


# Step Executor 的接口约定：
# 输入：Step 节点 + 执行上下文
# 输出：dict
StepExecutor = Callable[
    [StepNode, dict],
    Awaitable[dict],
]


# ============================================================
# Workflow Engine
# ============================================================

class WorkflowEngine:

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        step_executor: StepExecutor,
        max_concurrency: int = 3,
    ):
        """
        初始化 Workflow Engine。

        Args:
            session_factory:
                SQLAlchemy AsyncSession 工厂。
                每个并发 Step 都会创建自己的 Session。

            step_executor:
                真正执行 Step 的异步函数。

            max_concurrency:
                同时允许执行的 Step 数量。
        """

        if max_concurrency < 1:
            raise ValueError("max_concurrency 必须大于 0")

        self.session_factory = session_factory
        self.step_executor = step_executor
        self.max_concurrency = max_concurrency

        self.semaphore = asyncio.Semaphore(max_concurrency)

    # --------------------------------------------------------
    # 1. 加载 Plan 和 DAG
    # --------------------------------------------------------

    async def _load_workflow(self, plan_id: uuid.UUID):
        """
        从数据库加载 Plan、Task、Step 和依赖关系。

        返回：
            task_input
            nodes
            dependencies
        """

        async with self.session_factory() as db:

            # 查询 Plan
            result = await db.execute(
                select(Plan).where(Plan.id == plan_id)
            )
            plan = result.scalar_one_or_none()

            if plan is None:
                raise WorkflowNotFoundError(
                    f"Plan {plan_id} 不存在"
                )

            if plan.status != PlanStatus.ACTIVE.value:
                raise WorkflowStateError(
                    f"当前 Plan 状态为 {plan.status}，不能执行"
                )

            # 查询 Task
            result = await db.execute(
                select(Task).where(Task.id == plan.task_id)
            )
            task = result.scalar_one_or_none()

            if task is None:
                raise WorkflowNotFoundError(
                    f"Task {plan.task_id} 不存在"
                )

            if task.current_plan_id != plan.id:
                raise WorkflowStateError(
                    "当前 Plan 不是 Task 的 current_plan"
                )

            if task.status not in {
                TaskStatus.READY.value,
                TaskStatus.RUNNING.value,
            }:
                raise WorkflowStateError(
                    f"当前 Task 状态为 {task.status}，不能执行"
                )

            # 查询 Plan 下所有 Step
            result = await db.execute(
                select(PlanStep)
                .where(PlanStep.plan_id == plan_id)
                .order_by(PlanStep.display_order)
            )
            steps = result.scalars().all()

            if not steps:
                raise WorkflowStateError(
                    "当前 Plan 没有任何 Step"
                )

            nodes = {}

            for step in steps:

                # 第一版只支持全新执行
                if step.status != StepStatus.PENDING.value:
                    raise WorkflowStateError(
                        f"Step {step.step_key} 当前状态为 "
                        f"{step.status}，第一版只支持 pending Step"
                    )

                nodes[step.id] = StepNode(
                    id=step.id,
                    step_key=step.step_key,
                    name=step.name,
                    description=step.description,
                    display_order=step.display_order,
                )

            step_ids = list(nodes.keys())

            # 查询当前 Plan 内的所有依赖关系
            result = await db.execute(
                select(PlanStepDependency)
                .where(
                    PlanStepDependency.step_id.in_(step_ids)
                )
            )
            dependency_rows = result.scalars().all()

            # dependencies:
            # {
            #     当前 Step ID: {依赖的 Step ID, ...}
            # }
            dependencies = {
                step_id: set()
                for step_id in step_ids
            }

            for row in dependency_rows:

                # 防止依赖关系指向其他 Plan 的 Step
                if row.depends_on_step_id not in nodes:
                    raise WorkflowStateError(
                        f"Step {row.step_id} 依赖了当前 Plan "
                        f"之外的 Step {row.depends_on_step_id}"
                    )

                dependencies[row.step_id].add(
                    row.depends_on_step_id
                )

            return task.input, nodes, dependencies

    # --------------------------------------------------------
    # 2. 构建 Step 执行上下文
    # --------------------------------------------------------

    def _build_step_input(
        self,
        step_id: uuid.UUID,
        nodes: dict[uuid.UUID, StepNode],
        dependencies: dict[uuid.UUID, set],
        task_input: str,
        outputs: dict[uuid.UUID, dict],
    ) -> dict:
        """
        将 Task 原始输入和直接依赖节点的输出
        组装成当前 Step 的执行上下文。
        """

        dependency_outputs = {}

        for dependency_id in dependencies[step_id]:

            dependency_node = nodes[dependency_id]

            dependency_outputs[
                dependency_node.step_key
            ] = outputs[dependency_id]

        return {
            "task_input": task_input,
            "dependencies": dependency_outputs,
        }

    # --------------------------------------------------------
    # 3. 执行单个 Step
    # --------------------------------------------------------


    async def _execute_step(
        self,
        node: StepNode,
        input_data: dict,
    ) -> StepExecutionResult:

        async with self.semaphore:

            # 1. 创建 Attempt
            async with self.session_factory() as db:
                attempt = await create_attempt(
                    db=db,
                    step_id=node.id,
                    input_data=input_data,
                )

            # 2. 启动 Attempt
            async with self.session_factory() as db:
                await start_attempt(
                    db=db,
                    attempt_id=attempt.id,
                )

            # 3. 执行 Step，并处理执行阶段的异常
            try:
                output_data = await self.step_executor(
                    node,
                    input_data,
                )

                if not isinstance(output_data, dict):
                    raise TypeError(
                        "Step Executor 必须返回 dict"
                    )

                # 4. 保存成功结果
                async with self.session_factory() as db:
                    await complete_attempt(
                        db=db,
                        attempt_id=attempt.id,
                        output_data=output_data,
                    )

                return StepExecutionResult(
                    step_id=node.id,
                    success=True,
                    output_data=output_data,
                )

            except Exception as exc:

                error_message = (
                    f"{type(exc).__name__}: {str(exc)}"
                )

                # 执行失败，记录 Attempt 失败状态
                try:
                    async with self.session_factory() as db:
                        await fail_attempt(
                            db=db,
                            attempt_id=attempt.id,
                            error_message=error_message,
                        )
                except Exception as update_error:
                    error_message += (
                        f"；更新 Attempt 失败：{update_error}"
                    )

                return StepExecutionResult(
                    step_id=node.id,
                    success=False,
                    error_message=error_message,
                )


    # --------------------------------------------------------
    # 4. 将不可执行的下游 Step 标记为 skipped
    # --------------------------------------------------------

    async def _mark_step_skipped(
        self,
        step_id: uuid.UUID,
    ):
        """
        当某个 Step 的上游依赖失败时，
        将该 Step 标记为 skipped。

        skipped 不创建 Attempt，因为它没有真正执行。
        """

        async with self.session_factory() as db:

            result = await db.execute(
                select(PlanStep)
                .where(PlanStep.id == step_id)
                .with_for_update()
            )

            step = result.scalar_one_or_none()

            if step is None:
                raise WorkflowNotFoundError(
                    f"Step {step_id} 不存在"
                )

            if step.status != StepStatus.PENDING.value:
                raise WorkflowStateError(
                    f"Step {step.step_key} 当前状态为 "
                    f"{step.status}，不能标记为 skipped"
                )

            step.status = StepStatus.SKIPPED.value

            await db.commit()

    # --------------------------------------------------------
    # 5. 执行整个 DAG
    # --------------------------------------------------------

    async def run(self, plan_id: uuid.UUID) -> dict:
        """
        执行指定 Plan。

        调度规则：

        1. 没有依赖的 Step 可以直接执行。
        2. 所有直接依赖 completed 后，当前 Step 才能执行。
        3. 依赖 failed / skipped 的 Step 标记为 skipped。
        4. 独立分支继续执行，不因其他分支失败而停止。
        """

        task_input, nodes, dependencies = (
            await self._load_workflow(plan_id)
        )

        # 当前所有待执行节点
        pending = set(nodes.keys())

        # 已成功的节点
        completed = set()

        # 已失败的节点
        failed = set()

        # 被跳过的节点
        skipped = set()

        # 保存每个 Step 的输出
        outputs = {}

        # 保存每个 Step 的失败原因
        errors = {}

        while pending:

            # ----------------------------------------------
            # 5.1 找出因上游失败而不能执行的节点
            # ----------------------------------------------

            blocked = []

            for step_id in pending:

                dependency_ids = dependencies[step_id]

                if dependency_ids & (failed | skipped):
                    blocked.append(step_id)

            for step_id in blocked:

                await self._mark_step_skipped(step_id)

                pending.remove(step_id)
                skipped.add(step_id)

            # ----------------------------------------------
            # 5.2 找出当前可以执行的节点
            # ----------------------------------------------

            ready = []

            for step_id in pending:

                dependency_ids = dependencies[step_id]

                # 所有直接依赖都成功完成
                if dependency_ids.issubset(completed):
                    ready.append(step_id)

            ready.sort(
                key=lambda sid: nodes[sid].display_order
            )

            # ----------------------------------------------
            # 5.3 如果没有可执行节点
            # ----------------------------------------------

            if not ready:

                if pending:
                    raise WorkflowDeadlockError(
                        f"存在无法调度的 Step：{pending}"
                    )

                break

            # ----------------------------------------------
            # 5.4 并发执行当前这一批节点
            # ----------------------------------------------

            execution_tasks = []

            for step_id in ready:

                node = nodes[step_id]

                input_data = self._build_step_input(
                    step_id=step_id,
                    nodes=nodes,
                    dependencies=dependencies,
                    task_input=task_input,
                    outputs=outputs,
                )

                execution_tasks.append(
                    self._execute_step(
                        node=node,
                        input_data=input_data,
                    )
                )

            results = await asyncio.gather(
                *execution_tasks
            )

            # ----------------------------------------------
            # 5.5 汇总本批执行结果
            # ----------------------------------------------

            for result in results:

                step_id = result.step_id

                pending.remove(step_id)

                if result.success:

                    completed.add(step_id)

                    outputs[step_id] = (
                        result.output_data or {}
                    )

                else:

                    failed.add(step_id)

                    errors[step_id] = (
                        result.error_message
                    )

        # ----------------------------------------------
        # 5.6 返回整个 Workflow 的执行结果
        # ----------------------------------------------

        return {
            "plan_id": str(plan_id),
            "total": len(nodes),
            "completed": len(completed),
            "failed": len(failed),
            "skipped": len(skipped),
            "success": len(failed) == 0,
            "outputs": {
                nodes[step_id].step_key: output
                for step_id, output in outputs.items()
            },
            "errors": {
                nodes[step_id].step_key: error
                for step_id, error in errors.items()
            },
        }
