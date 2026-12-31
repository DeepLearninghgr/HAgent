#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/31 15:55
# @Author : hgr
# @File : planner_graph.py
# @Software: PyCharm
"""
desc:
    
"""
from langgraph.graph import END, START, StateGraph

from app.agents.nodes.planner_nodes import (
    generate_plan,
    prepare_planner_context,
)
from app.agents.state import PlannerState


def build_planner_agent():
    graph = StateGraph(PlannerState)

    graph.add_node(
        "prepare_planner_context",
        prepare_planner_context,
    )

    graph.add_node(
        "generate_plan",
        generate_plan,
    )

    graph.add_edge(START, "prepare_planner_context")
    graph.add_edge(
        "prepare_planner_context",
        "generate_plan",
    )
    graph.add_edge("generate_plan", END)

    return graph.compile()


planner_agent = build_planner_agent()