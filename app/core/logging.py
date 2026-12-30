#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/29 17:26
# @Author : hgr
# @File : logging.py
# @Software: PyCharm
"""
desc:
    统一管理日志
"""

import logging
import sys
from app.core.config import settings

def setup_logging():
    """
    初始化项目统一日志配置
    :return:
    """

    logging.basicConfig(
        level=settings.LOG_LEVEL.upper(),
        format=(
            "%(asctime)s | "
            "%(levelname)s | "
            "%(name)s | "
            "%(message)s"
        ),
        handlers=[
            logging.StreamHandler(sys.stdout),
        ],
        force=True
    )

def get_logger(name: str):
    """
    获取指定模块的 Logger
    :return:
    """

    return logging.getLogger(name)