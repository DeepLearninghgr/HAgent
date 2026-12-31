#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/31 15:53
# @Author : hgr
# @File : planner_nodes.py
# @Software: PyCharm
"""
desc:
    
"""
import json
import re

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

from app.agents.schemas import PlannerOutput
from app.agents.state import PlannerState
from app.core.config import settings


def create_planner_model() -> ChatOpenAI:
    if not settings.LLM_API_KEY:
        raise ValueError("未配置 LLM_API_KEY")

    if not settings.LLM_BASE_URL:
        raise ValueError("未配置 LLM_BASE_URL")

    return ChatOpenAI(
        model=settings.LLM_MODEL,
        api_key=settings.LLM_API_KEY,
        base_url=settings.LLM_BASE_URL,
        temperature=0.2,
        max_tokens=settings.LLM_MAX_TOKENS,
        timeout=settings.LLM_TIMEOUT,
        max_retries=0,
    )


async def prepare_planner_context(
    state: PlannerState,
) -> dict:
    task_input = state["task_input"]

    messages = [
        SystemMessage(
            content=(
                "你是 HAgent 系统中的 Planner Agent，"
                "负责将用户的复杂任务拆解为可执行的步骤计划。\n\n"

                "你的职责：\n"
                "1. 理解用户的最终目标。\n"
                "2. 将任务拆解为粒度合理、可独立执行的步骤。\n"
                "3. 判断步骤之间真实的数据依赖关系。\n"
                "4. 对没有依赖关系的步骤，不要人为添加依赖，"
                "以便 Workflow Engine 后续并发执行。\n"
                "5. 每个步骤必须有明确的工作内容和预期产出。\n\n"

                "规划原则：\n"
                "1. 不要把一个简单任务拆成大量琐碎步骤。\n"
                "2. 不要默认每个步骤都需要独立 Agent。\n"
                "3. 不要把 Workflow 调度、数据库状态管理等"
                "系统内部操作拆成用户任务步骤。\n"
                "4. 不要编造用户没有提供的业务信息。\n"
                "5. dependencies 只能引用当前计划中存在的 step_key。\n"
                "6. 必须生成无环的依赖关系。\n"
                "7. 步骤数量根据任务复杂度决定，不固定为两个或多个。\n\n"

                "输出要求：\n"
                "只输出 JSON，不要输出 Markdown 代码块，不要添加解释。\n"
                "JSON 必须包含 plan_summary 和 steps。\n"
                "每个 Step 必须包含 step_key、name、description、"
                "dependencies。"
            )
        ),
        HumanMessage(
            content=f"请为以下用户任务制定执行计划：\n\n{task_input}"
        ),
    ]

    return {"messages": messages}


async def generate_plan(state: PlannerState) -> dict:
    model = create_planner_model()

    response = await model.ainvoke(state["messages"])

    content = response.content

    if isinstance(content, list):
        content = "\n".join(
            str(item.get("text", item))
            if isinstance(item, dict)
            else str(item)
            for item in content
        )

    if not isinstance(content, str) or not content.strip():
        raise ValueError("Planner 模型返回内容为空")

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
        parsed = json.loads(json_content)
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"Planner 返回的内容不是合法 JSON：{exc}"
        ) from exc

    planner_output = PlannerOutput.model_validate(parsed)

    usage = response.usage_metadata or {}

    return {
        "planner_output": planner_output.model_dump(),
        "raw_response": content,
        "model": response.response_metadata.get(
            "model_name",
            settings.LLM_MODEL,
        ),
        "usage": usage,
    }