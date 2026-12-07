#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/11/30 17:51
# @Author : hgr
# @File : tracer.py
# @Software: PyCharm
"""
desc:

"""
import time
from datetime import datetime
from typing import Any
from uuid import UUID

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.outputs import LLMResult


class TracerHandler(BaseCallbackHandler):

    def __init__(self):
        self.end_time = None
        self.start_time = None
        self.count = 0

    def on_llm_start(
        self,
        serialized: dict[str, Any],
        prompts: list[str],
        *,
        run_id: UUID,
        parent_run_id: UUID | None = None,
        tags: list[str] | None = None,
        metadata: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> Any:
        self.count += 1
        self.start_time = time.time()
        print(f"【追踪员】：第{self.count}次调用，开始并记录")

    def on_llm_end(
        self,
        response: LLMResult,
        *,
        run_id: UUID,
        parent_run_id: UUID | None = None,
        tags: list[str] | None = None,
        **kwargs: Any,
    ) -> Any:
        self.end_time = time.time()
        elapsed_time = self.end_time - self.start_time
        print(f"【追踪员】：第{self.count}次调用模型结束，总共耗时{elapsed_time:.2f}秒")