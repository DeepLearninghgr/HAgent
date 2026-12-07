#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/4 10:21
# @Author : hgr
# @File : router.py
# @Software: PyCharm
"""
desc:
    路由方式
"""
from langgraph.constants import END

from core.state import AgentState


def mode_router(state: AgentState) -> dict:
    """把模型选好的模式写进 state.mode; 只有非task才会兜底react"""
    u = state.get("task_understanding") or {}

    return {"mode": u.get("mode", "react")}

def route_after_router(state: AgentState) -> str:
    """条件边：决定下一步去哪个节点"""
    u = state.get("task_understanding") or {}

    if u.get("done") or u.get("intent") == 'control':
        return END
    if u.get("intent") == 'memory':
        return "memory_node"
    if state.get("mode") == "plan_execute":
        return "plan_node"
    return "react_node"



"""

"""