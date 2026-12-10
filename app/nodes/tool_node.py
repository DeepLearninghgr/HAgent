#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/1 10:24
# @Author : hgr
# @File : tool_node.py
# @Software: PyCharm
"""
desc:
    工具定义节点
"""

import os
import time

from langchain_core.messages import ToolMessage
from langgraph.constants import END
from langgraph.types import interrupt

from app.core.state import AgentState
from app.tools.registry import TOOLS
from infra.telemetry import child_span, span_error


# ===========================================工具节点===================================================
class BuildToolNode:

    def run(self, state: AgentState):
        tool_msg = state["messages"][-1]  # 工具调用信息
        cells = [{"name": c['name'], 'args': c['args']} for c in tool_msg.tool_calls]
        ans = interrupt(f"准备调用工具：{cells}, 输入1确认执行，其它内容放弃")
        if ans != '1':
            return {'messages': [ToolMessage(content="用户取消执行工具", tool_call_id=c['id'], name=c['name']) for c in tool_msg.tool_calls]}
        results = []
        for call in tool_msg.tool_calls:  # 要使用哪些工具
            with child_span(
                f"tool.{call['name']}",
                node="tool_node",
                tool_name=call['name'],
                tool_call_id=call['id'],
                args=str(call['args'])
            ) as span:
                try:
                    started = time.time()
                    value = TOOLS[call['name']].invoke(call['args'], config={"configurable": {"thread_id": state["thread_id"]}})
                    span.set_attribute("tool_duration_s", round(time.time() - started, 3))


                    # 将工具执行结果进行落盘
                    text = str(value)
                    if len(text) > 4000:
                        span.set_attribute("tool.result_truncated", True)
                        span.set_attribute("tool.save_to_file", f"{call['id']}.txt")
                except Exception as e:
                    span_error(span, e)
                    raise
                content = text
                if len(text) > 4000:
                    folder = os.path.join("database", "ToolMessage", state["thread_id"])
                    os.makedirs(folder, exist_ok=True)
                    file_name = f"{call['id']}.txt"  # 采用tool_call_id 进行命名
                    with open(os.path.join(folder, file_name), 'w', encoding='utf-8') as f:
                        f.write(text)

                    content = (
                        f"【工具结果较长，共{len(text)}个字符，已保存到{file_name}】\n"
                        f"如需查看细节，调用read_tool_output(file_name='{file_name}')分页读取。\n"
                        f"开头部分：\n{text[:1500]}"
                    )
                results.append(ToolMessage(
                    content=content,
                    tool_call_id=call['id'],
                    name=call['name'],
                ))
        return {'messages': results}

def should_use_tool(state: AgentState) ->str:
    """模型发起工具调用才进tool_node,否则结束这一轮"""
    last_msg = state["messages"][-1]
    if last_msg.tool_calls:
        return "tool_node"
    return END

def route_after_tool(state: AgentState) -> str:
    """工具执行完，按照模式回到对应的节点"""
    if state.get("mode") == "plan_execute":
        return "execute_node"
    else:
        return "react_node"