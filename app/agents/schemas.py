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

from pydantic import BaseModel, Field, model_validator


class StepAgentOutput(BaseModel):
    step_key: str = Field(min_length=1)
    result: Any
    output_type: Literal["json", "text"]
    raw_response: str
    model: str
    usage: dict[str, Any] = Field(default_factory=dict)


class PlannerStep(BaseModel):
    """Planner 生成的单个执行步骤。"""

    step_key: str = Field(
        min_length=1,
        max_length=50,
        description="Step 唯一标识，例如 analyze",
    )

    name: str = Field(
        min_length=1,
        max_length=200,
        description="步骤名称",
    )

    description: str = Field(
        min_length=1,
        description="明确描述该步骤需要完成的工作和预期产出",
    )

    dependencies: list[str] = Field(
        default_factory=list,
        description="当前步骤依赖的其他 Step 的 step_key",
    )

    execution_type: Literal["agent", "tool"] = Field(
        default="agent",
        description="Step 执行类型：agent 或 tool",
    )


class PlannerOutput(BaseModel):
    """Planner 生成的完整执行计划。"""

    plan_summary: str = Field(
        min_length=1,
        description="本次任务的整体执行目标",
    )

    steps: list[PlannerStep] = Field(
        min_length=1,
        description="按照逻辑顺序排列的执行步骤",
    )

    @model_validator(mode="after")
    def validate_step_dependencies(self):
        step_keys = [step.step_key for step in self.steps]

        if len(step_keys) != len(set(step_keys)):
            raise ValueError("Planner 输出中存在重复的 step_key")

        step_key_set = set(step_keys)

        for step in self.steps:
            if step.step_key in step.dependencies:
                raise ValueError(
                    f"Step 不能依赖自己：{step.step_key}"
                )

            for dependency in step.dependencies:
                if dependency not in step_key_set:
                    raise ValueError(
                        f"依赖的 Step 不存在：{dependency}"
                    )

            if len(step.dependencies) != len(set(step.dependencies)):
                raise ValueError(
                    f"Step 存在重复依赖：{step.step_key}"
                )

        return self