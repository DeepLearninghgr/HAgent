#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/11/30 10:55
# @Author : hgr
# @File : registry.py
# @Software: PyCharm
"""
desc:
    命令行工具
"""
import json
import os.path
import subprocess

from langchain_core.runnables import RunnableConfig
from langchain_core.tools import tool

from app.config import NOTE_PATH

@tool(description="读取当前对话的工具执行结果。只传文件名称，不要传入完整文件路径。"
                  "当工具结果提示【已保存】且需要查看具体细节时使用。offset是起始行，limit是读取行数")
def read_tool_output(file_name:str, cfg:RunnableConfig, offset:int=0, limit:int=200) -> str:
    thread_id = cfg.get("configurable", {}).get("thread_id", "")
    if not thread_id or ".." in file_name or "/" in file_name or "\\" in file_name:
        return "拒绝：file_name 只能是文件名，不能含路径"
    path = os.path.join("database", "ToolMessage", thread_id, file_name)
    if not os.path.isfile(path):
        return f"文件不存在：{file_name}"
    with open(path, encoding="utf-8") as f:
        lines = f.readlines()

    chunk = lines[offset: offset + limit]
    return "".join(chunk) + f"\n[第 {offset}~{offset + len(chunk)} 行，共 {len(lines)} 行]"

@tool(description="在本机 PowerShell 中执行命令并返回结果。"
                  "允许：查询文件/目录、查看系统信息、运行 Python 脚本、git 查询。"
                  "禁止：删除文件、格式化磁盘、修改系统设置、安装软件、关闭进程。"
                  "任何命令都需要用户确认后才会执行。")
def run_terminal(command: str, workdir:str = None, timeout:int = 30, is_truncated:bool = False) -> str:

    # thread_id = cfg.get("configurable", {}).get("thread_id", "unknown")
    # 安全检查
    blocked = ['Format-Volume', 'Remove-Item', 'rd /s', 'del /f', 'shutdown',
               'Stop-Process', 'diskpart', 'Remove-Partition']

    for b in blocked:
        if b.lower() in command.lower():
            return f"拒绝执行：命令包含禁止操作：`{b}`"

    # workdir进行校验，如果传递
    if workdir and not os.path.isdir(workdir):
        return f"拒绝执行，工作目录不存在：`{workdir}`"

    # 执行命令
    try:
        result = subprocess.run(
            ['PowerShell', '-NoProfile', '-Command', command],
            capture_output=True,  # 同时捕获stdout和stderr
            text=True,  # 返回字符串而不是字节
            encoding='utf-8',  # 以utf-8进行解码
            errors='replace',  # 遇到无法解码的字符用 ? 替代，不崩
            cwd=workdir,  # 指定工作目录
            timeout=timeout  # 超时抛出TimeoutExpired，捕获后返回友好信息
        )
    except subprocess.TimeoutExpired:
        return f"执行超时，（超过{timeout}秒）"
    except Exception as e:
        return f"执行失败：{e}"

    # 加入错误码，如有
    output = result.stdout.strip()
    if result.stderr:
        output += f"\n【错误输出】\n{result.stderr}"
    if result.returncode != 0:
        output += f"\n【退出码】:{result.returncode}\n"

    # 输出截断
    result = output if output.strip() else "命令执行成功，无输出"
    if len(result) > 10000:
        result = result[:5000] + "\n...【已截断，若要展示完整内容，请设置is_truncated=False】..\n" + result[-5000:] if is_truncated else result
    return result

@tool(description=f"扫描目标路径的的笔记文件，找出新增和修改过的笔记，笔记路径为{NOTE_PATH}，"
                  f"若返回内容为空，说明此次整理距离上次没有新增或者修改笔记，不需要进行重复整理")
def scan_files(folder: str):
    """
    判断是否有新增和修改的笔记文件，有则返回对应的文件路径，没有则返回为空列表
    :param folder: 笔记文件路径
    :return:返回新增和修改的笔记文件路径
    """
    print(f"传入参数为{folder}")
    current = {}
    for root, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for f in files:
            if f.endswith('.md'):  # 只针对.md文档进行处理
                p = os.path.join(root, f)
                current[p] = os.path.getmtime(p)

    old = load_registry()
    added = [p for p in current if p not in old]
    changed = [p for p in current if p in old and current[p] != old[p]]

    save_registry(current)  # 将结果保存到json文件中
    # print(f"返回内容为:新增：{added}\n修改：{changed}")
    return f"新增：{added}\n修改：{changed}"

def load_registry(path='E:/HAgent/registry.json'):
    if not os.path.exists(path):
        return {}
    with open(path, 'r', encoding='utf-8') as f:
        content = f.read().strip()

    if not content:
        return {}
    return json.loads(content)

def save_registry(content, path='E:/HAgent/registry.json'):
    with open(path, 'w', encoding='utf-8') as f:
        f.write(json.dumps(content, ensure_ascii=False, indent=4))

tools = [read_tool_output, run_terminal, scan_files]
TOOLS = {t.name:t for t in tools}  # 这是个字典索引的方法