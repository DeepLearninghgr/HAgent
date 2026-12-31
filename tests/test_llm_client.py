#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/31 15:00
# @Author : hgr
# @File : test_llm_client.py
# @Software: PyCharm
"""
desc:
    
"""
import asyncio

from app.llm.client import LLMClient


async def main():
    llm = LLMClient()

    try:
        response = await llm.chat(
            messages=[
                {
                    "role": "system",
                    "content": "你是一个简洁的 AI 助手。",
                },
                {
                    "role": "user",
                    "content": "请只回复：HAgent 模型连接成功",
                },
            ]
        )

        print("模型调用成功")
        print("模型名称:", response.model)
        print("模型回复:", response.content)
        print("输入 Token:", response.prompt_tokens)
        print("输出 Token:", response.completion_tokens)
        print("总 Token:", response.total_tokens)

    finally:
        await llm.close()


if __name__ == "__main__":
    asyncio.run(main())