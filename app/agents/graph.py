#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/31 15:26
# @Author : hgr
# @File : graph.py
# @Software: PyCharm
"""
desc:
    
"""

from langgraph.graph import END, START, StateGraph

from app.agents.nodes.step_nodes import (
    execute_agent,
    format_output,
    prepare_context,
)
from app.agents.state import StepAgentState


def build_step_agent():
    graph = StateGraph(StepAgentState)

    graph.add_node("prepare_context", prepare_context)
    graph.add_node("execute_agent", execute_agent)
    graph.add_node("format_output", format_output)

    graph.add_edge(START, "prepare_context")
    graph.add_edge("prepare_context", "execute_agent")
    graph.add_edge("execute_agent", "format_output")
    graph.add_edge("format_output", END)

    return graph.compile()


step_agent = build_step_agent()
