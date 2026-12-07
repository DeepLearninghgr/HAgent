#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/4 16:18
# @Author : hgr
# @File : compaction.py
# @Software: PyCharm
"""
desc:
     对话历史压缩：只在送入模型前替换，不改 checkpointer 里的原文
"""
import logging
import os
import time

from langchain_core.messages import SystemMessage
from langchain_core.messages.utils import count_tokens_approximately
from pydantic import BaseModel

from config import INEFFECTIVE_LIMIT, COOLDOWN_SECONDS, COMPACT_THRESHOLD, PROTEST_FIRST_N, TAIL_TOKEN_BUDGET, \
    KEEP_RECENT


class ShortTermMemory(BaseModel):
    failure_until: float = 0.0  # 冷却截止时间戳，0表示不在冷却
    ineffective_count: int = 0  # 连续无效的压缩次数，到2就进行熔断
    compression_count: int = 0  # 连续成功压缩的次数（第二条的头部衰减要用，先留着）

    def in_cooldown(self, now:float) -> bool:
        """
        判断当前是否还在冷却中
        :param now:  当前时间戳
        :return:如果现在的时间还在截止的时间之前，说明没有结束冷却，返回True，否则返回False
        """
        return now < self.failure_until

    def tripped(self) -> bool:
        """
        判断是否熔断
        :return:大于等于默认次数2次就进行熔断，停止自动压缩，请人工进行干预或者重启会话
        """
        return self.ineffective_count >= INEFFECTIVE_LIMIT

    def start_cooldown(self, now: float, second: int = COOLDOWN_SECONDS) -> None:
        self.failure_until = now + second

    def record_ineffective(self) -> None:
        """记录一次无效压缩"""
        self.ineffective_count += 1

    def record_success(self) -> None:
        """记录一次成功压缩"""
        self.compression_count += 1
        self.ineffective_count = 0  # 将无效压缩重置为0
        self.failure_until = 0.0  # 成功后解除冷却

    def reset(self) -> None:
        """人工强制恢复"""
        self.ineffective_count = 0
        self.failure_until = 0.0

def should_compact(messages: list, stm:ShortTermMemory, now: float | None = None) -> tuple[bool, str]:
    now = time.time() if now is None else now

    if count_tokens_approximately(messages) < COMPACT_THRESHOLD:
        return False, ""

    if stm.in_cooldown(now):
        # 判断当前是否在冷却时间内
        return False, f"cooldown: {stm.failure_until - now: .0f}s"

    if stm.tripped():
        # 判断是否已经熔断
        return False, "ineffective"

    return True, ""

def effective_protect_first_n(stm: ShortTermMemory) -> int:
    """首次压缩前保护开头的若干条；压缩一次后归零，避免开场消息永久占位"""
    if stm.compression_count >= 1:
        return 0
    return PROTEST_FIRST_N

def protected_head_size(messages: list, stm:ShortTermMemory) -> int:
    """头部保护条数 = 开头的system消息（如有） + 会衰减的额外保护条数"""
    head = 1 if messages and isinstance(messages[0], SystemMessage) else 0
    return head + effective_protect_first_n(stm)

def tail_start_index(messages: list, head_size: int) -> int:
    """从末尾往前累加 token， 圈出尾部保护区；返回尾部第一条的下标（即压缩区间的右端点）"""
    n = len(messages)
    acc = 0
    cut = n
    for i in range(n-1, head_size - 1, -1):
        acc += count_tokens_approximately([messages[i]])
        if acc > TAIL_TOKEN_BUDGET:
            break
        cut = i
    min_cut = max(head_size, n - KEEP_RECENT)
    return max(head_size, min(cut, min_cut))

def plan_window(messages: list, stm: ShortTermMemory) -> tuple[int, int]:
    """返回要压缩的区间(start, end)：messages[strat: end]送进去摘要，其余保留原样"""
    start = protected_head_size(messages, stm)
    end = tail_start_index(messages, start)
    return start, end
