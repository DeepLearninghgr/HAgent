#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/30 17:02
# @Author : hgr
# @File : task.py
# @Software: PyCharm
"""
desc:
    Task api 接口
"""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dev import DEV_USER_ID
from app.models.tasks import Task, TaskStatus
from app.schemas.task import TaskCreate, TaskResponse


router = APIRouter()


@router.post("/", response_model=TaskResponse, status_code=201)
async def create_task(
    payload: TaskCreate,
    db: AsyncSession = Depends(get_db),  # 通过 get_db() 为每个请求提供独立的数据库 Session，请求结束后自动释放。
):
    """
    创建任务

    1. 接收用户任务内容
    2. 使用固定开发用户 ID
    3. 创建 Task 数据库记录
    4. 保存到 PostgreSQL
    5. 返回任务信息
    """

    task = Task(
        user_id=DEV_USER_ID,
        input=payload.input,
        status=TaskStatus.PENDING.value,
    )

    db.add(task)
    await db.commit()
    await db.refresh(task)

    return task