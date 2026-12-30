#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/30 10:46
# @Author : hgr
# @File : test_db.py
# @Software: PyCharm
"""
desc:
    测试数据库连接
"""
import asyncio
from sqlalchemy import text
from app.core.database import  engine

async def main():
    try:
        async with engine.connect() as conn:
            result = await conn.execute(text("SELECT 1"))
            print("数据库连接成功：", result.scalar())
    except Exception as e:
        print("数据库连接失败：", repr(e))

    finally:
        await engine.dispose()

if __name__ == '__main__':
    asyncio.run(main())
