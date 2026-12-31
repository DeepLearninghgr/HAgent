#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/31 15:31
# @Author : hgr
# @File : factory.py
# @Software: PyCharm
"""
desc:
    
"""

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.step_executor import step_executor
from app.workers.task_worker import TaskWorker


def create_task_worker(
    session_factory: async_sessionmaker[AsyncSession],
    max_concurrency: int = 3,
) -> TaskWorker:
    return TaskWorker(
        session_factory=session_factory,
        step_executor=step_executor,
        max_concurrency=max_concurrency,
    )

