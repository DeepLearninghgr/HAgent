#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/30 13:17
# @Author : hgr
# @File : task.py
# @Software: PyCharm
"""
desc:
    Task模型
"""
import uuid
from datetime import datetime
from enum import Enum

from sqlalchemy import Uuid, Text, String, DateTime, func, ForeignKeyConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class TaskStatus(str, Enum):
    PENDING = "pending"
    PLANNING = "planning"
    READY = "ready"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELED = "canceled"

class Task(Base):
    __tablename__ = "task"

    __table_args__ = (
        ForeignKeyConstraint(
            ["id", "current_plan_id"],
            ["plan.task_id", "plan.id"],
            name="fk_task_current_plan",
            use_alter=True,
        ),
    )

    # 当前生效计划
    current_plan_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        nullable=True,
    )

    # 任务唯一标识
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid.uuid4
    )

    # 任务所属用户
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        nullable=False,
        index=True
    )

    # 用户输入的任务内容
    input: Mapped[str] = mapped_column(
        Text,
        nullable=False
    )

    # 任务的执行状态
    status: Mapped[str] = mapped_column(
        String(20),
        default=TaskStatus.PENDING.value,
        nullable=False
    )

    # 任务失败原因
    error_message: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    # 创建时间
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    # 最后更新时间
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False
    )

    # 任务结束时间
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )