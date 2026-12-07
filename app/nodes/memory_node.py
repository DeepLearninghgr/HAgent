#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/2 10:48
# @Author : hgr
# @File : memory_node.py
# @Software: PyCharm
"""
desc:
    记忆管理节点
"""
from langchain_core.messages import AIMessage
from langgraph.runtime import Runtime

from core.state import AgentState
from memory.extractor import memory_extractor
from memory.manager import collect_existing, save_memories




def memory_node( state: AgentState, runtime: Runtime):
    store = runtime.store          # 从 Runtime 拿 store
    project_id = state.get("project_id")  # 从状态中拿取项目id

    existing_lines, _ = collect_existing(store, project_id)
    operations = memory_extractor(state["messages"], existing_lines)
    written = save_memories(store, operations, project_id)

    return {
        "messages": [AIMessage(content=f"已处理记忆：{written} 条操作")],
    }