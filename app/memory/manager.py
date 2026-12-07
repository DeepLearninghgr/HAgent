#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/1 11:15
# @Author : hgr
# @File : manager.py
# @Software: PyCharm
"""
desc:
    记忆管理模块
"""
from langchain_core.messages.utils import count_tokens_approximately

from config import MEMORY_INTERVAL
from memory.extractor import memory_extractor

def build_namespaces(project_id:str | None) -> list[tuple]:
    """按项目身份返回当前可见的 namespace
    build_namespaces(p1) = [('long_term', 'semantic', 'user'), ('long_term', 'semantic', 'project', 'p1')]   len = 2
    build_namespaces(None) = [('long_term', 'semantic', 'user')]                                              len = 1


    build_namespace 返回的是外层列表，装的是要查哪些namespace
    """

    namespace = [("long_term", "semantic", "user")]
    if project_id:
        namespace.append(("long_term", "semantic", "project", project_id))
    return namespace

def load_long_memory(long_saver, project_id: str | None, limit=5) -> str:
    """从当前可见的namespace读取记忆，拼成注入 prompt 文本"""
    mem_items = []
    for ns in build_namespaces(project_id):
        mem_items.extend(list(long_saver.search(ns, limit=limit)))

    return "\n".join(f" - {item.value['content']}" for item in mem_items)

def should_extract(messages: list, turn_count: int, token_limit:int= 1000000) -> tuple[bool, str]:
    """判断是否满足提取长期记忆的条件"""

    if count_tokens_approximately(messages) >= token_limit:
        return True, "token超限"

    if turn_count >= MEMORY_INTERVAL:
        return True, f"到达{turn_count}次"

    return False, ""

def save_memories(long_saver, operations: list, project_id:str | None, limit: int = 10000) -> int:
    """把提取结果写入store，跳过完全重复的内容，返回实际写入的条数"""
    # 第一阶段：全部验证，收集待执行操作，不写库
    staged = []
    for op in operations:
        # 由程序决定 namespace， 不接受模型给的裸值
        if op.namespace == "user":
            ns = ("long_term", "semantic", "user")
        elif op.namespace == "project":
            if project_id is None:
                continue   # 无项目时不写project memory

            ns = ("long_term", "semantic", "project", project_id)
        else:
            continue   # 未知的namespace直接跳过

        existing = list(long_saver.search(ns, limit=limit))

        if op.action == "add":
            if any(x.value.get("content") == op.content for x in existing):
                continue
            staged.append(("put", ns, op.key, {"content": op.content, "evidence": op.evidence}))

        elif op.action == "update":
            target = next((x for x in existing if op.old_text in x.value["content"]), None)
            if target:
                staged.append(("put", ns, target.key, {"content": op.content, "evidence": op.evidence}))

        elif op.action == "remove":
            target = next((x for x in existing if op.old_text in x.value["content"]), None)
            if target:
                staged.append(("delete", ns, target.key, None))

    # 第二阶段：全部验证通过后，一次性应用
    for action, ns, key, value in staged:
        if action == "delete":
            long_saver.delete(ns, key)
        else:
            long_saver.put(ns, key, value)
    return len(staged)

def collect_existing(long_saver, project_id: str | None) -> tuple[list[str], dict]:
    """返回（给模型看的文本列表，用于定位的内部映射）。"""
    lines = []
    index = {}  # (namespace, key)片段 --> 完整信息， 用于update 和 remove定位
    for ns in build_namespaces(project_id):
        for item in long_saver.search(ns):
            label = 'user' if item.namespace[2] == 'user' else 'project'
            lines.append(f"[{label}/{item.key}]{item.value['content']}")
            index[(item.namespace, item.key)] = item

    return lines, index

def extract_and_save(long_saver, messages, project_id: str | None):
    """完整的提取 + 写入的流程"""

    # 1. 收集已有的记忆给模型看
    existing_lines, _ = collect_existing(long_saver, project_id)

    # 2. 让模型输出操作列表
    operations = memory_extractor(messages, existing_lines)

    # 3.执行操作
    n = save_memories(long_saver, operations, project_id)

    return operations, n