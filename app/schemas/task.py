#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/30 17:03
# @Author : hgr
# @File : task.py
# @Software: PyCharm
"""
desc:
    Task api 请求和响应模型
"""
import uuid
from datetime import datetime

from pydantic import BaseModel, Field, field_validator, ConfigDict


class TaskCreate(BaseModel):
    """创建任务的请求参数"""
    input: str = Field(min_length=1, max_length=10000)

    @field_validator("input")
    @classmethod
    def validate_input(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("任务内容不能为空")
        return value

class TaskResponse(BaseModel):
    """创建任务后的响应数据"""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    input: str
    status: str
    created_at: datetime