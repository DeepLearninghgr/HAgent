#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/9 10:54
# @Author : hgr
# @File : telemetry.py
# @Software: PyCharm
"""
desc:
    OTel基础设施
"""
import atexit
import os
import time

from langchain_core.messages.utils import count_tokens_approximately
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace import Status, StatusCode
from contextvars import ContextVar

SERVICE_NAME="hagent"
OTLP_ENDPOINT = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "localhost:4317")
_provider = None
_current_turn_span: ContextVar = ContextVar("_current_turn_span", default=None)

def setup_telemetry() -> TracerProvider:
    """建 OTel 基础设施：Resource + OTLP exporter + Batch processor。
    幂等：重复调用返回同一个 provider。"""
    global _provider
    if _provider is not None:
        return _provider

    resource = Resource.create({"service.name": SERVICE_NAME})  # Jaeger 里按服务名过滤链路，这是标准字段。
    exporter = OTLPSpanExporter(endpoint=OTLP_ENDPOINT, insecure=True)
    provider = TracerProvider(resource=resource)
    provider.add_span_processor(BatchSpanProcessor(exporter))
    trace.set_tracer_provider(provider)
    _provider = provider

    # 程序退出时冲刷未导出的 span，否则最后几条会丢
    atexit.register(provider.force_flush)

    return provider

def get_tracer(name:str=SERVICE_NAME):
    """各个模块统一从这里拿 tracer"""
    return trace.get_tracer(name)

def span_error(span, exc:Exception) -> None:
    """统一记录到 span：状态 + 属性 + event"""
    span.set_status(Status(StatusCode.ERROR, str(exc)))
    span.record_exception(exc)

def start_turn_span(thread_id: str, turn_count: int, user_input: str):
    """每轮用户输入时建根 span，返回 (span, token)。
    token 用于结束时 reset ContextVar，避免跨轮串扰。"""
    tracer = get_tracer()
    span = tracer.start_span(
        f"user_turn.{turn_count}",
        attributes={
            "thread_id": thread_id,  # 方便定位
            "turn_count": turn_count,
            "user_input": user_input[:200],  # 截断，避免 prompt 过长
        },
    )
    token = _current_turn_span.set(span.get_span_context())  # 返回token
    return span, token

def end_turn_span(span, token) -> None:
    """结束根 span 并重置 ContextVar"""
    span.end()
    _current_turn_span.reset(token)  # 重置，避免污染下一轮

def child_span(name: str, **attributes):
    """节点里建子 span：自动以当前轮次的根 span 为父"""
    tracer = get_tracer()
    parent_ctx = _current_turn_span.get()
    ctx = trace.set_span_in_context(trace.NonRecordingSpan(parent_ctx)) if parent_ctx else None
    return tracer.start_span(name, context=ctx, attributes=attributes)

def record_llm_call(span, input_messages: list, response, started_at: float) -> None:
    """把一次 LLM 调用的归因字段写进 span：输入规模 + 耗时 + 输出规模"""
    duration = time.time() - started_at
    approx_in = count_tokens_approximately(input_messages)
    content = response.content
    text = content if isinstance(content, str) else str(content)

    span.set_attribute("llm.duration_s", round(duration, 3))  # 模型调用耗时
    span.set_attribute("llm.approx_input_tokens", approx_in)  # 输入的token数
    span.set_attribute("llm.output_chars", len(text))  # 输出的长度
    span.set_attribute("llm.finish_reason", str(response.response_metadata.get("finish_reason", "unknown")))  #  是否被截断

    usage = response.response_metadata.get("token_usage") or {}
    if usage:
        span.set_attribute("llm.prompt_tokens", usage.get("prompt_tokens", 0))
        span.set_attribute("llm.completion_tokens", usage.get("completion_tokens", 0))

    # 归因线索：输入大但耗时短 = 上下文问题；输入小但耗时长 = 模型问题
    span.set_attribute("llm.slow_hint",
        "context_heavy" if approx_in > 6000 and duration < 3 else
        "model_slow" if duration > 5 and approx_in < 3000 else "normal")  # 根据实际情况酌情修改


