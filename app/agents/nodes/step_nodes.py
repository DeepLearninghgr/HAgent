#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/31 15:23
# @Author : hgr
# @File : step_nodes.py
# @Software: PyCharm
"""
desc:
    
"""

import json
import re
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

from app.agents.state import StepAgentState
from app.core.config import settings


def create_chat_model() -> ChatOpenAI:
    if not settings.LLM_API_KEY:
        raise ValueError("未配置 LLM_API_KEY")

    if not settings.LLM_BASE_URL:
        raise ValueError("未配置 LLM_BASE_URL")

    return ChatOpenAI(
        model=settings.LLM_MODEL,
        api_key=settings.LLM_API_KEY,
        base_url=settings.LLM_BASE_URL,
        temperature=settings.LLM_TEMPERATURE,
        max_tokens=settings.LLM_MAX_TOKENS,
        timeout=settings.LLM_TIMEOUT,
        max_retries=0,
    )


async def prepare_context(state: StepAgentState) -> dict:
    node = state["node"]
    input_data = state["input_data"]

    context = {
        "task_input": input_data.get("task_input", ""),
        "dependencies": input_data.get("dependencies", {}),
    }

    messages = [
        SystemMessage(
            content=(
                "你是 HAgent 系统中的一个任务执行 Agent。"
                "你需要根据当前 Step 的任务描述完成工作。"
                "如果存在上游步骤输出，必须结合上游输出完成任务。"
                "不要编造不存在的信息。"
                "直接返回当前步骤的执行结果。"
                "如果任务要求 JSON，返回合法 JSON。"
            )
        ),
        HumanMessage(
            content=(
                f"当前步骤名称：{node.name}\n"
                f"当前步骤标识：{node.step_key}\n"
                f"当前步骤任务描述：{node.description}\n\n"
                f"执行上下文：\n"
                f"{json.dumps(context, ensure_ascii=False, default=str)}"
            )
        ),
    ]

    return {"messages": messages}


async def execute_agent(state: StepAgentState) -> dict:
    model = create_chat_model()

    response = await model.ainvoke(state["messages"])

    return {"response": response}


async def format_output(state: StepAgentState) -> dict:
    response = state["response"]
    node = state["node"]

    content = response.content

    if isinstance(content, list):
        content = "\n".join(
            str(item.get("text", item))
            if isinstance(item, dict)
            else str(item)
            for item in content
        )

    if not isinstance(content, str) or not content.strip():
        raise ValueError("Agent 返回内容为空")

    content = content.strip()

    json_match = re.search(
        r"```(?:json)?\s*(.*?)```",
        content,
        re.DOTALL | re.IGNORECASE,
    )

    json_content = (
        json_match.group(1).strip()
        if json_match
        else content
    )

    try:
        parsed_result: Any = json.loads(json_content)
        output_type = "json"
    except json.JSONDecodeError:
        parsed_result = None
        output_type = "text"

    return {
        "output_data": {
            "step_key": node.step_key,
            "result": (
                parsed_result
                if parsed_result is not None
                else content
            ),
            "output_type": output_type,
            "raw_response": content,
            "model": response.response_metadata.get(
                "model_name",
                settings.LLM_MODEL,
            ),
            "usage": response.usage_metadata or {},
        }
    }
