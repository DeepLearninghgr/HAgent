#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/1 10:49
# @Author : hgr
# @File : storage.py
# @Software: PyCharm
"""
desc:
    连接数据库的基础设施
"""

import sqlite3

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.store.sqlite import SqliteStore

def create_stores():
    short_conn = sqlite3.connect('app/data/test.db', check_same_thread=False)
    long_conn = sqlite3.connect('app/data/lang_memory.db', check_same_thread=False, isolation_level=None)
    short_saver = SqliteSaver(short_conn)
    long_saver = SqliteStore(long_conn)
    return short_saver, long_saver, short_conn, long_conn