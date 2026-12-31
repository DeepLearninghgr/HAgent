#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/31 14:11
# @Author : hgr
# @File : step_attempt_service.py
# @Software: PyCharm
"""
desc:
StepAttempt 执行记录服务
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import PlanStep, StepStatus, StepAttempt


class StepNotFoundError(Exception):
    """PlanStep 不存在。"""


class StepStateError(Exception):
    """PlanStep 状态不允许当前操作。"""


class AttemptNotFoundError(Exception):
    """StepAttempt 不存在。"""


class AttemptStateError(Exception):
    """StepAttempt 状态不允许当前操作。"""


async def create_attempt(
    db: AsyncSession,
    step_id: uuid.UUID,
    input_data: dict | None = None,
) -> StepAttempt:
    """
    为一个 PlanStep 创建新的执行尝试。

    允许：
    1. pending Step 创建第一次 Attempt。
    2. failed Step 创建新的 Attempt。

    同一个 Step 的 attempt_number 自动递增。
    """

    # 锁定 Step，避免并发创建 Attempt 时产生相同编号
    result = await db.execute(
        select(PlanStep)
        .where(PlanStep.id == step_id)
        .with_for_update()
    )
    step = result.scalar_one_or_none()

    if step is None:
        raise StepNotFoundError(f"Step {step_id} 不存在")

    if step.status not in {
        StepStatus.PENDING.value,
        StepStatus.FAILED.value,
    }:
        raise StepStateError(
            f"当前 Step 状态为 {step.status}，不允许创建 Attempt"
        )

    # 查询该 Step 已经创建过的最大 Attempt 编号
    result = await db.execute(
        select(func.max(StepAttempt.attempt_number))
        .where(StepAttempt.step_id == step_id)
    )
    max_number = result.scalar_one()

    attempt = StepAttempt(
        step_id=step_id,
        attempt_number=(max_number or 0) + 1,
        status=StepStatus.PENDING.value,
        input_data=input_data,
    )

    db.add(attempt)
    await db.commit()
    await db.refresh(attempt)

    return attempt


async def start_attempt(
    db: AsyncSession,
    attempt_id: uuid.UUID,
) -> StepAttempt:
    """启动 Attempt：pending → running。"""

    result = await db.execute(
        select(StepAttempt)
        .where(StepAttempt.id == attempt_id)
        .with_for_update()
    )
    attempt = result.scalar_one_or_none()

    if attempt is None:
        raise AttemptNotFoundError(
            f"Attempt {attempt_id} 不存在"
        )

    if attempt.status != StepStatus.PENDING.value:
        raise AttemptStateError(
            f"当前 Attempt 状态为 {attempt.status}，不允许启动"
        )

    result = await db.execute(
        select(PlanStep)
        .where(PlanStep.id == attempt.step_id)
        .with_for_update()
    )
    step = result.scalar_one_or_none()

    if step is None:
        raise StepNotFoundError(
            f"Step {attempt.step_id} 不存在"
        )

    if step.status not in {
        StepStatus.PENDING.value,
        StepStatus.FAILED.value,
    }:
        raise StepStateError(
            f"当前 Step 状态为 {step.status}，不允许启动"
        )

    now = datetime.now(timezone.utc)

    attempt.status = StepStatus.RUNNING.value
    attempt.started_at = now

    step.status = StepStatus.RUNNING.value

    await db.commit()
    await db.refresh(attempt)

    return attempt


async def complete_attempt(
    db: AsyncSession,
    attempt_id: uuid.UUID,
    output_data: dict | None = None,
) -> StepAttempt:
    """执行成功：running → completed。"""

    result = await db.execute(
        select(StepAttempt)
        .where(StepAttempt.id == attempt_id)
        .with_for_update()
    )
    attempt = result.scalar_one_or_none()

    if attempt is None:
        raise AttemptNotFoundError(
            f"Attempt {attempt_id} 不存在"
        )

    if attempt.status != StepStatus.RUNNING.value:
        raise AttemptStateError(
            f"当前 Attempt 状态为 {attempt.status}，不能标记为成功"
        )

    result = await db.execute(
        select(PlanStep)
        .where(PlanStep.id == attempt.step_id)
        .with_for_update()
    )
    step = result.scalar_one_or_none()

    if step is None:
        raise StepNotFoundError(
            f"Step {attempt.step_id} 不存在"
        )

    now = datetime.now(timezone.utc)

    attempt.status = StepStatus.COMPLETED.value
    attempt.output_data = output_data
    attempt.completed_at = now

    step.status = StepStatus.COMPLETED.value

    await db.commit()
    await db.refresh(attempt)

    return attempt


async def fail_attempt(
    db: AsyncSession,
    attempt_id: uuid.UUID,
    error_message: str,
) -> StepAttempt:
    """执行失败：running → failed。"""

    result = await db.execute(
        select(StepAttempt)
        .where(StepAttempt.id == attempt_id)
        .with_for_update()
    )
    attempt = result.scalar_one_or_none()

    if attempt is None:
        raise AttemptNotFoundError(
            f"Attempt {attempt_id} 不存在"
        )

    if attempt.status != StepStatus.RUNNING.value:
        raise AttemptStateError(
            f"当前 Attempt 状态为 {attempt.status}，不能标记为失败"
        )

    result = await db.execute(
        select(PlanStep)
        .where(PlanStep.id == attempt.step_id)
        .with_for_update()
    )
    step = result.scalar_one_or_none()

    if step is None:
        raise StepNotFoundError(
            f"Step {attempt.step_id} 不存在"
        )

    now = datetime.now(timezone.utc)

    attempt.status = StepStatus.FAILED.value
    attempt.error_message = error_message
    attempt.completed_at = now

    step.status = StepStatus.FAILED.value

    await db.commit()
    await db.refresh(attempt)

    return attempt

