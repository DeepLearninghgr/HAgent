#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/31 15:17
# @Author : hgr
# @File : schemas.py
# @Software: PyCharm
"""
desc:
    Agent 执行结果的数据校验
"""

from typing import Any, Literal

from pydantic import BaseModel, Field


class StepAgentOutput(BaseModel):
    step_key: str = Field(min_length=1)
    result: Any
    output_type: Literal["json", "text"]
    raw_response: str
    model: str
    usage: dict[str, Any] = Field(default_factory=dict)
