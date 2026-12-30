#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/30 17:02
# @Author : hgr
# @File : router.py
# @Software: PyCharm
"""
desc:
    V1 api路由管理
"""
from fastapi import APIRouter

from app.api.v1.endpoints import tasks


api_router = APIRouter()

api_router.include_router(
    tasks.router,
    prefix="/tasks",
    tags=["Tasks"],
)
