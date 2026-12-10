#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/11/25 14:09
# @Author : hgr
# @File : state.py
# @Software: PyCharm
"""
desc:
    agent的state信息
"""
from typing import TypedDict, Literal, Annotated

from langchain_core.messages import AnyMessage
from langgraph.graph import add_messages


class AgentState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]  # 消息列表
    long_memory: str  # 每一轮从长期记忆中取出来的东西，拼接成文本
    thread_id: str  # 当前对话的 thread_id
    turn_count: int  # 对话轮数计数，由checkpointer 跨重启保存
    project_id: str |None  # 当前项目标识， 随着state传入图内节点
    working_state: dict | None  # 当前任务状态（Working State.model_dump的dict形式，随着checkpointer进行持久化）
    task_understanding: dict | None  # 本轮理解结果 model_dump:intent/goal/complexity/uncertainty/done
    mode: Literal['react', 'plan_execute'] | None  # 路有结果，共用tool_node，回调时使用
    short_memory: dict | None  # 短期记忆状态（ShortTermMemory.model_dump 的 dict，随 checkpointer 持久化）

