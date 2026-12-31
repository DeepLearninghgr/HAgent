#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/31 15:28
# @Author : hgr
# @File : agent_runtime.py
# @Software: PyCharm
"""
desc:
    
"""

from typing import Any

from app.agents.graph import step_agent
from app.agents.schemas import StepAgentOutput
from app.workflow.engine import StepNode


class AgentRuntime:
    def __init__(self):
        self._agent = step_agent

    async def execute(
        self,
        node: StepNode,
        input_data: dict[str, Any],
    ) -> dict[str, Any]:
        result = await self._agent.ainvoke(
            {
                "node": node,
                "input_data": input_data,
            }
        )

        output = StepAgentOutput.model_validate(
            result["output_data"]
        )

        return output.model_dump()


agent_runtime = AgentRuntime()
