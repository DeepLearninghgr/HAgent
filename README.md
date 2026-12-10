# HAgent

基于 **LangGraph** 的本地 CLI 个人学习助手。先对输入做结构化理解，再根据任务复杂度走 **ReAct** 或 **Plan-Execute** 两条执行路径；工具调用需要人工确认，长期记忆按“用户 / 项目”隔离持久化，每次用户输入都会生成一条可通过 Jaeger 查询的 OpenTelemetry 链路。

---

## 核心能力

| 能力 | 实现位置 | 说明 |
|---|---|---|
| 任务理解 | `app/agents/task_understanding.py` | 结构化输出 `intent / goal / complexity / uncertainty / done / mode / mode_reason` |
| 双执行模式 | `app/agents/react.py`、`app/agents/plan_execute.py` | 简单任务直接 ReAct；多步任务先规划、逐步执行、逐步检查 |
| 工具人工确认 | `app/nodes/tool_node.py` | 通过 LangGraph `interrupt` 暂停，用户输入 `1` 才真正执行 |
| 分层记忆 | `app/memory/` | 长期记忆用 `SqliteStore` 按 namespace 隔离；对话原文由 `SqliteSaver` 持久化 |
| 短期记忆压缩 | `app/memory/compaction.py` | 六条机制完整的压缩单元：防抖触发、窗口规划、工具对边界安全、摘要校验与兜底、回灌降级声明、角色放置；只替换送入模型的视图，不改 checkpointer 原文 |
| 任务状态纸条 | `app/memory/working_state.py` | 框架无关的 `WorkingState`，随 checkpointer 跨对话持久化 |
| 项目身份解析 | `app/infra/project_registry.py` | 按当前工作目录匹配最深项目根路径，用于隔离项目记忆 |
| 会话管理 | `app/handlers/session.py` | 列出已有 `thread_id`，支持续聊或新建 |
| 长结果分页 | `app/nodes/tool_node.py`、`app/tools/registry.py` | 超长工具输出落盘，消息里只保留开头，按需分页读取 |
| 调用统计 | `app/handlers/tracer.py` | `BaseCallbackHandler` 统计 LLM 调用次数与耗时 |
| 链路追踪（OTLP） | `app/infra/telemetry.py` | OpenTelemetry span：每轮用户输入一条 trace，节点 / LLM / 工具 / 压缩均有埋点，经 gRPC 导出到 Jaeger |

---

## 快速开始

### 环境要求

- **Python 3.12+**
- **Windows / PowerShell**
- 可选：WSL 中的 Docker（用于启动 Jaeger 查看链路）

### 1. 安装依赖

```powershell
pip install langchain-core langchain langchain-openai langgraph pydantic python-dotenv
pip install opentelemetry-api opentelemetry-sdk opentelemetry-exporter-otlp-proto-grpc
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

短期压缩需要一个独立的摘要模型工厂 `build_summary_llm()`：它优先读 `SUMMARY_MODEL_BASE_URL` / `SUMMARY_MODEL_NAME` / `SUMMARY_API_KEY`，任一未配则回退到对应的 `DEFAULT_*`。所以**不额外配置也能跑**（摘要复用主模型），只是用一个干净的模型实例，不带工具绑定或结构化输出绑定。想让摘要更便宜/更快，单独配 `SUMMARY_MODEL_NAME` 即可。

### 3.（可选）启动 Jaeger 查看链路

不启动 Jaeger 不影响 agent 运行——span 会进入批处理队列，导出失败被吞掉（fail-open）。想查看链路时，在 WSL 中执行：

```bash
docker run -d --name hagent-jaeger -p 4317:4317 -p 16686:16686 jaegertracing/all-in-one:latest
```

- `4317`：OTLP/gRPC 接收端口；
- `16686`：Jaeger 查询 UI。

浏览器打开 `http://localhost:16686`，Service 选择 `hagent` 即可查看。遥测端点默认 `localhost:4317`，可用环境变量 `OTEL_EXPORTER_OTLP_ENDPOINT` 覆盖（gRPC 格式是 `host:port`，不带 `http://`）。

### 4. 启动

```powershell
cd e:/HAgent
$env:PYTHONPATH = "e:/HAgent/app;e:/HAgent"
python .\main.py
```

设置 `PYTHONPATH` 是因为代码里同时存在 `from config import ...` 与 `from app.config import ...` 两种导入风格。数据库和工具结果使用相对路径，因此请保持工作目录为 `e:/HAgent`。

启动后流程：

1. `setup_telemetry()` 初始化 OTel（幂等，全局仅一次）；
2. 解析当前项目 ID（首次会自动注册默认项目）；
3. 选择已有对话编号，或直接回车新建 `chat_YYYYMMDD-HHMMSS`；
4. 输入问题，`q` 退出；
5. 若图停在工具确认处，会根据 `interrupt` 提示等待 `1` 确认或放弃。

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
├── main.py                     # CLI 入口、状态注入、轮后记忆整理、根 span
├── .gitignore
├── 架构图.png
└── app/
    ├── agents/                 # 任务理解 / 规划 / 执行 / 检查 / ReAct
    ├── core/                   # AgentState、图构建、路由
    ├── handlers/               # 会话选择、LLM 回调追踪
    ├── infra/                  # LLM 工厂、SQLite 存储、项目注册表、OTel 基础设施
    ├── memory/                 # 长期记忆、WorkingState、短期压缩单元
    ├── nodes/                  # 工具节点、记忆节点
    ├── tools/                  # 内置工具与注册表
    ├── data/                   # SQLite 数据库（*.db 被 gitignore）
    ├── config.py
    └── utils.py
```

---

## 关键设计

### 1. 状态分层

`AgentState` 是 LangGraph 图的载体，`WorkingState` 和 `ShortTermMemory` 是独立的业务数据模型，都不依赖图框架。

**`AgentState`（`app/core/state.py`）**

| 字段 | 类型 | 作用 |
|---|---|---|
| `messages` | `Annotated[list[AnyMessage], add_messages]` | 对话消息，增量追加 |
| `long_memory` | `str` | 每轮注入的长期记忆文本 |
| `thread_id` | `str` | 会话编号，也是短期记忆的隔离键 |
| `turn_count` | `int` | 用户轮次，由 checkpointer 持久化 |
| `project_id` | `str \| None` | 当前项目 ID |
| `working_state` | `dict \| None` | `WorkingState.model_dump()` |
| `short_memory` | `dict \| None` | `ShortTermMemory.model_dump()`，压缩状态随 checkpointer 持久化 |
| `task_understanding` | `dict \| None` | 本轮理解结果 |
| `mode` | `Literal['react','plan_execute'] \| None` | 工具节点回跳时判断应回到哪个执行节点 |

**`WorkingState`（`app/memory/working_state.py`）**

字段：`goal`、`status`（`idle / in_progress / blocked / done`）、`blocked_reason`、`completed`、`next_steps`、`key_results`、`updated_at`。

方法：`set_status()`、`complete_step()`、`set_next_steps()`、`set_result()`、`to_prompt()`。其中 `to_prompt()` 把状态格式化成文本块，注入任务理解、执行、检查和 ReAct 节点的 system prompt。

**`ShortTermMemory`（`app/memory/compaction.py`）**

字段：`failure_until`（冷却截止时间戳）、`ineffective_count`（连续无效压缩次数）、`compression_count`（累计成功压缩次数）。

冷却、熔断、头部保护衰减都依赖它。它随 `AgentState.short_memory` 被 checkpointer 持久化，跨重启保留。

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

| | 短期记忆（原文） | 短期压缩 | 长期记忆 |
|---|---|---|---|
| 存储 | `app/data/test.db` + `SqliteSaver` | `ShortTermMemory` + checkpointer | `app/data/lang_memory.db` + `SqliteStore` |
| 隔离 | `thread_id` | `thread_id` | namespace |
| 内容 | 对话原文流水账 | 压缩状态（冷却/熔断/次数） | 从对话中提炼的稳定事实 |

长期记忆 namespace 由程序决定，模型只能选类别：

```text
('long_term', 'semantic', 'user')                    # 跨项目用户事实
('long_term', 'semantic', 'project', project_id)     # 当前项目事实
```

抽取流程（`extract_and_save`）：收集已有记忆 → `memory_extractor` 输出 `add / update / remove` 操作 → `save_memories` 先校验再写入。`add` 按 `content` 去重，`update` / `remove` 按 `old_text` 子串定位目标；未知 namespace 直接跳过。

触发方式：轮次达到 `MEMORY_INTERVAL`（默认 2）或近似 token 数达到 `token_limit`（配置值 10000）；显式记忆意图由图路由到 `memory_node` 单独处理。读取时每个 namespace 取 5 条拼入 prompt。

项目身份由 `ProjectRegistry.resolve()` 按当前工作目录做路径边界匹配，多条命中取 `root_path` 最深者；未命中则回退到该用户的默认项目。项目 ID 形如 `proj_<8位uuid>`。

### 6. 短期压缩单元

`app/memory/compaction.py` 实现了一个完整的上下文压缩单元。核心原则：**只在送模型前替换消息视图，不改写 checkpointer 里的原文**。参考 hermes 的运行时压缩设计，包含六条机制：

| 机制 | 关键函数 | 作用 |
|---|---|---|
| 1. 触发控制 | `should_compact`、`ShortTermMemory` | token 阈值 + 失败冷却 + 连续无效熔断（防抖，避免反复烧摘要调用） |
| 2. 窗口规划 | `plan_window`、`protected_head_size`、`tail_start_index` | 保护 head（system + 首次保护，压缩后衰减）与按 token 预算的尾部，只压中间 |
| 3. 边界安全 | `align_forward`、`align_backward`、`sanitize_tool_pairs` | 切点不落在工具组中间；工具调用与结果要么整组保留、要么整组压缩；清洗孤儿 tool 调用/结果 |
| 4. 摘要生成 | `generate_summary`、`validate_summary`、`fallback_summary` | system 放指令、user 放素材（防注入）；空内容/拒答/`finish_reason=length` 一律拒绝落盘；失败走冷却与本地确定性兜底 |
| 5. 回灌语义 | `wrap_summary` | 摘要包一层声明：仅作背景、只响应最新用户消息、不复活旧任务、长期记忆优先、工具照常用 |
| 6. 协议兼容 | `summary_role`、`place_summary` | 决定摘要用 `HumanMessage` 还是 `AIMessage`，保证角色交替与首条可见消息规则 |

附加机制：`prune_old_tool_results` 把老的工具结果整条压成占位符（原文已在 `tool_node` 落盘），用于解决"单条已裁短、但条数累积仍撑爆上下文"的问题——这是压缩无效时真正减少 token 的兜底手段。

统一入口是 `build_view(state)`：从 `AgentState.short_memory` 还原状态、调 `apply_compaction` 拿压缩视图、把更新后的状态 dict 带回。五个 LLM 节点在 `llm.invoke()` 前统一调用它，因此原文始终保留在 state 里，只有送进模型的那份是压缩视图。

摘要模型由 `build_summary_llm()` 提供（见"配置模型"），冷却/熔断状态由 `ShortTermMemory` 承载并随 checkpointer 持久化。

### 7. 链路追踪（OTLP）

`app/infra/telemetry.py` 把 OpenTelemetry 作为基础设施接入。`main.py` 启动时调用 `setup_telemetry()`（幂等），建 `TracerProvider` + `BatchSpanProcessor` + gRPC `OTLPSpanExporter`，服务名 `hagent`，端点默认 `localhost:4317`。

**一次用户输入 = 一条 trace**：

- `main.py` 每轮调 `start_turn_span()` 建根 span `user_turn.N`，把它的 context 存进 `ContextVar`；stream 结束后 `end_turn_span()` 关闭并 reset，避免跨轮串扰。
- 各节点用 `child_span()` 建子 span，自动以当前轮次根 span 为父；LangGraph 节点执行时 `ContextVar` 可见，父子关系成立。

**span 上记录的信息**：

| 埋点 | span 名 | 关键属性 |
|---|---|---|
| 用户输入 | `user_turn.N` | `thread_id`、`turn_count`、`user_input`（截断） |
| 五个 LLM 节点 | `node.task_understanding` / `node.react` / `node.plan` / `node.execute` / `node.check` | `llm.duration_s`、`llm.approx_input_tokens`、`llm.output_chars`、`llm.finish_reason`、`llm.slow_hint`，以及各节点业务字段（intent / mode / 步骤数等） |
| 工具调用 | `tool.<name>` | `tool_name`、`tool_call_id`、`args`（截断）、`tool.duration_s`、`tool.result_chars`、是否落盘 |
| 记忆压缩 | 压缩 span | `trigger_reason`、`window_start/end/size`、`before_tokens`、`after_tokens`、`tokens_saved`、`summary_source`（llm / fallback）、`result`（effective / ineffective） |
| 异常 | 任意 span | `span_error()` 写 `status=ERROR` 并 `record_exception` |

`llm.duration_s` 与 `llm.approx_input_tokens` 分开记录，用于回答"LLM 为什么慢"：输入 token 大但耗时短偏向上下文问题，输入小但耗时长偏向模型响应问题。`llm.slow_hint` 给出一个自动归因标签（阈值在 `record_llm_call` 中，可按实际模型调整）。

导出失败不会中断 agent（fail-open）；`atexit` 注册 `force_flush`，退出时冲刷未导出的 span。

---

## 配置参考

`.env`（项目根目录，勿提交）：

| 变量 | 用途 |
|---|---|
| `DEFAULT_MODEL_BASE_URL` | OpenAI 兼容接口的 base URL |
| `DEFAULT_MODEL_NAME` | 模型名 |
| `DEFAULT_API_KEY` | API Key |
| `SUMMARY_MODEL_BASE_URL` | 摘要模型 base URL，可选；未配回退 `DEFAULT_*` |
| `SUMMARY_MODEL_NAME` | 摘要模型名，可选；未配回退 `DEFAULT_*` |
| `SUMMARY_API_KEY` | 摘要模型 Key，可选；未配回退 `DEFAULT_*` |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | OTLP/gRPC 端点，默认 `localhost:4317` |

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

- **加工具**：在 `app/tools/registry.py` 用 `@tool` 定义函数，加进 `tools` 列表，`TOOLS` 会自动建立名称索引；同时更新 `ReactAgent` 的 system prompt，告诉模型何时使用。工具 span 在 `tool_node` 自动生成，无需额外埋点。
- **加节点**：在 `AgentState` 增加字段，`build_graph()` 里 `add_node()` 并接好普通边 / 条件边；需要长期 store 的节点可通过 `Runtime.store` 获取。链路埋点参照现有节点：用 `child_span()` 包住 `llm.invoke()`，前后夹 `time.time()` 并调 `record_llm_call()`。
- **加记忆类别**：扩展 `build_namespaces()` 与 `save_memories()` 的 namespace 映射，并同步修改 `EXTRACT_PROMPT` 中的类别说明。
- **换链路后端**：`setup_telemetry()` 里替换 exporter 即可（例如改成 OTLP/HTTP 或其他 collector）；业务埋点不用动。
