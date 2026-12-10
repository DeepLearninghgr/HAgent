#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/1 10:24
# @Author : hgr
# @File : react.py
# @Software: PyCharm
"""
desc:
    ReAct执行节点：直接执行任务，工具调用后由 tool_node 回跳
"""
import time

from langchain.agents import create_agent
from langchain_core.messages import SystemMessage

from agents.base import BaseAgent
from core.state import AgentState
from infra.llm import build_llm
from infra.telemetry import child_span, span_error, record_llm_call
from memory.compaction import build_view
from memory.working_state import WorkingState
from tools.registry import run_terminal, tools


class ReactAgent(BaseAgent):
    def __init__(self):
        super().__init__()
        self.tools = tools
        self.llm = build_llm().bind_tools(self.tools)
        self.system_prompt = """你是一个个人 AI 助手，既能回答问题，也能调用工具真正把事情办完。

你有三个工具：
1. scan_files：扫描笔记目录，找出新增或修改的 .md 文件。整理笔记前先调用它；返回为空说明没有新增，不用重复整理。
2. run_terminal：在本机 PowerShell 执行命令，用于查看目录、查看文件内容、运行脚本、git 查询。禁止删除、格式化、改系统设置、关进程等破坏性命令；命令需要用户确认才会执行。
3. read_tool_output：工具结果提示“已保存”且你需要看细节时，用它按文件名分页读取。

当用户要求整理笔记、查看文件、检查目录时，必须调用对应工具，不要凭空回答。
回答学习类问题时，结合长期记忆和当前任务状态，给出贴合用户情况的解释或建议。
如果下方【当前任务状态】里有目标或待办，优先沿着它继续推进。"""

    def run(self, state: AgentState):
        # 还原任务状态纸条，注入prompt
        ws = WorkingState(**(state.get("working_state") or {}))
        ws_prompt = ws.to_prompt()

        # ==================================agent的记忆模块===================================================
        memory_block = f"\n\n【长期记忆】\n{state['long_memory']}" if state.get('long_memory') else ""
        working_block = f"\n\n{ws_prompt}" if ws_prompt else ""

        view, stm_dict = build_view(state)
        input = [SystemMessage(content=self.system_prompt + memory_block + working_block)] + view
        # ===================================================================================================
        with child_span("node.react", node="react") as span:
            try:
                started = time.time()
                res = self.llm.invoke(input)
                record_llm_call(span, input, res, started)
                span.set_attribute("has_tool_calls", bool(res.tool_calls))
                if res.content:
                    span.set_attribute("answer_preview", str(res.content))
            except Exception as e:
                span_error(span, e)
                raise

        return {'messages': [res], 'short_memory': stm_dict}
