#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/31 15:11
# @Author : hgr
# @File : test_step_executor.py
# @Software: PyCharm
"""
desc:
    
"""

import asyncio
import json

from app.agents.step_executor import step_executor
from app.workflow.engine import StepNode


async def main():
    node = StepNode(
        id="00000000-0000-0000-0000-000000000001",
        step_key="analyze",
        name="招聘需求分析",
        description=(
            "分析招聘需求，提取岗位名称、核心技能和工作年限要求。"
            "以结构化 JSON 格式返回结果。"
        ),
        display_order=1,
    )

    input_data = {
        "task_input": (
            "招聘一名 Python 后端工程师，"
            "要求熟悉 FastAPI、PostgreSQL、Redis，"
            "具有 3 年以上开发经验。"
        ),
        "dependencies": {},
    }

    result = await step_executor(node, input_data)

    print("\n========== Step Agent 执行结果 ==========")
    print(json.dumps(result, ensure_ascii=False, indent=2))

    assert isinstance(result, dict)
    assert result.get("step_key") == "analyze"
    assert result.get("result")

    print("\nStep Agent 测试通过")


if __name__ == "__main__":
    asyncio.run(main())
