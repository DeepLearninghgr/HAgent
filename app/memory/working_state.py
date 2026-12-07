#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/3 15:55
# @Author : hgr
# @File : working_state.py
# @Software: PyCharm
"""
desc:
    任务状态模型 Working State  ------  与框架无关，不依赖LangGraph
"""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

TaskStatus = Literal['idle', 'in_progress', 'blocked', 'done']

class WorkingState(BaseModel):
    """当前任务的状态：目标、进度、代办、关键中间结果"""
    goal: str = ""
    status: TaskStatus = 'idle'
    blocked_reason: str = ""
    completed: list[str] = Field(default_factory=list)  # 已完成的步骤
    next_steps: list[str] = Field(default_factory=list)   # 代办事项
    key_results: dict[str, str] = Field(default_factory=dict)  # 中间关键结果
    updated_at: str = ""

    def _touch(self):
        """内部调用：更新时间戳，调用方不用管"""
        self.updated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    def set_status(self, status: TaskStatus, blocked_reason: str = ""):
        """修改状态；blocked时记录原因，其它状态清空原因"""
        self.status = status
        self.blocked_reason = blocked_reason if status == 'blocked' else ''
        self._touch()

    def complete_step(self, step: str):
        """完成一步；从代办移除，记录已完成"""
        if step not in self.completed:
            self.completed.append(step)
        self.next_steps = [s for s in self.next_steps if s != step]
        self._touch()

    def set_next_steps(self, steps: list[str]):
        """更新代办"""
        self.next_steps = list(steps)
        self._touch()

    def set_result(self, key: str, value: str):
        """记录关键结果"""
        self.key_results[key] = value
        self._touch()

    def to_prompt(self) -> str:
        """格式化成注入模型的文本块：纯字符串处理，不依赖任何框架"""
        if not any([
            self.goal,
            self.completed,
            self.next_steps,
            self.key_results,
            self.blocked_reason
        ]):
            return ""

        lines = ["【当前任务状态】"]

        if self.goal:
            lines.append(f"- 目标： {self.goal}")
        lines.append(f"- 状态：{self.status}")

        if self.status == 'blocked' and self.blocked_reason:
            lines.append(f"- 阻塞原因：{self.blocked_reason}")
        if self.completed:
            lines.append("- 已完成：" + "; ".join(self.completed))
        if self.next_steps:
            lines.append("- 代办：" + "; ".join(self.next_steps))
        if self.key_results:
            lines.append("- 关键结果：" + "; ".join(f"{k}={v}" for k, v in self.key_results.items()))

        return "\n".join(lines)