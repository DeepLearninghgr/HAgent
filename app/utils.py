#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/11/27 15:27
# @Author : hgr
# @File : utils.py
# @Software: PyCharm
"""
desc:
    工具包
"""
import sqlite3
from sqlite3 import Connection


def list_threads_sqlite3(conn: Connection) -> list:
    """
    列举出当前sqlit数据库中的所有的现存thread_id
    :param conn: sqlite3.Connection
    :return: 返回数据库中的所有thread_id列表
    """
    sql_res = conn.execute("SELECT DISTINCT thread_id FROM checkpoints")
    thread_ids = [t[0] for t in sql_res.fetchall()]

    return {k:v for k, v in enumerate(thread_ids)}
