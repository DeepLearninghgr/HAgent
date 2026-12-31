#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/29 17:26
# @Author : hgr
# @File : config.py
# @Software: PyCharm
"""
desc:
    统一管理配置
"""
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# 获取项目根目录
BASE_DIR = Path(__file__).resolve().parent.parent.parent

class Settings(BaseSettings):
    """
    BaseSettings: 自动读取.env和系统环境变量，并将配置转换成对应的数据类型
    """
    # 项目基本配置
    APP_NAME: str = "HAgent"
    APP_VERSION: str = "0.1.0"
    DEBUG: bool = True

    # 日志配置
    LOG_LEVEL: str = "INFO"

    # 配置文件
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore"
    )
    # 大模型配置
    LLM_API_KEY: str | None = None
    LLM_BASE_URL: str | None = None
    LLM_MODEL: str = "deepseek-chat"
    LLM_TEMPERATURE: float = 0.7
    LLM_MAX_TOKENS: int = 4096
    LLM_TIMEOUT: int = 60

    # PostgreSQL 配置
    DB_HOST: str = "127.0.0.1"
    DB_PORT: int = 5432
    DB_USER: str = 'hagent'
    DB_PASSWORD: str
    DB_NAME: str = "hagent"


# 创建全局配置对象
settings = Settings()