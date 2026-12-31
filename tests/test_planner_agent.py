#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/31 15:54
# @Author : hgr
# @File : test_planner_agent.py
# @Software: PyCharm
"""
desc:
    
"""
import asyncio
import json

from app.agents.planner_graph import planner_agent


async def main():
    task_input = (
        "招聘一名 Python 后端工程师，"
        "要求熟悉 FastAPI、PostgreSQL、Redis，"
        "具有 3 年以上开发经验。"
    )

    result = await planner_agent.ainvoke(
        {
            "task_input": task_input,
        }
    )

    print("\n========== Planner Agent 规划结果 ==========")

    print(
        json.dumps(
            result["planner_output"],
            ensure_ascii=False,
            indent=2,
        )
    )

    print("\n========== 模型信息 ==========")
    print("模型：", result["model"])
    print("Token 使用：", result["usage"])

    print("\nPlanner Agent 测试通过")


if __name__ == "__main__":
    asyncio.run(main())