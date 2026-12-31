#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/30 17:46
# @Author : hgr
# @File : plans.py
# @Software: PyCharm
"""
desc:
    plan | plan_step | plan_step_dependency 的数据库模型
"""

import uuid
from datetime import datetime
from enum import Enum

from sqlalchemy import (
    DateTime, ForeignKey, Integer, String, Text,
    UniqueConstraint, func, Index, text,
)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class PlanStatus(str, Enum):
    DRAFT = "draft"
    ACTIVE = "active"
    SUPERSEDED = "superseded"


class StepStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"

class StepExecutionType(str, Enum):
    AGENT = "agent"
    TOOL = "tool"

class Plan(Base):
    __tablename__ = "plan"
    __table_args__ = (
        UniqueConstraint("task_id", "version"),
        UniqueConstraint(
            "task_id",
            "id",
            name="uq_plan_task_id_id",
        ),
        Index(
            "uq_plan_one_activate_per_task",
            "task_id",
            unique=True,
            postgresql_where=text("status = 'active'")
        ),  # 保证最多只有一个ACTIVE Plan，但并不保证current_plan_id一定指向active状态的计划
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    task_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("task.id"), nullable=False, index=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=PlanStatus.DRAFT.value
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class PlanStep(Base):
    __tablename__ = "plan_step"
    __table_args__ = (
        UniqueConstraint("plan_id", "step_key"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    plan_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("plan.id"), nullable=False, index=True
    )
    step_key: Mapped[str] = mapped_column(String(50), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    execution_type: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default=StepExecutionType.AGENT.value,
        server_default=StepExecutionType.AGENT.value,
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=StepStatus.PENDING.value
    )
    display_order: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class PlanStepDependency(Base):
    __tablename__ = "plan_step_dependency"
    __table_args__ = (
        UniqueConstraint("step_id", "depends_on_step_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    step_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("plan_step.id"), nullable=False
    )
    depends_on_step_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("plan_step.id"), nullable=False
    )


class StepAttempt(Base):
    """记录 PlanStep 的每一次执行尝试。"""

    __tablename__ = "step_attempt"

    __table_args__ = (
        # 同一个 Step 的 attempt_number 不允许重复
        UniqueConstraint(
            "step_id",
            "attempt_number",
            name="uq_step_attempt_number",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    # 所属 PlanStep
    step_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("plan_step.id"),
        nullable=False,
        index=True,
    )

    # 当前是第几次执行
    attempt_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    # pending / running / completed / failed
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default=StepStatus.PENDING.value,
    )

    # 本次执行输入
    input_data: Mapped[dict | None] = mapped_column(
        JSONB,
        nullable=True,
    )

    # 本次执行输出
    output_data: Mapped[dict | None] = mapped_column(
        JSONB,
        nullable=True,
    )

    # 本次执行失败原因
    error_message: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    # 执行开始时间
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # 执行结束时间
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # 记录创建时间
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
