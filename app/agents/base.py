#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/1 10:23
# @Author : hgr
# @File : base.py
# @Software: PyCharm
"""
desc:
    
"""
from typing import Literal

from langgraph.runtime import Runtime
from pydantic import BaseModel, Field

from core.state import AgentState


class TaskUnderstanding(BaseModel):
    intent: Literal['task', 'query', 'memory', 'control'] = Field(description="交互性质：task=要办成一件事（会动工具或文件）；query=只要一个答案或聊天；memory=要求记住、忘掉或查询记忆；control=结束、暂停、取消或切换任务")
    done: bool = Field(description="用户的输入中是否明确表示当前这件事已经结束了")
    goal: str = Field(description="从用户输入中抽取出本轮任务目标")
    complexity: Literal['low', 'medium', 'high'] = Field(description="任务复杂度：需要多步、多个工具协作时给high")
    uncertainty: Literal['low', 'medium', 'high'] = Field(description="不确定性：信息缺失、需要先探索时给high")
    mode: Literal['react', 'plan_execute'] = Field(description="执行模式：react 直接执行；plan_execute：先规划在执行")
    mode_reason: str = Field(description="一句话说明选择这个模式的原因")


class BaseAgent:

    def __init__(self):
        self.llm = None
        self.agent = None
        self.tools = None

    def run(self, state: AgentState):
        raise NotImplementedError("子类实现")