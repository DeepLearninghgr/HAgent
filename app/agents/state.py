#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/31 15:20
# @Author : hgr
# @File : state.py
# @Software: PyCharm
"""
desc:
    Agent 状态定义
"""

from typing import Any, TypedDict

from app.workflow.engine import StepNode


class StepAgentState(TypedDict, total=False):
    node: StepNode
    input_data: dict[str, Any]
    messages: list
    response: Any
    output_data: dict[str, Any]

class PlannerState(TypedDict, total=False):
    """Planner Agent 的运行状态。"""

    task_input: str
    messages: list
    response: Any
    planner_output: dict[str, Any]
    raw_response: str
    model: str
    usage: dict[str, Any]