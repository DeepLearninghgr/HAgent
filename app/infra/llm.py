#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/1 10:25
# @Author : hgr
# @File : llm.py
# @Software: PyCharm
"""
desc:

"""
import os

from dotenv import load_dotenv, find_dotenv
from langchain_openai import ChatOpenAI

_ = load_dotenv(dotenv_path=find_dotenv())

def build_llm():
    # 加载模型配置文件
    model_url: str | None = os.getenv('DEFAULT_MODEL_BASE_URL')
    model_name: str | None = os.getenv("DEFAULT_MODEL_NAME")
    model_api_key: str | None = os.getenv("DEFAULT_API_KEY")

    llm_client = ChatOpenAI(
        api_key=model_api_key,
        base_url=model_url,
        model=model_name,
        temperature=0.0
    )
    return llm_client

def build_summary_llm():
    # 加载模型配置文件
    model_url: str | None = os.getenv('SUMMARY_MODEL_BASE_URL') or os.getenv('DEFAULT_MODEL_BASE_URL')
    model_name: str | None = os.getenv('SUMMARY_MODEL_NAME') or os.getenv("DEFAULT_MODEL_NAME")
    model_api_key: str | None = os.getenv('SUMMARY_API_KEY') or os.getenv("DEFAULT_API_KEY")

    llm_client = ChatOpenAI(
        api_key=model_api_key,
        base_url=model_url,
        model=model_name,
        temperature=0.0
    )
    return llm_client