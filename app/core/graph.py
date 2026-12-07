#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/1 10:22
# @Author : hgr
# @File : graph.py
# @Software: PyCharm
"""
desc:
    图构建
"""
from langgraph.constants import START, END
from langgraph.graph import StateGraph

from agents.plan_execute import PlannerAgent, ExecutorAgent, CheckAgent, route_after_check, should_continue_execute
from agents.react import ReactAgent
from agents.task_understanding import TaskUnderstandingAgent
from core.router import mode_router, route_after_router
from core.state import AgentState
from nodes.tool_node import BuildToolNode, should_use_tool, route_after_tool
from app.nodes.memory_node import memory_node

def build_graph():
    # 实例化节点
    understanding = TaskUnderstandingAgent()
    planner = PlannerAgent()
    executor = ExecutorAgent()
    checker = CheckAgent()
    react = ReactAgent()
    tool_node = BuildToolNode()

    # 构建工作流
    agent_build = StateGraph(AgentState)

    # 添加节点
    agent_build.add_node('task_understanding_node', understanding.run)
    agent_build.add_node('mode_router_node', mode_router)
    agent_build.add_node('react_node', react.run)
    agent_build.add_node('plan_node', planner.run)
    agent_build.add_node('execute_node', executor.run)
    agent_build.add_node('check_node', checker.run)
    agent_build.add_node('tool_node', tool_node.run)
    agent_build.add_node('memory_node', memory_node)

    # 起点 -> 理解 -> 路由
    agent_build.add_edge(START, 'task_understanding_node')
    agent_build.add_edge("task_understanding_node", "mode_router_node")
    agent_build.add_conditional_edges(
        'mode_router_node',
        route_after_router,
        {
            'react_node': 'react_node',  # 笔记整理节点
            'plan_node': 'plan_node',  # 学习节点
            'memory': 'memory_node',  # 记忆节点
            END: END
        }
    )

    # React 分支：react <-->tool
    agent_build.add_conditional_edges(
        'react_node',
        should_use_tool,
        {
            'tool_node': 'tool_node',
             END: END
        })

    # Plan-Execute 分支：plan -> execute <--> tool，无工具调用去check
    agent_build.add_edge('plan_node', 'execute_node')
    agent_build.add_conditional_edges(
        'execute_node',
        should_continue_execute,
        {
            "tool_node": "tool_node",
            "check_node": "check_node"
        }
    )
    agent_build.add_conditional_edges(
        "check_node",
        route_after_check,
        {
            "execute_node": "execute_node",
            END: END
        }
    )

    # 共用的tool_node
    agent_build.add_conditional_edges(
        'tool_node',
        route_after_tool,
        {
            'react_node': 'react_node',
            'execute_node': 'execute_node'
        }
    )
    agent_build.add_edge('memory_node', END)

    return agent_build