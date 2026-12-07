#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/1 10:24
# @Author : hgr
# @File : extractor.py
# @Software: PyCharm
"""
desc:
    长期记忆的抽取
"""

from typing import Literal
from langchain_core.messages import SystemMessage, HumanMessage, get_buffer_string, AIMessage
from pydantic import BaseModel, Field

from infra.llm import build_llm
from memory.prompts import EXTRACT_PROMPT

class MemoryOps(BaseModel):
    action: Literal['add', 'remove', 'update']
    namespace: Literal['user', 'project']
    key: str
    content: str = ""  # add/update 时的新内容；remove时可为空
    old_text: str = ""  # update/remove 时，指明改、删除哪条已有记忆
    evidence: str = ""  # 来源，update和add时填写

class ExtractionResult(BaseModel):
    operations: list[MemoryOps]



def memory_extractor(messages, existing_memories: list[str]):
    extract_llm = build_llm().with_structured_output(ExtractionResult, method="json_mode")

    # 过滤掉工具调用结果
    core_msg = [m for m in messages if isinstance(m, (HumanMessage, AIMessage))]

    conversation = get_buffer_string(core_msg)
    if not conversation.strip():
        return []

    prompt = EXTRACT_PROMPT.format(
        conversation=conversation,
        existing_memories="\n".join(existing_memories) or "暂无"
    )
    result = extract_llm.invoke(
        [
            SystemMessage(content=prompt)
        ]
    )
    return result.operations
