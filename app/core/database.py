#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/30 09:55
# @Author : hgr
# @File : database.py
# @Software: PyCharm
"""
desc:
    
"""

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.engine import URL
from sqlalchemy.orm import DeclarativeBase

from app.core.config import settings

# SQLAlchemy 模型基类
class Base(DeclarativeBase):
    pass


# 组装 PostgreSQL 异步连接地址
database_url = URL.create(
    drivername="postgresql+asyncpg",
    username=settings.DB_USER,
    password=settings.DB_PASSWORD,
    host=settings.DB_HOST,
    port=settings.DB_PORT,
    database=settings.DB_NAME,
)

# 管理数据库连接池
engine = create_async_engine(
    database_url,
    echo=False,
    pool_size=10,  # 默认维持最多10个连接在连接池
    max_overflow=20,  # 连接池繁忙时，最多额外创建20个连接，也就是说最多有30个数据库连接
    pool_pre_ping=True
)

# 创建数据库session对话，不要让多个并发任务共享session
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False
)

# 让FastAPI自动管理Session的使用和释放
async def get_db():
    """
    FastAPI 数据库依赖
    每个请求获取独立的 AsyncSession。
    请求结束后自动关闭Session。
    :return:
    """
    async with AsyncSessionLocal() as session:
        yield session
