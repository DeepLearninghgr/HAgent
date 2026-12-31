#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/31 15:07
# @Author : hgr
# @File : step_executor.py
# @Software: PyCharm
"""
desc:
    
"""

from app.agents.runtime.agent_runtime import agent_runtime
from app.workflow.engine import StepNode


async def step_executor(
    node: StepNode,
    input_data: dict,
) -> dict:
    return await agent_runtime.execute(
        node=node,
        input_data=input_data,
    )
