# HAgent

基于 **LangGraph** 的本地 CLI 个人学习助手。它不是“问一句答一句”的聊天脚本，而是先对输入做结构化理解，再根据任务复杂度走 **ReAct** 或 **Plan-Execute** 两条执行路径；工具调用需要人工确认，长期记忆按“用户 / 项目”隔离持久化。

> 本文描述的是**当前代码实现**。`app/架构说明书.md` 记录的是早期设计目标，其中部分能力（独立 RAG agent、索引检索、记忆重要性排序等）尚未落地，差异见文末“已知限制”。

---

## 核心能力

| 能力 | 实现位置 | 说明 |
|---|---|---|
| 任务理解 | `app/agents/task_understanding.py` | 结构化输出 `intent / goal / complexity / uncertainty / done / mode / mode_reason` |
| 双执行模式 | `app/agents/react.py`、`app/agents/plan_execute.py` | 简单任务直接 ReAct；多步任务先规划、逐步执行、逐步检查 |
| 工具人工确认 | `app/nodes/tool_node.py` | 通过 LangGraph `interrupt` 暂停，用户输入 `1` 才真正执行 |
| 分层记忆 | `app/memory/` | 短期用 `SqliteSaver`，长期用 `SqliteStore`，按 namespace 隔离 |
| 任务状态纸条 | `app/memory/working_state.py` | 框架无关的 `WorkingState`，随 checkpointer 跨对话持久化 |
| 项目身份解析 | `app/infra/project_registry.py` | 按当前工作目录匹配最深项目根路径，用于隔离项目记忆 |
| 会话管理 | `app/handlers/session.py` | 列出已有 `thread_id`，支持续聊或新建 |
| 长结果分页 | `app/nodes/tool_node.py`、`app/tools/registry.py` | 超长工具输出落盘，消息里只保留开头，按需分页读取 |
| 调用追踪 | `app/handlers/tracer.py` | `BaseCallbackHandler` 统计 LLM 调用次数与耗时 |

---

## 快速开始

### 环境要求

- **Python 3.12+**：`app/handlers/session.py` 使用了 3.12 才支持的 f-string 嵌套写法，类型注解使用 `str | None`。
- **Windows / PowerShell**：`run_terminal` 工具固定调用 `PowerShell -NoProfile -Command`。
- 仓库当前没有 `requirements.txt` / `pyproject.toml`，依赖需手动安装。

### 1. 安装依赖

```powershell
pip install langchain-core langchain langchain-openai langgraph pydantic python-dotenv
```

如果你的 `langgraph` 版本把 SQLite 扩展拆成独立包，再安装对应的 `langgraph-checkpoint-sqlite` / `langgraph-store-sqlite`。

### 2. 配置模型

在项目根目录创建 `.env`（该文件已被 `.gitignore` 忽略）：

```dotenv
DEFAULT_MODEL_BASE_URL=https://你的接口地址/v1
DEFAULT_MODEL_NAME=你的模型名
DEFAULT_API_KEY=你的密钥
```

`build_llm()` 用这三个变量构造 `ChatOpenAI`，`temperature=0.0`，兼容 OpenAI 格式的服务即可。

### 3. 启动

```powershell
cd e:/HAgent
$env:PYTHONPATH = "e:/HAgent/app;e:/HAgent"
python .\main.py
```

设置 `PYTHONPATH` 是因为代码里同时存在 `from config import ...` 与 `from app.config import ...` 两种导入风格。数据库和工具结果使用相对路径，因此请保持工作目录为 `e:/HAgent`。

启动后流程：

1. 解析当前项目 ID（首次会自动注册默认项目）；
2. 选择已有对话编号，或直接回车新建 `chat_YYYYMMDD-HHMMSS`；
3. 输入问题，`q` 退出；
4. 若图停在工具确认处，会根据 `interrupt` 提示等待 `1` 确认或放弃。

---

## 架构

### 状态图

```mermaid
flowchart TD
    A[用户输入] --> U[task_understanding_node]
    U --> R[mode_router_node]
    R -->|done / control| Z([结束])
    R -->|memory| M[memory_node]
    R -->|react| RA[react_node]
    R -->|plan_execute| P[plan_node]

    RA -->|有 tool_calls| T[tool_node]
    RA -->|无 tool_calls| Z

    P --> E[execute_node]
    E -->|有 tool_calls| T
    E -->|无 tool_calls| C[check_node]
    C -->|未完成| E
    C -->|done| Z

    T -->|mode=react| RA
    T -->|mode=plan_execute| E

    M --> Z
```

仓库中的结构图见 `架构图.png`（其中任务理解的字段标注略旧）；完整节点与边以上图为准。

### 目录结构

```text
e:/HAgent/
├── main.py                     # CLI 入口、状态注入、轮后记忆整理
├── .gitignore
├── 架构图.png
└── app/
    ├── agents/                 # 任务理解 / 规划 / 执行 / 检查 / ReAct
    ├── core/                   # AgentState、图构建、路由
    ├── handlers/               # 会话选择、LLM 回调追踪
    ├── infra/                  # LLM 工厂、SQLite 存储、项目注册表
    ├── memory/                 # 长期记忆、WorkingState、短期压缩（未接入）
    ├── nodes/                  # 工具节点、记忆节点
    ├── tools/                  # 内置工具与注册表
    ├── data/                   # SQLite 数据库（*.db 被 gitignore）
    ├── config.py
    ├── utils.py
    └── 架构说明书.md
```

---

## 关键设计

### 1. 状态分层

`AgentState` 是 LangGraph 图的载体，`WorkingState` 是独立的业务状态模型，不依赖任何框架。

**`AgentState`（`app/core/state.py`）**

| 字段 | 类型 | 作用 |
|---|---|---|
| `messages` | `Annotated[list[AnyMessage], add_messages]` | 对话消息，增量追加 |
| `long_memory` | `str` | 每轮注入的长期记忆文本 |
| `thread_id` | `str` | 会话编号，也是短期记忆的隔离键 |
| `turn_count` | `int` | 用户轮次，由 checkpointer 持久化 |
| `project_id` | `str \| None` | 当前项目 ID |
| `working_state` | `dict \| None` | `WorkingState.model_dump()` |
| `task_understanding` | `dict \| None` | 本轮理解结果 |
| `mode` | `Literal['react','plan_execute'] \| None` | 工具节点回跳时判断应回到哪个执行节点 |

**`WorkingState`（`app/memory/working_state.py`）**

字段：`goal`、`status`（`idle / in_progress / blocked / done`）、`blocked_reason`、`completed`、`next_steps`、`key_results`、`updated_at`。

方法：`set_status()`、`complete_step()`、`set_next_steps()`、`set_result()`、`to_prompt()`。其中 `to_prompt()` 把状态格式化成文本块，注入任务理解、执行、检查和 ReAct 节点的 system prompt。

### 2. 路由优先级

`app/core/router.py` 的条件边顺序是：

1. `done == True` 或 `intent == 'control'` → 结束；
2. `intent == 'memory'` → `memory_node`，做显式记忆增改删；
3. `mode == 'plan_execute'` → `plan_node`；
4. 其他 → `react_node`。

### 3. 双执行模式

- **ReAct**：`react_node` 直接 `llm.invoke()`；出现 `tool_calls` 走 `tool_node`，执行完回到 `react_node`；没有工具调用就结束本轮。适合一步或两三步、信息明确的任务。
- **Plan-Execute**：`plan_node` 拆出 2~6 步写入 `next_steps`；`execute_node` 每次只执行 `next_steps[0]`；无工具调用时进入 `check_node` 判断整体是否完成，未完成则回到 `execute_node`。工具调用后由 `tool_node` 按 `state.mode` 回跳到 `execute_node`。

两个模式共用同一个 `tool_node`，因此工具确认、输出落盘等策略只需要维护一份。

### 4. 工具与安全

`app/tools/registry.py` 用 `@tool` 定义工具，并汇总为：

```python
tools = [read_tool_output, run_terminal, scan_files]
TOOLS = {t.name: t for t in tools}
```

| 工具 | 职责 |
|---|---|
| `scan_files(folder)` | 遍历 `.md` 文件，用 mtime 对比登记文件，返回新增/修改列表 |
| `run_terminal(...)` | 在 PowerShell 执行命令，返回 stdout/stderr/退出码 |
| `read_tool_output(file_name, offset, limit)` | 分页读取落盘的工具输出 |

安全约束：`run_terminal` 有危险命令黑名单；`read_tool_output` 拒绝带路径分隔符或 `..` 的文件名；所有工具在 `tool_node` 中都要经过 `interrupt` 人工确认。工具结果超过 4000 字符时写入 `database/ToolMessage/<thread_id>/<tool_call_id>.txt`，消息中只保留前 1500 字符。

### 5. 记忆系统

| | 短期记忆 | 长期记忆 |
|---|---|---|
| 存储 | `app/data/test.db` + `SqliteSaver` | `app/data/lang_memory.db` + `SqliteStore` |
| 隔离 | `thread_id` | namespace |
| 内容 | 对话原文流水账 | 从对话中提炼的稳定事实 |

长期记忆 namespace 由程序决定，模型只能选类别：

```text
('long_term', 'semantic', 'user')                    # 跨项目用户事实
('long_term', 'semantic', 'project', project_id)     # 当前项目事实
```

抽取流程（`extract_and_save`）：收集已有记忆 → `memory_extractor` 输出 `add / update / remove` 操作 → `save_memories` 先校验再写入。`add` 按 `content` 去重，`update` / `remove` 按 `old_text` 子串定位目标；未知 namespace 直接跳过。

触发方式：轮次达到 `MEMORY_INTERVAL`（默认 2）或近似 token 数达到 `token_limit`（配置值 10000）；显式记忆意图由图路由到 `memory_node` 单独处理。读取时每个 namespace 取 5 条拼入 prompt。

项目身份由 `ProjectRegistry.resolve()` 按当前工作目录做路径边界匹配，多条命中取 `root_path` 最深者；未命中则回退到该用户的默认项目。项目 ID 形如 `proj_<8位uuid>`。

### 6. 短期压缩（未接入）

`app/memory/compaction.py` 已实现冷却 / 熔断、`protected_head_size()`、`tail_start_index()`、`plan_window()` 等窗口规划逻辑，设计目标是“只在送模型前替换上下文，不改写 checkpointer 原文”。目前没有任何调用方，属于待接入模块。

---

## 配置参考

`.env`（项目根目录，勿提交）：

| 变量 | 用途 |
|---|---|
| `DEFAULT_MODEL_BASE_URL` | OpenAI 兼容接口的 base URL |
| `DEFAULT_MODEL_NAME` | 模型名 |
| `DEFAULT_API_KEY` | API Key |

`app/config.py`：

| 常量 | 默认值 | 用途 |
|---|---|---|
| `USER_ID` | `hgr` | 项目注册表和记忆的用户维度 |
| `NOTE_PATH` | `E:/笔记/` | `scan_files` 默认笔记目录 |
| `MEMORY_INTERVAL` | `2` | 长期记忆提取的轮次阈值 |
| `token_limit` | `10000` | 长期记忆提取的 token 阈值 |
| `INEFFECTIVE_LIMIT` / `COOLDOWN_SECONDS` | `2` / `600` | 压缩熔断与冷却 |
| `COMPACT_THRESHOLD` / `PROTEST_FIRST_N` | `10000` / `3` | 压缩触发阈值与开头保护条数 |
| `TAIL_TOKEN_BUDGET` / `KEEP_RECENT` | `2000` / `4` | 尾部保护预算与条数 |

---

## 扩展方式

- **加工具**：在 `app/tools/registry.py` 用 `@tool` 定义函数，加进 `tools` 列表，`TOOLS` 会自动建立名称索引；同时更新 `ReactAgent` 的 system prompt，告诉模型何时使用。
- **加节点**：在 `AgentState` 增加字段，`build_graph()` 里 `add_node()` 并接好普通边 / 条件边；需要长期 store 的节点可通过 `Runtime.store` 获取。
- **加记忆类别**：扩展 `build_namespaces()` 与 `save_memories()` 的 namespace 映射，并同步修改 `EXTRACT_PROMPT` 中的类别说明。

---

## 已知限制

当前实现与 `app/架构说明书.md` 的目标设计仍有差距，运行前请留意：

- `main.py` 轮后记忆整理分支使用了未导入的 `token_limit`，走到该分支会触发 `NameError`。
- `CheckAgent` 用 `PlanResult` 做结构化输出，却读取 `all_done` / `result`；同时调用了不存在的 `ws.complete_steps()`（实际方法为 `complete_step()`）。
- `load_registry()` / `save_registry()` 默认读写 `E:/HAgent/registry.json`，而仓库内登记文件位于 `app/registry.json`。
- 导入风格混用 `app.*` 与裸包名，必须按“快速开始”设置 `PYTHONPATH`；建议后续统一为同一风格。
- 短期压缩模块尚未接入调用链；长期记忆写入暂不保存 `importance` 字段，也没有数据库事务，应用阶段失败可能留下部分写入。
- 目前没有独立 RAG agent、索引检索或笔记分类工具；`scan_files` 只做 mtime 变更检测。
