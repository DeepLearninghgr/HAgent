#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/11/25 09:48
# @Author : hgr
# @File : main.py
# @Software: PyCharm
"""
desc:
    HAgent总入口函数
"""
from langchain_core.messages import HumanMessage
from langgraph.types import Command

from config import USER_ID, token_limit
from core.graph import build_graph
from handlers.session import select_threads_id
from handlers.tracer import TracerHandler
from infra.project_registry import ProjectRegistry
from infra.storage import create_stores
from infra.telemetry import setup_telemetry, start_turn_span, end_turn_span
from memory.manager import load_long_memory, should_extract, extract_and_save


def main():
    setup_telemetry()
    # 先建立连接，再传给SqliteSaver
    short_saver, long_saver, short_memory_conn, long_memory_conn = create_stores()  # 本地数据库连接
    registry = ProjectRegistry(long_memory_conn, USER_ID)  # 实例化项目注册器
    project_id = registry.resolve()
    if project_id is None:
        project_id = registry.registry(is_default=True)
    print(f"当前项目 ID: {project_id}")
    graph = build_graph()  # 构建图
    try:
        my_agent = graph.compile(checkpointer=short_saver, store=long_saver)  # 图编译
        short_saver.setup()  # 建表
        thread_id = select_threads_id(short_memory_conn)  # thread_id选择

        config = {"configurable": {"thread_id": thread_id},
                  "callbacks": [TracerHandler()]}


        while True:
            normal_turn = False
            # 获取状态信息
            snap = my_agent.get_state(config=config)
            if snap.next:
                ans = input(f"上次停在了这里，是否继续上次任务？\n 输入 1 确认执行，其它放弃: ").strip()
                payload = Command(resume=ans)
            else:
                query = input(">我:").strip()
                if query == 'q':
                    break
                if query == '':
                    continue

                # 只有当用户真实输入的文字后才会进行计数
                prev_count  = snap.values.get("turn_count", 0) if snap.values else 0
                turn_count = prev_count + 1
                normal_turn = True
                long_memory = load_long_memory(long_saver, project_id)  # 加载长期记忆

                payload = {
                    'messages': HumanMessage(content=query),
                    'long_memory': long_memory,
                    'thread_id': thread_id,
                    "turn_count": turn_count,
                    "project_id": project_id
                }
                # 用户输入处理后建根
                turn_span, span_token = start_turn_span(thread_id, turn_count, query)

            for chunk, meta in my_agent.stream(
                payload,
                config=config,
                stream_mode="messages"
            ):
                if meta.get('langgraph_node') in ['task_understanding_node', 'mode_router_node', 'memory_node']:
                    continue
                print(chunk.content, end="")

            assert isinstance(turn_span, object)
            end_turn_span(turn_span, span_token)
            if normal_turn:
                final_state = my_agent.get_state(config).values
                # print(f"final_state的类别：{type(final_state)}")  # 应该是一个字典类型
                if (final_state.get("task_understanding") or {}).get('intent') != "memory":  # 显式处理过的不再重复
                    full_messages = final_state["messages"]
                    need, reason = should_extract(full_messages, final_state['turn_count'], token_limit)
                    if need:
                        ops, n = extract_and_save(long_saver, full_messages, project_id)
                        print(f"\n[记忆整理：{reason}，{n} 条]")
                        my_agent.update_state(config, {"turn_count": 0})



    finally:
        long_memory_conn.close()
        short_memory_conn.close()  # 连接只开一次，退出时关掉

if __name__ == '__main__':
    main()