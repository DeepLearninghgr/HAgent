#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/31 09:42
# @Author : hgr
# @File : plan.py
# @Software: PyCharm
"""
desc:
    plan 创建接口的数据结构的定义
"""
from typing import Literal

from pydantic import BaseModel, Field


class PlanStepCreate(BaseModel):
    """创建plan时的单个Step"""

    step_key: str = Field(
        min_length=1,
        max_length=50,
        description="Step 唯一标识，例如 analyze"
    )

    name: str = Field(
        min_length=1,
        max_length=200,
        description="Step 名称"
    )

    description: str = Field(
        min_length=1,
        description="Step 执行说明"
    )

    display_order: int = Field(
        ge=0,
        description="展示顺序，不代表执行依赖",
    )

    execution_type: Literal["agent", "tool"] = Field(
        default="agent",
        description="Step 执行类型",
    )

class PlanStepDependencyCreate(BaseModel):
    """声明两个 Step 之间的依赖关系"""
    step_key: str = Field(
        min_length=1,
        max_length=50,
        description="当前 Step"
    )

    depends_on_step_key: str = Field(
        min_length=1,
        max_length=50,
        description="当前 Step 所依赖的Step"
    )

class PlanCreate(BaseModel):
    """创建 Plan 的请求参数"""

    steps: list[PlanStepCreate] = Field(
        min_length=1,
        description="Plan 包含的步骤"
    )

    dependencies: list[PlanStepDependencyCreate] = Field(
        default_factory=list,
        description="Step 之间的依赖关系",
    )