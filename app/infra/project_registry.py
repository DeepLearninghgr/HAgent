#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/2 17:58
# @Author : hgr
# @File : project_registry.py
# @Software: PyCharm
"""
desc:
    项目注册表：建表 + 按当前工作目录解析项目身份
"""
import os
import sqlite3
import uuid


def _norm(p:str) -> str:
    """统一斜杠、去掉尾斜杠、小写化（windows 路径不区分大小写）"""
    return p.replace('\\', '/').rstrip('/').lower()

def _within(cwd: str, root:str) -> bool:
    """路径边界匹配：cwd 等于 root 或者在 root 之下"""
    c, r = _norm(cwd), _norm(root)
    return c ==r or c.startswith(r + '/')


class ProjectRegistry:
    def __init__(self, conn:sqlite3.Connection, user_id:str):
        self.conn = conn
        self.user_id = user_id
        self._init_table()  # 实例化时建表，不会手动建表

    def _init_table(self):
        """建立项目注册表（IF NOT EXISTS），每次启动调用"""
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS projects (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                name TEXT NOT NULL,
                root_path TEXT NOT NULL,
                is_default INTEGER DEFAULT 0,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        self.conn.execute("""
                          CREATE UNIQUE INDEX IF NOT EXISTS idx_project_default
                              ON projects(user_id) WHERE is_default = 1
                          """)
        self.conn.commit()

    def resolve(self, cwd: str | None = None) -> str | None:
        """按照当前工作目录解析项目身份；返回None表示纯聊天，无项目"""
        cwd = cwd or os.getcwd()

        # 1. 所有root_path 命中当前目录的记录
        rows = self.conn.execute(
            "SELECT id, root_path FROM projects WHERE user_id = ?", (self.user_id,)
        ).fetchall()
        matches = [(pid, root) for pid, root in rows if _within(cwd, root)]
        if matches:
            # 2) 多条命中时，取 root_path 最深（规范化后最长）的那个
            best_id, _ = max(matches, key=lambda x: len(_norm(x[1])))
            return best_id

        # 3) 没命中，找该用户的默认项目（部分唯一索引保证最多一条）
        row = self.conn.execute(
            "SELECT id FROM projects WHERE user_id = ? AND is_default = 1", (self.user_id,)
        ).fetchone()
        return row[0] if row else None

    def registry(self, root_path:str | None = None, is_default:int=0) -> str:
        root = _norm(root_path or os.getcwd())
        name = os.path.basename(root) or root

        row = self.conn.execute(
            "SELECT id FROM projects WHERE user_id = ? AND root_path = ?",
            (self.user_id, root)
        ).fetchone()

        if row:
            return row[0]

        project_id = 'proj_' + uuid.uuid4().hex[:8]
        self.conn.execute(
            "INSERT INTO projects (id, user_id, name, root_path, is_default) VALUES (?,?,?,?,?)",
            (project_id, self.user_id, name, root, is_default),
        )

        self.conn.commit()
        return project_id