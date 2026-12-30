#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/29 17:16
# @Author : hgr
# @File : main.py
# @Software: PyCharm
"""
desc:
    主入口文件
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.logging import setup_logging, get_logger

# 初始化日志
setup_logging()
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app_: FastAPI):
    """管理 FastAPI 应用声明周期"""
    # 启动阶段
    logger.info("HAgent service starting ...")

    """
    初始化数据库连接池
    初始化Redis
    初始化RabbitMQ连接
    加载必要的应用资源
    """
    yield

    """
    关闭RabbitMQ连接
    关闭Redis连接
    释放数据库连接池
    """
    # 关闭阶段
    logger.info("HAgent service shutting down ...")

app = FastAPI(
    title=settings.APP_NAME,
    description="Agent 执行平台",
    version=settings.APP_VERSION,
    lifespan=lifespan,
)
app.include_router(
    api_router,
    prefix='/api/v1',
)

@app.get("/health")
async def health_check():
    return {
        "status": "ok",
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
    }
