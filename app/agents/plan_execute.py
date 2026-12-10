#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/1 10:23
# @Author : hgr
# @File : plan_execute.py
# @Software: PyCharm
"""
desc:
    Plan-Execute 模式：规划、执行、检查三个节点
"""
import time

from langchain_core.messages import SystemMessage, AIMessage
from langgraph.constants import END
from pydantic import BaseModel, Field

from agents.base import BaseAgent
from core.state import AgentState
from infra.llm import build_llm
from infra.telemetry import child_span, span_error, record_llm_call
from memory.compaction import build_view
from memory.working_state import WorkingState
from tools.registry import tools


class PlanResult(BaseModel):
    steps: list[str] = Field(description="把目标拆成可执行的步骤，按照先后顺序排列")

class CheckResult(BaseModel):
    all_done: bool = Field(description="当前步骤完成后，整个目标是否全部完成")
    result: str = Field(description="当前步骤的关键结果摘要")

class PlannerAgent(BaseAgent):
    def __init__(self):
        super().__init__()
        self.system_prompt = """你是任务规划器。根据用户目标，把它拆成 2~6 个可执行的步骤。
每步要是具体的动作（调用工具、查资料、写内容），不要写“思考一下”这种空话。
步骤按先后顺序排列，最后一步必须是能产出最终结果的那一步。"""
        self.llm = build_llm().with_structured_output(PlanResult, method="json_mode")

    def run(self, state:AgentState):
        ws = WorkingState(**(state.get("working_state") or {}))
        memory_block = f"\n\n【长期记忆】\n{state['long_memory']}" if state.get("long_memory") else ""
        view, stm_dict = build_view(state)
        input = [SystemMessage(content=self.system_prompt + memory_block)] + view

        with child_span('node.plan', node="plan") as span:
            try:
                started = time.time()
                res = self.llm.invoke(input)
                record_llm_call(span, input, res, started)
                span.set_attribute("steps_count", len(res.steps))
                span.set_attribute("steps", "→".join(res.steps))
            except Exception as e:
                span_error(span, e)
                raise
        ws.set_next_steps(res.steps)
        ws.set_status('in_progress')

        print(f"【规划】目标：{ws.goal} / 步骤：{res.steps}")

        return {
            'working_state': ws.model_dump(),
            'messages': [AIMessage(content="计划：" + " → ".join(res.steps))],
            "short_memory": stm_dict
        }

class ExecutorAgent(BaseAgent):
    def __init__(self):
        super().__init__()
        self.tools = tools
        self.llm = build_llm().bind_tools(self.tools)
        self.system_prompt = """你是执行者。每次只执行【当前这一步】，不要跳到后面的步骤。
需要查文件或目录时调用工具；这一步做完后，直接用文字给出结果，不要继续调用工具。"""

    def run(self, state:AgentState):
        ws = WorkingState(**(state.get("working_state") or {}))

        current_step = ws.next_steps[0] if ws.next_steps else ws.goal

        memory_block = f"\n\n【长期记忆】\n{state['long_memory']}" if state.get("long_memory") else ""

        step_block = (
             f"\n\n【当前任务状态】\n{ws.to_prompt()}\n"
            f"【本次只执行这一步】{current_step}"
        )
        view, stm_dict = build_view(state)
        input = [SystemMessage(content=self.system_prompt + memory_block + step_block)] + view

        with child_span("node.execute", node="execute") as span:
            try:
                started = time.time()
                res = self.llm.invoke(input)
                record_llm_call(span, input, res, started)
                span.set_attribute("current_step", current_step)
                span.set_attribute("has_tool_calls", bool(res.tool_calls))
            except Exception as e:
                span_error(span, e)
                raise

        print(f"【执行】{current_step} / 工具调用：{bool(res.tool_calls)}")

        return {"messages": [res], "short_memory": stm_dict}

class CheckAgent(BaseAgent):
    def __init__(self):
        super().__init__()
        self.system_prompt = """你是检查员。判断当前这一步是否做完，并给出关键结果摘要。
whole_done 为 true 表示整个目标已完成；只要还有步骤没做，就填 false。
result 用一句话写这一步得到了什么，不要重复整段对话。"""
        self.llm = build_llm().with_structured_output(PlanResult, method="json_mode")

    def run(self, state: AgentState):
        ws = WorkingState(**(state.get("working_state") or {}))
        current_step = ws.next_steps[0] if ws.next_steps else ""

        memory_block = f"\n\n【长期记忆】\n{state['long_memory']}" if state.get("long_memory") else ""

        check_block = (
            f"\n\n【当前任务状态】\n{ws.to_prompt()}\n"
            f"【本轮要检查的步骤】{current_step}"
        )
        view, stm_dict = build_view(state)
        input = [SystemMessage(content=self.system_prompt + memory_block + check_block)] + view

        with child_span("node.check", node='check') as span:
            try:
                started = time.time()
                res = self.llm.invoke(input)
                record_llm_call(span, input, res, started)
                span.set_attribute("all_done", res.all_done)
                span.set_attribute("result_preview", str(res.result))
            except Exception as e:
                span_error(span, e)
                raise

        if current_step:
            ws.set_result(current_step, res.result)
            ws.complete_steps(current_step)
        if res.all_done or not ws.next_steps:
            ws.set_status('done')
        else:
            ws.set_status('in_progress')

        print(f"【检查】{current_step} / 完成：{res.all_done} / 剩余： {ws.next_steps}")
        return {
            'working_state': ws.model_dump(),
            'messages': [AIMessage(content=f"已完成：{current_step}")],
            "short_memory": stm_dict
        }

def should_continue_execute(state: AgentState) -> str:
    """执行节点后：有工具调用去 tool_node，否则去 check_node"""
    last_msg = state["messages"][-1]
    if last_msg.tool_calls:
        return "tool_node"
    return "check_node"

def route_after_check(state: AgentState) -> str:
    """检查节点后：状态 done 就结束，否则继续执行下一步"""
    ws = WorkingState(**(state.get("working_state") or {}))
    if ws.status == 'done':
        return END
    return "execute_node"