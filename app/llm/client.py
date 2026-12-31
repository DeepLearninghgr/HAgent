#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/31 14:59
# @Author : hgr
# @File : client.py
# @Software: PyCharm
"""
desc:
统一大模型调用客户端。

职责：
1. 读取统一模型配置
2. 管理 OpenAI 兼容 API 客户端
3. 统一处理模型调用
4. 统一处理异常和返回结果
"""

from dataclasses import dataclass
from typing import Optional

from openai import (
    AsyncOpenAI,
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    RateLimitError,
)

from app.core.config import settings


# ============================================================
# 异常定义
# ============================================================

class LLMError(Exception):
    """LLM 基础异常。"""


class LLMConfigError(LLMError):
    """LLM 配置异常。"""


class LLMRequestError(LLMError):
    """LLM 请求异常。"""


class LLMTimeoutError(LLMError):
    """LLM 请求超时。"""


class LLMResponseError(LLMError):
    """LLM 返回结果异常。"""


# ============================================================
# 统一返回结构
# ============================================================

@dataclass
class LLMResponse:
    """模型调用结果。"""

    content: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


# ============================================================
# LLM Client
# ============================================================

class LLMClient:

    def __init__(self):
        """
        初始化客户端。

        采用延迟初始化：
        只有真正创建 LLMClient 时才检查配置，
        不会因为没有 API Key 导致项目导入失败。
        """

        if not settings.LLM_API_KEY:
            raise LLMConfigError(
                "未配置 LLM_API_KEY，请检查 .env 文件"
            )

        if not settings.LLM_BASE_URL:
            raise LLMConfigError(
                "未配置 LLM_BASE_URL，请检查 .env 文件"
            )

        self.model = settings.LLM_MODEL
        self.temperature = settings.LLM_TEMPERATURE
        self.max_tokens = settings.LLM_MAX_TOKENS

        self.client = AsyncOpenAI(
            api_key=settings.LLM_API_KEY,
            base_url=settings.LLM_BASE_URL,
            timeout=settings.LLM_TIMEOUT,
            max_retries=0,
        )

    async def chat(
        self,
        messages: list[dict],
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
    ) -> LLMResponse:
        """
        调用大模型进行对话。

        Args:
            messages:
                OpenAI Chat Completions 格式的消息列表。

            temperature:
                可选，覆盖全局 temperature。

            max_tokens:
                可选，覆盖全局 max_tokens。

        Returns:
            LLMResponse
        """

        if not messages:
            raise ValueError("messages 不能为空")

        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=(
                    temperature
                    if temperature is not None
                    else self.temperature
                ),
                max_tokens=(
                    max_tokens
                    if max_tokens is not None
                    else self.max_tokens
                ),
            )

        except APITimeoutError as exc:
            raise LLMTimeoutError(
                f"模型请求超时，超过 {settings.LLM_TIMEOUT} 秒"
            ) from exc

        except APIConnectionError as exc:
            raise LLMRequestError(
                f"无法连接模型服务：{exc}"
            ) from exc

        except RateLimitError as exc:
            raise LLMRequestError(
                f"模型服务请求频率受限：{exc}"
            ) from exc

        except APIStatusError as exc:
            raise LLMRequestError(
                f"模型服务返回 HTTP {exc.status_code}：{exc.message}"
            ) from exc

        except Exception as exc:
            raise LLMRequestError(
                f"模型调用发生未知异常：{type(exc).__name__}: {exc}"
            ) from exc

        if not response.choices:
            raise LLMResponseError("模型没有返回任何候选结果")

        content = response.choices[0].message.content

        if not content:
            raise LLMResponseError("模型返回内容为空")

        usage = response.usage

        return LLMResponse(
            content=content,
            model=response.model or self.model,
            prompt_tokens=usage.prompt_tokens if usage else 0,
            completion_tokens=(
                usage.completion_tokens if usage else 0
            ),
            total_tokens=usage.total_tokens if usage else 0,
        )

    async def close(self):
        """释放 HTTP 连接资源。"""
        await self.client.close()