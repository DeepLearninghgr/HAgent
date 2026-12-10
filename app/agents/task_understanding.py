#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time : 2026/12/1 10:23
# @Author : hgr
# @File : task_understanding.py
# @Software: PyCharm
"""
desc:
    任务理解节点：识别意图、抽取目标、评估复杂度和不确定性
"""
import time

from langchain_core.messages import SystemMessage

from app.agents.base import BaseAgent, TaskUnderstanding
from core.state import AgentState
from infra.llm import build_llm
from infra.telemetry import child_span, span_error, record_llm_call
from memory.compaction import build_view
from memory.working_state import WorkingState


class TaskUnderstandingAgent(BaseAgent):
    def __init__(self):
        super().__init__()
        self.system_prompt =  """你是一个任务理解器。请只输出 JSON，包含七个字段：intent、goal、complexity、uncertainty、done、mode、mode_reason。

intent 从这四类中选一个：
- task：用户要办成一件事，会调用工具或让文件、环境发生变化
- query：用户只要一个答案、解释或聊天，不需要真正去办一件事
- memory：用户明确要求记住、忘掉或查询之前说过的内容
- control：用户要结束、暂停、取消或切换当前任务

goal：用一句话写出用户这次真正想达成的目标。
complexity：
- low：一步就能完成，不需要工具
- medium：两三步，或一个工具调用
- high：需要多步拆解、多个工具配合
uncertainty：
- low：信息齐全，做法明确
- medium：缺一部分信息，但方向清楚
- high：信息很少，需要先探索才知道怎么做
done：只有用户明确表示“结束了、不用继续、换一件事”时才为 true，否则为 false。
最后决定执行模式，只能从 react / plan_execute 中选一个：

- react：想到哪做到哪，直接调用工具、拿到结果就继续回答。好处是快、步骤少；坏处是任务一多容易漏步骤，没有进度记录。适合：一步或两三步能完成、信息明确、不需要拆解的任务。
- plan_execute：先把目标拆成 next_steps，逐步执行并记录 completed 和 key_results，最后检查。好处是多步任务不丢细节、可追溯；坏处是慢一些、简单任务显得啰嗦。适合：多步骤、多工具、目标模糊或需要先探索的任务。

先判断 complexity 和 uncertainty，再结合上面的优劣选 mode，并用 mode_reason 一句话说明理由。
"""
        self.llm = build_llm().with_structured_output(TaskUnderstanding, method='json_mode')

    def run(self, state: AgentState):
        # 从dict还原出WorkingState，再转成能注入的prompt的文本
        ws = WorkingState(**(state.get('working_state') or {}))
        ws_prompt = ws.to_prompt()

        # ==================================agent记忆模块=====================================================
        memory_block = f"\n\n【长期记忆】\n{state.get('long_memory', '')}" if state.get('long_memory') else ""
        working_block = f"\n\n{ws_prompt}" if ws_prompt else ""
        view, stm_dict = build_view(state)
        input = [SystemMessage(content=self.system_prompt + memory_block + working_block)] + view
        # ===================================================================================================

        with child_span(
            'node.task_understanding',
            node='task_understanding',
            intend_pending=True
        ) as span:
            try:
                started = time.time()
                res = self.llm.invoke(input)
                record_llm_call(span, input, res, started)
                span.set_attribute("intent", res.intent)
                span.set_attribute("mode", res.mode)
                span.set_attribute('goal', res.goal)
            except Exception as e:
                span_error(span, e)
                raise

        # 更新状态纸条
        if res.goal:
            ws.goal = res.goal
        if res.done:
            ws.set_status('done')
        elif res.intent == 'task' and ws.status in ('idle', 'done'):
            ws.set_status('in_progress')

        print(f"【任务理解】{res.intent} / {res.goal} / 复杂度{res.complexity}  /不确定性 {res.uncertainty}")
        print(f"【模式选择】{res.mode} / {res.mode_reason}")

        return {
            'task_understanding': res.model_dump(),
            'working_state': ws.model_dump(),
            "short_memory": stm_dict
        }
