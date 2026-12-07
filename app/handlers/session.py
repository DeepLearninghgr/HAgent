#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/1 11:08
# @Author : hgr
# @File : session.py
# @Software: PyCharm
"""
desc:
    会话选择以及管理
"""
from utils import list_threads_sqlite3


def select_threads_id(short_memory_conn):
    thread_id_map: dict = list_threads_sqlite3(short_memory_conn)
    print(f"\n{'序号':<6}{'对话编号'}")
    for k, v in thread_id_map.items():
        print(f"{f"【{k}】":<6}{v}")

    while True:
        choice = input("输入序号选择，回车新建：").strip()
        if not choice:
            from datetime import datetime
            thread_id = 'chat_' + datetime.now().strftime("%Y%m%d-%H%M%S")
            print('新建编号：', thread_id)
            break
        if choice.isdigit() and int(choice) in thread_id_map:
            thread_id = thread_id_map[int(choice)]
            break
        print(f"输入无效，请输入 0~{len(thread_id_map) - 1} 的序号，或直接回车新建")
    return thread_id