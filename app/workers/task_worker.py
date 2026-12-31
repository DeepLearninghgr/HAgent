#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/31 14:38
# @Author : hgr
# @File : task_worker.py
# @Software: PyCharm
"""
desc:
    Task: ready
    |
    v
Task Worker 启动
    |
    v
Task: running
    |
    v
Workflow Engine
    |
    ├── Step A: completed
    ├── Step B: completed
    └── Step C: completed
    |
    v
Task: completed

Task Worker

职责：
1. 接收 Task ID
2. 获取 Task 当前生效的 Plan
3. 管理 Task 执行状态
4. 调用 Workflow Engine 执行 Plan
5. 根据执行结果更新 Task 状态
"""

import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import Task, TaskStatus
from app.workflow.engine import WorkflowEngine, StepExecutor


class WorkerError(Exception):
    """Task Worker 基础异常。"""


class WorkerTaskNotFoundError(WorkerError):
    """Task 不存在。"""


class WorkerTaskStateError(WorkerError):
    """Task 当前状态不允许执行。"""


class WorkerPlanNotFoundError(WorkerError):
    """Task 没有可执行的 Plan。"""


class TaskWorker:

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        step_executor: StepExecutor,
        max_concurrency: int = 3,
    ):
        self.session_factory = session_factory
        self.step_executor = step_executor
        self.max_concurrency = max_concurrency

    # --------------------------------------------------
    # 1. 获取 Task 执行权
    # --------------------------------------------------

    async def _claim_task(
        self,
        task_id: uuid.UUID,
    ) -> uuid.UUID:
        """
        获取 Task 执行权。

        只有 ready 状态的 Task 才能被 Worker 执行。

        返回当前生效的 plan_id。
        """

        async with self.session_factory() as db:

            result = await db.execute(
                select(Task)
                .where(Task.id == task_id)
                .with_for_update()
            )  # 通过数据库的行级锁来获取task的执行权

            task = result.scalar_one_or_none()

            if task is None:
                raise WorkerTaskNotFoundError(
                    f"Task 不存在：{task_id}"
                )

            if task.status != TaskStatus.READY.value:
                raise WorkerTaskStateError(
                    f"当前 Task 状态为 {task.status}，"
                    "只有 ready 状态的 Task 才能执行"
                )

            if task.current_plan_id is None:
                raise WorkerPlanNotFoundError(
                    f"Task {task_id} 没有 current_plan"
                )

            plan_id = task.current_plan_id

            # 获取执行权
            task.status = TaskStatus.RUNNING.value
            task.error_message = None

            await db.commit()

            return plan_id

    # --------------------------------------------------
    # 2. 更新 Task 执行结果
    # --------------------------------------------------

    async def _finish_task(
        self,
        task_id: uuid.UUID,
        success: bool,
        error_message: Optional[str] = None,
    ) -> None:
        """
        更新 Task 最终状态。

        成功：running -> completed
        失败：running -> failed
        """

        async with self.session_factory() as db:

            result = await db.execute(
                select(Task)
                .where(Task.id == task_id)
                .with_for_update()
            )

            task = result.scalar_one_or_none()

            if task is None:
                raise WorkerTaskNotFoundError(
                    f"Task 不存在：{task_id}"
                )

            # 避免覆盖其他流程已经修改的 Task 状态
            if task.status != TaskStatus.RUNNING.value:
                raise WorkerTaskStateError(
                    f"Task 状态已经变为 {task.status}，"
                    "不能更新最终执行状态"
                )

            if success:
                task.status = TaskStatus.COMPLETED.value
                task.error_message = None
            else:
                task.status = TaskStatus.FAILED.value
                task.error_message = error_message

            task.completed_at = datetime.now(timezone.utc)

            await db.commit()

    # --------------------------------------------------
    # 3. 执行 Task
    # --------------------------------------------------

    async def run(
        self,
        task_id: uuid.UUID,
    ) -> dict:
        """
        执行一个完整的 Task。

        执行流程：

        Task READY
            |
            v
        Task RUNNING
            |
            v
        Workflow Engine
            |
            v
        执行所有 Step
            |
            v
        Task COMPLETED / FAILED
        """

        # 1. 获取 Task 执行权
        plan_id = await self._claim_task(task_id)

        try:

            # 2. 创建 Workflow Engine
            engine = WorkflowEngine(
                session_factory=self.session_factory,
                step_executor=self.step_executor,
                max_concurrency=self.max_concurrency,
            )

            # 3. 执行整个 Plan
            workflow_result = await engine.run(plan_id)

            # 4. 根据 Workflow 执行结果更新 Task
            success = workflow_result["success"]

            if success:
                await self._finish_task(
                    task_id=task_id,
                    success=True,
                )
            else:
                error_message = (
                    f"Workflow 执行失败："
                    f"{workflow_result['failed']} 个 Step 失败，"
                    f"{workflow_result['skipped']} 个 Step 被跳过。"
                    f"错误详情：{workflow_result['errors']}"
                )

                await self._finish_task(
                    task_id=task_id,
                    success=False,
                    error_message=error_message,
                )

            return {
                "task_id": str(task_id),
                "plan_id": str(plan_id),
                "task_status": (
                    TaskStatus.COMPLETED.value
                    if success
                    else TaskStatus.FAILED.value
                ),
                "workflow": workflow_result,
            }

        except Exception as exc:

            error_message = (
                f"{type(exc).__name__}: {str(exc)}"
            )

            # 5. 执行过程中发生异常，更新 Task 失败状态
            try:
                await self._finish_task(
                    task_id=task_id,
                    success=False,
                    error_message=error_message,
                )
            except Exception as update_error:
                # 保留最初的执行异常，避免状态更新异常覆盖它
                error_message += (
                    f"；更新 Task 失败状态时发生异常："
                    f"{update_error}"
                )

            raise WorkerError(
                f"Task {task_id} 执行失败：{error_message}"
            ) from exc
