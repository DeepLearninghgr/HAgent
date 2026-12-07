#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/11/25 14:08
# @Author : hgr
# @File : config.py
# @Software: PyCharm
"""
desc:
    配置文件信息
"""

# 意图分类类别
INTENTION_CLASSES = ["organize", "consult", 'other', 'memory']

# 笔记文件路径
NOTE_PATH = 'E:/笔记/'

# 规则抽取时的对话轮次
MEMORY_INTERVAL = 2

token_limit = 10000

# 当前用户标识
USER_ID = 'hgr'


# ==========================================================短期记忆压缩参数==============================================
INEFFECTIVE_LIMIT = 2  # 连续 2 次压缩没效果就熔断
COOLDOWN_SECONDS = 600  # 摘要失败后冷却十分钟  等待临时故障恢复
COMPACT_THRESHOLD = 10000  # 进行上下文压缩的token阈值
PROTEST_FIRST_N = 3  # 首次压缩前，额外保护开头的三条
TAIL_TOKEN_BUDGET = 2000  # 尾部原样保留的token预算
KEEP_RECENT = 4  # 保留尾部的条数





