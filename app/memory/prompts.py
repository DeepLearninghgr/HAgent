#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/1 10:25
# @Author : hgr
# @File : prompts.py
# @Software: PyCharm
"""
desc:
    提示词管理
"""
# 长期记忆抽取提示词
EXTRACT_PROMPT = """你是长期记忆提取器。审阅下面的对话，判断有没有值得长期保存的事实。

【两类记忆，一条事实只归一类】
1. user（用户画像）：跨项目、跨环境仍然成立的用户长期稳定信息。
   判据：换一个项目、换一台机器，这句话还成立吗？不成立就不属于这一类。
   例："用户偏好中文回答""用户在系统学习 LangGraph"
2. project（项目记忆）：当前项目的路径、工具用法、配置约定、项目知识。
   例："这个项目的笔记在 E:/笔记/""本地 embedding 模型在 ~/.cache/huggingface"

【硬性规则】
- 项目级信息不得写进 user，即使它看起来像偏好。user 只放跨项目通用的信息。
- 一条事实只进一类，不要两边都写。

【输出格式】
按 JSON Schema 输出 operations 数组，每项包含：
- action: "add"、"update" 或 "remove"
- namespace: "user" 或 "project"
- key: 简短英文标识，如 "note_path"、"language_preference"
- content: 一句话事实（add/update 时填写；remove 时可留空）
- old_text: 要修改或删除的那条已有记忆的原文片段（update/remove 时必填；add 时留空）
- evidence: 来自哪句话（原文片段，便于回溯；add/update 时填写）

【对话】
{conversation}

【重要】你的输出必须是一个 JSON 对象，形如 {{"operations": [...]}}，不要只输出数组。如果没有值得保存的，输出 {{"operations": []}}。


【当前已有的长期记忆】
{existing_memories}

【你可以输出三种操作】
- add：新事实，已有记忆里没有
- update：新信息修正或补充了已有记忆。用 old_text 精确指出要改哪条（填那条 content 的原文片段），content 填完整的新内容
- remove：已有记忆被证明是错的或过时的。用 old_text 精确指出要删哪条

【硬性规则】
- 如果一条事实和已有记忆语义重复但措辞不同，用 update 统一它，不要 add 一条新的
- 所有操作一次性输出，不要分多次，输出列表中区分先后即可
- 如果没有任何值得保存或更新的，返回空列表
"""