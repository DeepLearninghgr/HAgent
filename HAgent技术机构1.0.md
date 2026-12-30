

**版本：V1.2**

**文档定位：生产级技术架构设计方案**

---

# 第一章 项目背景与设计目标

## 1.1 项目背景

华北院智能体平台面向电力设计及相关业务场景，为用户提供统一的智能体应用入口。

平台不采用每个业务场景独立建设一套 Agent 系统的方式，而是建设统一的 Agent 运行底座，在底座之上承载不同业务 Agent。

平台预设四类业务方向：

1. 辅助报告生成。
    
2. 电力设计规范查询。
    
3. 业务数据比对。
    
4. 日常其他工作。
    

用户可以在同一个 Session 中处理不同任务，也可以在同一个项目的不同 Session 之间共享项目背景、历史结论和业务产物。

例如：

- 用户先要求比对两个项目文件。
    
- 随后要求根据比对结果生成报告。
    
- 之后又返回原来的数据比对任务，继续处理某项差异。
    

平台需要能够识别不同任务之间的关系，准确传递业务数据，并保证不同任务之间的上下文和执行环境相互隔离。

## 1.2 核心设计目标

|设计目标|具体要求|
|---|---|
|统一运行底座|统一管理模型调用、工具调用、执行预算、异常处理和日志|
|多任务管理|一个 Session 支持多个独立 Task|
|跨任务协作|通过结构化 Artifact 实现任务之间的数据传递|
|分层记忆|支持用户、项目、Session 多层记忆|
|上下文管理|按需检索历史信息，不一次性加载全部对话|
|执行隔离|文件处理、代码执行和复杂数据分析使用独立 Sandbox|
|权限安全|实现用户、租户、项目、Session、Task 和资源级权限控制|
|可靠执行|支持幂等、检查点、失败恢复、任务取消|
|数据一致性|保证 Task、Memory、Artifact 和文件版本一致|
|可观测性|能够追踪 Agent 完整执行链路|
|可评测性|建立自动化测试和业务效果评测机制|
|可扩展性|支持新增业务 Agent、工具和模型供应商|

## 1.3 核心设计原则

**原则一：确定性逻辑由后端负责。**

权限校验、任务状态、文件版本、业务计算、审批、幂等控制等必须由后端确定性代码执行，不交给 LLM 判断。

**原则二：Agent 负责语义理解和自主执行。**

Agent 负责理解用户需求、制定执行计划、选择工具、处理工具返回结果以及多轮推理。

**原则三：任务、记忆和产物分离。**

- Memory 解决 Agent 对用户和项目背景的理解。
    
- Task Context 解决当前任务的执行连续性。
    
- Artifact 解决不同任务之间准确的数据传递。
    

**原则四：所有资源访问都必须经过权限校验。**

不能依靠 Prompt 限制 Agent 的访问范围，必须在后端工具服务和资源访问层实施权限控制。

**原则五：任务执行与前端连接解耦。**

前端可以等待任务完成，但后端不应依赖单个 HTTP 请求维持任务执行。

---

# 第二章 整体技术架构设计

## 2.1 整体架构

平台采用分层架构，主要分为：

1. 用户交互层。
    
2. API 与任务管理层。
    
3. 上下文与记忆管理层。
    
4. Agent 运行层。
    
5. 工具与执行环境层。
    
6. 数据存储层。
    
7. 可观测性与安全管理层。
    

整体架构如下：

```mermaid
flowchart TB
    U["用户 / 前端"]
    API["统一 API 服务"]
    S["Session Manager"]
    R["Task Router"]
    T["Task Manager"]
    D["Task Dependency Manager"]

    C["Context Builder"]
    M["Memory Manager"]
    ME["Memory Extractor"]
    A["Artifact Manager"]

    RT["Agent Runtime"]
    B1["报告生成 Agent"]
    B2["规范查询 Agent"]
    B3["数据比对 Agent"]
    B4["通用工作 Agent"]

    TR["Tool Registry"]
    P["Permission Manager"]
    AP["Approval Manager"]
    SM["Sandbox Manager"]
    F["文件解析服务"]

    DB[("MySQL")]
    RD[("Redis")]
    OS[("对象存储")]
    V[("向量数据库")]
    MQ["RabbitMQ"]

    U --> API
    API --> S
    S --> R
    R --> T
    T --> D
    T --> C

    C --> M
    C --> A
    T --> MQ
    MQ --> RT

    RT --> B1
    RT --> B2
    RT --> B3
    RT --> B4

    B1 --> TR
    B2 --> TR
    B3 --> TR
    B4 --> TR

    TR --> P
    TR --> AP
    TR --> SM
    TR --> F

    M --> DB
    M --> RD
    M --> V
    ME --> M
    A --> DB
    A --> OS
    S --> DB
    T --> DB
    T --> RD
```

## 2.2 核心模块职责

|模块|核心职责|
|---|---|
|Session Manager|管理会话、会话归属和当前关注任务|
|Task Router|识别用户意图以及任务操作类型|
|Task Manager|管理任务生命周期、状态、执行记录和恢复|
|Task Dependency Manager|管理任务之间的依赖关系|
|Context Builder|按需组装当前 Agent 所需上下文|
|Memory Manager|管理记忆的存储、检索、版本和删除|
|Memory Extractor|提取候选记忆并进行分类和可信度判断|
|Artifact Manager|管理文件、结构化数据和任务产物|
|Agent Runtime|统一管理 Agent 执行过程|
|Tool Registry|管理工具注册、发现、调用和版本|
|Permission Manager|负责身份、资源和工具权限校验|
|Approval Manager|管理需要人工确认的高风险操作|
|Sandbox Manager|管理隔离执行环境|
|Model Gateway|统一管理模型调用、路由和容错|
|可观测性服务|记录 Trace、Metrics、Logs 和评测数据|

## 2.3 部署架构原则

逻辑模块不等于必须部署为独立微服务。

第一阶段采用模块化单体架构，保持领域边界和接口清晰。

建议独立部署：

- Agent Runtime Worker。
    
- Sandbox 执行服务。
    
- 文件解析服务。
    
- 异步事件处理服务。
    

Session、Task、Memory、Context、Artifact 等模块第一阶段可以部署在同一后端应用中。

当业务规模、团队规模或资源隔离需求增加时，再逐步拆分服务。

---

# 第三章 用户空间、项目与会话管理

## 3.1 数据归属关系

用户可以直接开始对话，不要求必须先创建项目。

平台支持两种工作空间：

- Personal Workspace：用户个人工作空间。
    
- Project Workspace：项目工作空间。
    

Personal Workspace 下的 Session 可以共享用户级相关上下文，但不默认加载全部历史。

Project Workspace 下的多个 Session 可以共享项目级记忆和经授权的项目产物。

整体关系：

```mermaid
flowchart TB
    U["用户"]
    P["个人工作空间"]
    PR["项目空间"]

    S1["个人 Session A"]
    S2["个人 Session B"]

    PJ1["项目 A"]
    PJ2["项目 B"]

    S3["项目 A Session 1"]
    S4["项目 A Session 2"]
    S5["项目 B Session 1"]

    U --> P
    U --> PR

    P --> S1
    P --> S2

    PR --> PJ1
    PR --> PJ2

    PJ1 --> S3
    PJ1 --> S4
    PJ2 --> S5
```

## 3.2 核心数据关系

- User：用户。
    
- Tenant：租户。
    
- Project：项目。
    
- Project Member：项目成员。
    
- Session：对话会话。
    
- Task：任务。
    

关系约束：

1. 一个用户可以拥有多个 Session。
    
2. 一个项目可以包含多个 Session。
    
3. 一个 Session 可以包含多个 Task。
    
4. 一个 Task 只归属一个 Session。
    
5. Task 必须继承可信的用户和租户身份。
    
6. 无项目 Session 归属用户 Personal Workspace。
    
7. 项目内 Session 可以共享项目级 Memory，但必须经过权限控制。
    

## 3.3 Session 管理

Session 主要负责：

- 对话消息管理。
    
- Session 归属管理。
    
- 当前关注任务管理。
    
- 会话历史查询。
    
- 会话级上下文组织。
    

Session 中的 `active_task_id` 仅表示用户当前关注的 Task，不代表其他 Task 必须停止。

一个 Session 可以同时存在多个运行中的 Task。

---

# 第四章 Task 生命周期与可靠执行管理

## 4.1 设计目标

本章主要解决 Agent 任务从创建、计划生成、步骤调度、执行、结果存储到异常恢复的完整生命周期管理问题。

平台采用轻量级 Task-Plan-Step 执行模型，由 Planner Agent 负责生成执行计划，由 Workflow Engine 负责步骤调度，由 Worker 负责具体执行。

设计遵循以下原则：

1. **模型简单：** 一个 Task 对应一个 Plan，一个 Plan 包含多个 Step，不引入复杂的多版本计划管理。
    
2. **职责清晰：** Agent 负责语义理解和计划生成，后端负责确定性调度、状态管理和执行控制。
    
3. **结果可复用：** 每个 Step 产生一个 Artifact，允许多个下游 Step 只读共享。
    
4. **执行可恢复：** Worker 异常退出后，系统能够根据持久化状态恢复任务，而不是重新执行整个 Plan。
    
5. **执行有保障：** 通过任务认领、租约、幂等控制和异常兜底，降低重复执行和数据不一致风险。
    
6. **优先可落地：** 第一版不建设复杂的通用工作流平台，仅实现满足 Agent 执行需要的基本调度能力。
    

## 4.2 Task、Plan、Step 与 Artifact 模型

### 4.2.1 核心对象关系

第一版采用以下对象关系：

- 一个 Task 对应一个 Plan。
    
- 一个 Plan 包含多个 Plan Step。
    
- 一个 Plan Step 对应一个最终执行结果。
    
- 一个 Step 的最终结果对应一个 Artifact。
    
- 一个 Artifact 可以被同一 Task 内的多个下游 Step 共享读取。
    

关系示意：

Task（任务）  
→ Plan（执行计划）  
→ Step 1、Step 2、Step 3……  
→ 每个 Step 对应一个 Artifact。

例如，用户要求系统分析一份电力设计报告：

- Step 1：解析 PDF，生成解析结果 Artifact A。
    
- Step 2：读取 Artifact A，提取设备信息，生成 Artifact B。
    
- Step 3：读取 Artifact A，提取设计参数，生成 Artifact C。
    
- Step 4：读取 Artifact B 和 Artifact C，进行数据比对，生成 Artifact D。
    

其中，Step 2 和 Step 3 可以并行执行，并且可以共享读取 Artifact A。

### 4.2.2 Task

Task 表示用户提交的一项完整工作目标，是任务生命周期管理的核心对象。

主要负责：

- 保存用户的原始任务目标。
    
- 关联当前执行计划。
    
- 管理任务整体状态。
    
- 管理任务取消、失败、重试和人工介入等状态。
    
- 记录任务执行进度及最终结果。
    

Task 状态建议包括：

|状态|含义|
|---|---|
|pending|等待执行|
|planning|正在生成执行计划|
|running|正在执行|
|cancelling|正在取消|
|waiting_human|等待人工处理|
|success|执行成功|
|failed|执行失败|
|cancelled|已取消|

第一版一个 Task 只保留一个当前有效 Plan，不实现复杂的多 Plan 版本管理。

### 4.2.3 Plan

Plan 表示完成当前 Task 所需的执行步骤及其依赖关系。

由 Planner Agent 根据用户目标生成，主要包含：

- Plan ID。
    
- 关联的 Task ID。
    
- Step 列表。
    
- 每个 Step 的执行描述。
    
- 每个 Step 的输入定义。
    
- 每个 Step 的输出定义。
    
- Step 之间的依赖关系。
    
- 所需工具或执行能力。
    

Plan 采用 DAG（有向无环图）描述步骤依赖关系。

例如：

```
       Step 1
       /    \
   Step 2  Step 3
       \    /
       Step 4
```

Workflow Engine 根据依赖关系判断哪些 Step 可以执行，不负责理解业务语义，也不负责生成计划。

第一版不需要独立建设复杂 DAG 引擎，只需要对 Step 的 depends_on 进行校验和调度。

### 4.2.4 Step

Step 是 Plan 中最小的可调度执行单元。

每个 Step 主要包含：

- Step ID。
    
- 关联的 Task ID。
    
- 执行描述。
    
- 依赖的上游 Step。
    
- 所需输入 Artifact。
    
- 执行能力或工具信息。
    
- 当前执行状态。
    
- 最终结果 Artifact ID。
    
- 执行次数及错误信息。
    

Step 状态建议包括：

|状态|含义|
|---|---|
|pending|等待依赖完成|
|ready|满足执行条件，等待调度|
|running|正在执行|
|retry_wait|等待重试|
|success|执行成功|
|failed|执行失败|
|waiting_human|等待人工处理|
|skipped|被跳过或不适用|
|cancelled|已取消|

一个 Step 只对应一个最终有效结果。

如果 Step 执行失败，可以进行有限次重试。重试不会创建新的 Step，而是在同一个 Step 下产生新的执行尝试记录。

### 4.2.5 Artifact

Artifact 是 Step 执行后产生的持久化结果，用于不同 Step 之间的数据传递和共享。

第一版采用一个 Step 对应一个最终结果 Artifact 的设计。

Artifact 可以是：

- PDF 解析结果。
    
- 结构化 JSON 数据。
    
- 数据分析结果。
    
- 生成的报告文件。
    
- 代码执行结果。
    
- 其他需要持久化并被下游步骤使用的数据。
    

Artifact 的存储采用元数据与内容分离的方式：

- MySQL：存储 Artifact ID、所属 Task、来源 Step、类型、存储位置、状态等元数据。
    
- 对象存储：保存文件或较大的数据内容。
    
- 对于较小的结构化数据，可以直接存储在数据库中。
    

Artifact 采用不可变原则：

1. Step 执行完成后生成 Artifact。
    
2. 下游 Step 可以共享读取同一个 Artifact。
    
3. 下游 Step 不允许直接修改原 Artifact。
    
4. 如果需要修改数据，应生成新的 Artifact，并由当前 Step 关联新的结果。
    

如果一个 Step 需要产生多个文件，可以将它们封装成一个逻辑 Artifact，例如 ZIP 文件或包含多个文件引用的 JSON 对象，避免第一版引入复杂的一对多产物管理。

第一版仅支持同一个 Task 内的 Artifact 传递，暂不实现跨 Task Artifact 引用。

## 4.3 Plan 生成与 Step 调度

### 4.3.1 Plan 生成

用户提交任务后，Task Manager 创建 Task，并进入 planning 状态。

随后由主 Agent 根据用户目标调用 Planner Agent 生成 Plan。

Plan 生成后需要经过两层校验：

**第一层：语义校验**

由主 Agent 判断：

- Plan 是否符合用户目标。
    
- 是否遗漏关键执行步骤。
    
- 步骤之间的业务逻辑是否合理。
    
- 是否需要向用户补充确认信息。
    

**第二层：确定性校验**

由后端负责：

- Step ID 是否唯一。
    
- 依赖的 Step 是否存在。
    
- 是否存在循环依赖。
    
- 输入输出定义是否完整。
    
- 所需工具是否已经注册。
    
- 是否具备相应权限。
    
- Step 数量、执行超时等限制是否符合平台要求。
    

校验通过后，将 Plan 和 Step 信息持久化，Task 进入 running 状态。

### 4.3.2 Workflow Engine 调度

Workflow Engine 负责根据 Plan 中的依赖关系决定 Step 的执行顺序。

基本执行逻辑：

1. 查询当前 Task 下所有 Step 的状态。
    
2. 判断每个 Step 的上游依赖是否全部成功。
    
3. 对满足依赖条件的 Step 标记为 ready。
    
4. 将 ready Step 投递到消息队列。
    
5. Worker 接收消息并认领 Step。
    
6. Step 执行完成后更新状态。
    
7. Workflow Engine 根据最新状态继续调度下游 Step。
    
8. 所有必要 Step 成功后，Task 标记为 success。
    

对于存在并行关系的 Step，Workflow Engine 可以同时调度多个 Worker 执行。

第一版不需要引入独立的调度 Agent，所有依赖判断和调度逻辑由后端代码实现。

### 4.3.3 Step 输入与输出传递

Step 执行时，Workflow Engine 或 Worker 根据 Plan 中定义的输入关系，获取上游 Step 产生的 Artifact。

例如：

Step 1 产生 Artifact A。

Step 2 和 Step 3 都依赖 Step 1，因此两者都可以读取 Artifact A。

Step 2、Step 3 分别产生 Artifact B 和 Artifact C。

Step 4 等待 B、C 均成功后，再读取两个 Artifact 进行后续处理。

Artifact 采用只读共享方式，不同 Step 不直接修改同一份数据，从而降低并行执行时的数据冲突风险。

## 4.4 Step 执行与可靠性控制

### 4.4.1 任务异步执行

用户提交任务后，系统不通过长时间 HTTP 请求等待整个任务完成。

基本流程：

1. API 接收用户请求。
    
2. Task Manager 创建 Task 并持久化。
    
3. 系统立即返回 Task ID。
    
4. Workflow Engine 负责后续调度。
    
5. Worker 异步执行具体 Step。
    
6. 前端通过 SSE 或轮询获取任务进度。
    

RabbitMQ 负责异步消息投递和 Worker 唤醒，MySQL 作为 Task 和 Step 状态的权威数据源。

### 4.4.2 消息可靠投递

为避免 MySQL 数据写入成功，但 RabbitMQ 消息发送失败的问题，采用 Outbox 机制。

Task 创建或 Step 状态发生需要调度的变化时，在同一个 MySQL 事务中写入业务数据和 Outbox 事件。

后台 Publisher 定期读取未发送的 Outbox 事件并投递 RabbitMQ。

消息投递成功后更新 Outbox 状态。

RabbitMQ 采用至少一次投递机制，允许消息重复，具体执行是否成功由数据库中的状态和认领逻辑判断。

### 4.4.3 Worker 认领与租约机制

Worker 收到 Step 执行消息后，不能直接执行任务，而是需要先通过 MySQL 原子操作认领 Step。

Step 认领时记录：

- worker_id：当前执行 Worker。
    
- lease_expires_at：租约过期时间。
    
- heartbeat_at：最近一次心跳时间。
    
- fencing_token：执行权版本号。
    

认领成功后 Worker 才能开始执行，并定期更新心跳续租。

如果 Worker 异常退出，租约到期后，恢复调度器可以重新调度该 Step。

每次重新认领时递增 fencing_token。Worker 写回执行结果时必须校验当前 Token，避免旧 Worker 恢复后覆盖新 Worker 的执行结果。

需要注意，Fencing Token 只能保护经过 Token 校验的系统内部写操作，不能阻止已经发出的外部系统调用。

### 4.4.4 幂等性控制

由于 RabbitMQ 可能重复投递，Worker 也可能在执行过程中异常退出，因此不能依赖消息只消费一次。

对于数据库写入等具有副作用的操作，需要设置稳定的幂等键。

例如：

```
task_001:step_002:save_equipment_001
```

同一个业务操作即使被重复执行，也只能产生一次有效结果。

如果幂等记录和业务数据位于同一个 MySQL 数据库，应尽量在同一个事务中完成幂等记录、业务写入和操作成功状态更新。

对于外部系统调用：

- 外部系统支持幂等键：传递稳定幂等键。
    
- 外部系统支持状态查询：重试前先查询操作结果。
    
- 外部系统既不支持幂等键，也不支持状态查询：如果请求可能已经成功但响应丢失，则不能盲目重试，应暂停任务并进入人工核查。
    

因此，平台不承诺绝对 Exactly Once，而是通过至少一次消息投递、幂等控制、持久化状态和人工兜底保证业务可靠性。

## 4.5 异常恢复与断点续执行

### 4.5.1 Worker 异常退出

Worker 可能因为进程崩溃、容器重启、网络异常等原因中断执行。

系统通过租约和心跳机制识别异常 Worker。

租约过期后，恢复调度器重新检查 Task 和 Step 状态，再决定是否重新调度。

恢复时遵循以下原则：

- 已经成功且 Artifact 有效的 Step 不再执行。
    
- 尚未执行的 Step 根据依赖关系正常调度。
    
- 执行失败且允许重试的 Step 重新执行。
    
- 执行结果未知的外部副作用操作进入人工核查。
    
- 仍有有效租约的 Step 不允许其他 Worker 抢占执行。
    

系统不需要重新执行整个 Plan，而是根据持久化状态恢复未完成的步骤。

### 4.5.2 Artifact 持久化与状态一致性

Step 执行成功前，需要确保对应 Artifact 已经成功持久化。

建议执行顺序：

1. Worker 执行 Step。
    
2. 生成 Artifact 内容。
    
3. 将 Artifact 内容写入对象存储或数据库。
    
4. 校验 Artifact 内容完整性。
    
5. 写入 Artifact 元数据。
    
6. 校验当前 Worker 的执行权仍然有效。
    
7. 将 Step 标记为 success，并关联 Artifact ID。
    
8. 通知 Workflow Engine 调度下游 Step。
    

由于对象存储和 MySQL 不能天然保证同一个事务，需要考虑中间状态：

- 对象已经上传，但 Artifact 元数据尚未写入。
    
- Artifact 元数据已经写入，但 Step 尚未标记成功。
    

第一版通过 Artifact 状态、数据库状态检查和恢复扫描处理这些情况，不引入复杂的分布式事务框架。

### 4.5.3 重试与人工介入

Step 执行失败后，根据错误类型判断是否允许重试。

可重试情况：

- 模型服务暂时不可用。
    
- 网络超时。
    
- Worker 异常退出。
    
- 暂时性数据库连接错误。
    

不可自动重试或需要人工确认的情况：

- 用户输入缺少必要信息。
    
- 工具权限不足。
    
- 外部操作结果未知。
    
- 多次重试仍然失败。
    
- 业务规则要求人工确认。
    

达到重试上限后，将 Step 标记为 waiting_human，Task 进入 waiting_human 状态。

人工处理完成后，用户或管理员点击继续执行。

系统重新检查当前 Plan、Step 状态、Artifact 有效性和依赖关系：

- 已完成且产物有效的 Step 跳过。
    
- 需要重新执行的 Step 恢复调度。
    
- 尚未满足依赖的 Step 继续等待。
    

不采用固定从某个 Step 编号开始恢复的方式，而是根据实际状态重新计算可执行步骤。

## 4.6 Plan 调整与任务取消

### 4.6.1 Plan 调整

任务执行过程中，可能出现用户补充信息、修改要求或 Agent 发现原计划不合理的情况。

第一版采用简单的调整策略：

- 用户补充信息但不改变原目标：继续执行当前 Task，更新尚未执行步骤所需的输入。
    
- 需要调整尚未执行的步骤，但不改变任务目标：更新当前 Plan 中未执行部分，并记录调整日志。
    
- 已执行步骤受到修改影响：需要重新评估相关步骤，必要时重新执行。
    
- 用户改变任务目标或关键交付结果：创建新的 Task。
    

第一版不建设复杂的 Plan 版本管理系统。无论如何调整，都不能覆盖已经发生的执行记录，也不能直接修改已生成的 Artifact。

涉及关键业务结果或超出用户预先授权范围的计划调整，应先向用户确认。

### 4.6.2 任务取消

用户主动取消 Task 时，系统执行协作式取消流程。

基本逻辑：

1. Task 状态更新为 cancelling。
    
2. Workflow Engine 停止调度新的 Step。
    
3. 尚未执行的 Step 标记为 cancelled。
    
4. 向正在执行的 Worker 发送取消信号。
    
5. Worker 在安全检查点检查取消状态，并尽可能中断当前执行。
    
6. Worker 清理临时资源并释放租约。
    
7. 已经成功的 Step 和 Artifact 保留。
    
8. 所有运行中的 Step 完成必要收尾后，Task 标记为 cancelled。
    

需要注意，取消任务不能撤销已经发生的外部业务操作。对于无法中断的外部请求，系统需要等待其返回并根据结果进行处理。

## 4.7 第一版数据模型

第一版使用 MySQL 保存核心执行状态，不为每个概念都建设独立的复杂管理模块。

建议核心表如下：

|表名|主要职责|
|---|---|
|tasks|保存任务目标、状态和当前 Plan 信息|
|task_steps|保存 Step 定义、依赖关系、执行状态及最终 Artifact ID|
|step_attempts|保存每次 Step 执行尝试的记录|
|artifacts|保存 Artifact 元数据和存储位置|
|outbox_events|保存需要可靠投递的事件|

核心字段建议：

**tasks**

- id
    
- user_id
    
- session_id
    
- task_goal
    
- status
    
- plan_json
    
- created_at
    
- updated_at
    

**task_steps**

- id
    
- task_id
    
- step_name
    
- description
    
- depends_on
    
- input_artifacts
    
- status
    
- artifact_id
    
- retry_count
    
- max_retries
    
- worker_id
    
- lease_expires_at
    
- heartbeat_at
    
- fencing_token
    
- error_message
    
- created_at
    
- updated_at
    

**step_attempts**

- id
    
- task_id
    
- step_id
    
- attempt_number
    
- worker_id
    
- fencing_token
    
- status
    
- started_at
    
- finished_at
    
- error_message
    

**artifacts**

- id
    
- task_id
    
- source_step_id
    
- artifact_type
    
- storage_uri
    
- content_hash
    
- status
    
- created_at
    

**outbox_events**

- id
    
- event_type
    
- aggregate_id
    
- payload
    
- status
    
- created_at
    
- published_at
    

其中，Plan 第一版可以直接以 JSON 形式保存在 tasks.plan_json 中，不必额外建设复杂的 Plan 表。

Step 依赖关系可以先存储在 depends_on 字段中，使用 JSON 数组记录上游 Step ID。后续如果调度查询复杂度明显增加，再考虑独立的依赖关系表。

## 4.8 本章总结

第一版采用轻量级 Task-Plan-Step 执行模型：

- Task 管理用户目标和任务生命周期。
    
- Plan 描述完成任务所需的步骤和依赖关系。
    
- Step 是最小执行单元，每个 Step 对应一个最终结果 Artifact。
    
- Artifact 负责持久化结果和跨 Step 数据传递，允许多个下游 Step 只读共享。
    
- Planner Agent 负责生成计划。
    
- Workflow Engine 负责依赖判断、并行调度和异常恢复。
    
- Worker 负责执行具体步骤。
    
- MySQL 保存权威执行状态，RabbitMQ 负责异步消息投递。
    

第一版重点实现任务能够创建、计划能够执行、步骤能够并行、结果能够共享、异常能够恢复、失败能够重试、任务能够取消。

不提前建设复杂的多版本 Plan、跨 Task Artifact 引用、通用 DAG 引擎和分布式事务体系。后续根据实际业务需求逐步扩展。
# 第五章 分层 Memory 数据模型

## 5.1 Memory 分层

平台采用三层 Memory：

### User-level Memory

跨项目共享的稳定用户偏好。

例如：

- 用户偏好的报告格式。
    
- 用户常用的专业术语。
    
- 用户偏好的语言。
    
- 用户稳定的工作习惯。
    

### Project-level Memory

同一项目不同 Session 之间共享。

例如：

- 项目背景。
    
- 设计参数。
    
- 已确认方案。
    
- 业务约束。
    
- 项目决策及其原因。
    
- 关键设计变更。
    

### Session-level Memory

当前 Session 中的阶段性结论。

例如：

- 当前讨论主题。
    
- 临时要求。
    
- 尚未解决的问题。
    
- 当前对话中的临时假设。
    

Task Context 独立于 Memory，不属于长期记忆。

## 5.2 Memory 与 Artifact 的边界

|内容|存储位置|
|---|---|
|用户偏好|User Memory|
|项目背景|Project Memory|
|正式设计参数|权威业务数据或正式项目文档|
|当前执行状态|Task Context|
|完整文件|Artifact|
|表格比对结果|Artifact|
|报告文件|Artifact|
|历史执行记录|Execution|

Memory 不能作为正式业务文件和权威参数数据库的替代品。

---

# 第六章 Memory 全生命周期管理

## 6.1 Memory 提取

Memory Extractor 由后台普通服务实现，不需要独立 Agent。

可以在以下时机触发：

- 用户明确要求记住。
    
- Task 完成。
    
- 对话阶段性结束。
    
- 用户明确修改项目参数。
    
- 用户确认某项决策。
    

提取流程：

```
flowchart TD
    A["对话或任务结果"] --> B["提取候选记忆"]
    B --> C["判断是否具有长期价值"]
    C --> D["识别记忆作用域"]
    D --> E["识别记忆类型"]
    E --> F["识别来源和权威性"]
    F --> G["与已有记忆比对"]
    G --> H{"是否存在冲突"}
    H -->|否| I["判断是否可以自动生效"]
    H -->|是| J["进入冲突处理"]
    I --> K["写入记忆版本"]
    J --> L["等待确认或权威来源"]
    L --> K
```

## 6.2 Memory 可信度和权威性

Memory 不能只有内容和版本号，还必须记录来源。

建议字段：

```
memory_id
tenant_id
user_id
project_id
scope
memory_type
key
value
source_type
source_ref
confidence
authority_level
status
valid_from
valid_to
version
created_at
updated_at
```

来源类型：

- 用户明确确认。
    
- 用户普通表达。
    
- 正式业务系统。
    
- 正式项目文档。
    
- 历史对话。
    
- 模型推断。
    

关键设计参数需要根据具体数据类型定义权威来源。

不能简单使用最后写入覆盖，也不能让模型推断结果覆盖正式业务参数。

## 6.3 Memory 冲突处理

发现冲突时：

1. 判断是否属于同一个业务参数。
    
2. 比较来源类型。
    
3. 比较权威等级。
    
4. 比较生效时间。
    
5. 判断是否存在正式变更记录。
    
6. 无法判断时进入待确认状态。
    

旧值不能直接物理覆盖。

例如：

```
设计容量 V1：63MVA，已失效
设计容量 V2：80MVA，当前有效
```

## 6.4 Memory 版本管理

Memory 采用版本管理。

更新时新增版本，并将旧版本标记为 superseded。

保留：

- 原始值。
    
- 新值。
    
- 更新来源。
    
- 更新时间。
    
- 更新原因。
    
- 操作主体。
    

支持历史追溯和必要的回滚。

## 6.5 Memory 检索

检索流程：

```
flowchart TD
    A["收到上下文检索请求"] --> B["获取可信身份"]
    B --> C["权限范围过滤"]
    C --> D["确定 Memory 作用域"]
    D --> E["结构化条件检索"]
    E --> F["语义检索"]
    F --> G["相关性和权威性排序"]
    G --> H["过滤失效记忆"]
    H --> I["Token 预算控制"]
    I --> J["返回带来源的记忆"]
```

结构化参数优先通过字段查询，不只依赖向量检索。

向量数据库作为辅助检索手段，不能作为权限判断依据。

## 6.6 Memory Snapshot

Task 启动时创建 Memory Snapshot。

记录：

- Snapshot ID。
    
- Memory ID。
    
- Memory Version。
    
- 任务使用的记忆内容或受控引用。
    
- 创建时间。
    

任务执行过程中，Memory 更新不会自动改变已启动任务的上下文。

如果用户明确要求修改运行中的任务：

1. 判断变更影响。
    
2. 判断是否需要暂停。
    
3. 判断是否需要重跑受影响步骤。
    
4. 生成新的执行版本或新的 Task。
    

对于敏感数据，尽量保存受控引用而不是无限复制内容。

删除请求应能触发快照失效和运行中任务的数据访问控制。

## 6.7 Memory 删除

删除流程：

1. 校验用户权限。
    
2. 标记记忆不可检索。
    
3. 清理 Redis 缓存。
    
4. 清理向量索引。
    
5. 检查相关 Snapshot 和派生数据。
    
6. 按数据保留策略处理副本。
    
7. 记录审计日志。
    

删除操作需要考虑对象存储、执行日志、缓存和备份中的数据副本。

第三方模型服务已接收的数据，需要结合供应商数据保留和删除协议进行治理。

---

# 第七章 Context Builder 上下文组装机制

## 7.1 核心职责

Context Builder 是 Agent 执行前的统一上下文入口。

负责：

- 获取当前用户和项目背景。
    
- 检索相关 Memory。
    
- 获取当前 Session 信息。
    
- 获取 Task 执行状态。
    
- 获取必要 Artifact。
    
- 检索有权限的历史 Session 信息。
    
- 控制上下文 Token 预算。
    

不负责：

- 提取 Memory。
    
- 修改 Task 状态。
    
- 执行业务工具。
    
- 直接修改 Artifact。
    

## 7.2 上下文组装来源

```
flowchart TB
    A["当前用户请求"] --> C["Context Builder"]

    U["用户记忆"] --> C
    P["项目记忆"] --> C
    S["Session 历史"] --> C
    T["Task Context"] --> C
    AR["Artifact 引用"] --> C
    H["相关历史 Session"] --> C

    C --> V["权限、来源和可信度校验"]
    V --> B["Token 预算控制"]
    B --> O["最终执行上下文"]
    O --> AG["Agent Runtime"]
```

## 7.3 上下文可信度

每个上下文项需要保留：

- 内容类型。
    
- 来源。
    
- 来源 ID。
    
- 权威等级。
    
- 有效状态。
    
- 时间。
    
- 权限范围。
    

历史讨论不能自动升级为正式业务事实。

不可信文档内容和工具返回内容必须与系统指令分离。

## 7.4 上下文优先级

建议优先级：

1. 当前用户输入。
    
2. 当前 Task 执行状态。
    
3. 当前 Session 最近对话。
    
4. 当前 Task 已有执行结果。
    
5. 当前 Task 使用的 Artifact。
    
6. 相关 Project Memory。
    
7. User Memory。
    
8. 有权限的其他 Session 历史信息。
    

## 7.5 上下文预算控制

Context Builder 必须支持：

- 总 Token 预算。
    
- 不同上下文来源的预算。
    
- 长对话摘要。
    
- 大文件按需读取。
    
- 重要内容优先保留。
    
- 过期信息过滤。
    

不允许一次性把用户全部历史对话塞入模型上下文。

---

# 第八章 Artifact 产物管理与跨任务数据传递

## 8.1 Artifact 定义

Artifact 是任务生成的、可以被其他任务复用的业务产物。

例如：

- 文件解析结果。
    
- 结构化表格。
    
- 数据比对结果。
    
- 报告文件。
    
- 数据分析结果。
    
- 任务生成的中间文件。
    

Memory 负责记录背景和结论，Artifact 负责存储完整业务数据。

## 8.2 Artifact 元数据

建议字段：

```
artifact_id
tenant_id
project_id
source_session_id
source_task_id
owner_id
artifact_type
schema_version
version
storage_uri
checksum
status
created_at
updated_at
```

Artifact 状态：

```
uploading
processing
validating
available
failed
deleted
```

只有状态为 available 且权限校验通过的 Artifact 才能被下游任务读取。

## 8.3 跨任务数据传递

数据比对 Agent 完成后生成结构化 Artifact。

报告 Agent 通过 Artifact Manager 获取数据，不直接访问对象存储 URI。

```
flowchart LR
    A["数据比对 Agent"] --> B["生成结构化结果"]
    B --> C["Artifact Manager"]
    C --> D["保存 Artifact"]
    D --> E["版本与权限校验"]
    E --> F["报告生成 Agent"]
    F --> G["读取指定版本"]
    G --> H["生成报告"]
```

## 8.4 Artifact 版本管理

Artifact 更新产生新版本，不直接覆盖历史版本。

下游任务固定引用实际使用的版本。

如果 Artifact 更新：

- 已完成任务不受影响。
    
- 正在执行任务不自动切换输入。
    
- 新任务可以使用新版本。
    
- 需要重新计算时显式创建新执行轮次。
    

## 8.5 文件完整性与原子提交

上传文件时：

1. 使用临时对象路径。
    
2. 上传文件。
    
3. 计算 checksum。
    
4. 校验文件完整性。
    
5. 写入数据库元数据。
    
6. 标记正式可用。
    

数据库和对象存储之间无法使用普通单库事务，因此通过状态机、重试和后台对账处理不一致。

后台定期检查：

- 孤儿文件。
    
- 失效对象引用。
    
- 未完成上传。
    
- checksum 不一致。
    
- 长期处于 processing 的 Artifact。
    

---

# 第九章 Agent Runtime 执行机制

## 9.1 Runtime 定位

Agent Runtime 是统一的执行控制中心。

负责：

- Agent 配置加载。
    
- 上下文接收。
    
- 模型调用。
    
- 工具调用调度。
    
- 多轮推理控制。
    
- 执行预算控制。
    
- 异常处理。
    
- 执行记录。
    
- 任务中断。
    

Runtime 不负责：

- 最终权限授权。
    
- Task 权威状态修改。
    
- 文件版本提交。
    
- 业务审批决策。
    

## 9.2 Agent 类型

|Agent|建议职责|
|---|---|
|报告生成 Agent|理解报告需求、组织数据、生成报告|
|规范查询 Agent|检索规范、定位条款、组织证据|
|数据比对 Agent|解析数据、执行计算、识别差异|
|通用工作 Agent|处理其他非固定业务任务|

不同 Agent 可以使用不同执行策略，不强制所有 Agent 使用相同工作流。

## 9.3 Agent 配置

```
agent_type
agent_version
system_prompt
prompt_version
model_config
tool_list
context_policy
execution_strategy
max_iterations
max_tokens
max_tool_calls
timeout
output_schema
permission_policy
```

## 9.4 统一执行链路

```
flowchart LR
    A["加载 Agent 配置"] --> B["获取上下文"]
    B --> C["调用模型"]
    C --> D{"是否需要调用工具"}
    D -->|否| E["结果校验"]
    D -->|是| F["Tool Registry"]
    F --> G["执行工具"]
    G --> H["返回工具结果"]
    H --> I["更新 Task Context"]
    I --> C
    E --> J["输出最终结果"]
```

## 9.5 执行预算控制

执行预算分为四级：

|层级|控制内容|
|---|---|
|模型调用|单次 Token、超时|
|Agent|最大迭代次数、总 Token、工具调用次数|
|Task|总耗时、总成本、总执行步骤|
|用户和租户|并发任务数、调用频率、额度|

增加：

- 重复工具调用检测。
    
- 无进展循环检测。
    
- 工具结果有效性判断。
    
- 超预算停止。
    
- 用户中断。
    
- 部分结果返回。
    

不能只依赖 Prompt 要求模型不要无限循环。

## 9.6 Agent 执行恢复

Runtime 必须配合 Execution Step 记录。

模型调用、工具调用和 Sandbox 执行的结果应按步骤持久化。

任务恢复时由 Task Manager 根据持久化记录判断从哪里继续。

## 9.7 Agent 配置版本固定

Task 启动时固定：

- Agent Version。
    
- Prompt Version。
    
- Model Config Version。
    
- Tool Schema Version。
    
- 必要的执行策略版本。
    

避免任务执行过程中因配置发布导致执行行为突然变化。

---

# 第十章 Tool Registry 与工具安全机制

## 10.1 工具分类

工具分为：

1. 数据库查询工具。
    
2. 知识库检索工具。
    
3. 文件处理工具。
    
4. 业务系统工具。
    
5. Sandbox 工具。
    
6. 外部 API 工具。
    

Agent 不直接访问底层数据库和对象存储。

## 10.2 工具调用链路

```
flowchart LR
    A["Agent"] --> B["Agent Runtime"]
    B --> C["Tool Registry"]
    C --> D["身份验证"]
    D --> E["权限校验"]
    E --> F["资源 ACL 校验"]
    F --> G["参数 Schema 校验"]
    G --> H["风险等级判断"]
    H --> I["审批或直接执行"]
    I --> J["工具服务"]
    J --> K["审计记录"]
    K --> L["返回执行结果"]
```

## 10.3 工具权限控制

每次工具调用都必须后端重新校验：

- 用户身份。
    
- 租户归属。
    
- 项目权限。
    
- Session 和 Task 归属。
    
- 资源访问权限。
    
- 工具操作权限。
    

Agent 提供的 user_id、tenant_id 等参数不能直接作为可信身份来源。

## 10.4 工具版本管理

每个工具需要记录：

```
tool_id
tool_name
tool_version
input_schema
output_schema
timeout
retry_policy
permission_policy
risk_level
status
```

工具 Schema 更新时必须考虑兼容性。

正在执行的 Task 固定工具版本，或者只允许明确兼容的版本升级。

## 10.5 数据库工具安全

不允许 Agent 任意执行生产数据库 SQL。

优先使用业务语义工具，例如：

```
查询项目基础信息
查询设备参数
查询设计文档
查询规范条款
执行数据比对
```

数据库工具内部使用：

- 参数化 SQL。
    
- 最小权限账号。
    
- 只读查询账号。
    
- 查询超时。
    
- 返回行数限制。
    
- 行级数据权限。
    
- 慢查询监控。
    

如果确实需要动态 SQL，必须通过 SQL Parser 和 AST 进行语句、表、字段和权限检查。

## 10.6 工具幂等

所有具有副作用的工具必须支持幂等控制。

建议：

```
idempotency_key =
task_id + execution_id + step_id
```

对外部业务系统调用：

1. 先记录操作意图。
    
2. 发起请求。
    
3. 记录外部请求标识。
    
4. 查询执行结果。
    
5. 明确成功或失败。
    
6. 状态未知时禁止盲目重试。
    

---

# 第十一章 高风险操作审批机制

## 11.1 审批机制

平台不是所有工具都允许自动执行。

根据操作风险分级：

|操作|建议策略|
|---|---|
|查询规范|自动执行|
|查询项目资料|权限通过后自动执行|
|文件解析|自动执行|
|本地数据计算|自动执行|
|生成报告草稿|自动执行|
|修改正式项目参数|确认或业务审批|
|覆盖正式文件|用户确认|
|删除业务数据|严格审批|
|提交正式报告|业务审批|
|外部业务系统副作用操作|根据风险审批|

## 11.2 审批执行流程

```
flowchart TD
    A["Agent 发起工具调用"] --> B["权限校验"]
    B --> C["风险等级判断"]
    C --> D{"是否需要审批"}
    D -->|否| E["执行工具"]
    D -->|是| F["创建审批记录"]
    F --> G["等待用户审批"]
    G --> H{"审批结果"}
    H -->|批准| I["重新验证权限和资源版本"]
    H -->|拒绝| J["拒绝执行"]
    I --> E
    E --> K["记录执行结果"]
    J --> K
```

## 11.3 审批安全

审批记录需要包含：

- 操作主体。
    
- 目标资源。
    
- 操作类型。
    
- 操作参数摘要。
    
- 目标资源版本。
    
- 审批人。
    
- 审批时间。
    
- 审批有效期。
    

审批通过后，真正执行之前必须再次验证权限和资源版本。

不能让用户审批文件 V1，实际却覆盖文件 V2。

---

# 第十二章 Sandbox 隔离执行环境

## 12.1 Sandbox 定位

文件处理、代码执行和复杂数据分析必须使用独立 Sandbox。

建议每个 Task 使用独立 Sandbox 实例或具备等效强隔离能力的执行单元。

Sandbox 绑定：

```
tenant_id
user_id
project_id
session_id
task_id
execution_id
```

## 12.2 Sandbox 架构

```
flowchart TB
    A["Agent Runtime"] --> B["Sandbox Manager"]
    B --> C["权限和资源校验"]
    C --> D["创建隔离环境"]
    D --> E["准备任务工作目录"]
    E --> F["执行代码或文件处理"]
    F --> G["结果校验"]
    G --> H["提交 Artifact"]
    H --> I["销毁 Sandbox"]
```

## 12.3 文件隔离

Task 读取文件时，通过 Artifact Manager 获取指定版本。

每个 Task 使用独立工作副本。

不能多个 Sandbox 直接修改同一个正式文件。

## 12.4 文件并发控制

采用：

- 独立工作副本。
    
- 文件级分布式锁。
    
- 乐观版本校验。
    
- Fencing Token。
    

提交逻辑：

1. Task A、Task B 均读取 V1。
    
2. A 申请写锁。
    
3. A 校验当前版本仍为 V1。
    
4. A 提交为 V2。
    
5. B 提交时发现当前版本已经是 V2。
    
6. B 提交失败，重新读取 V2。
    
7. B 合并或重做后提交 V3。
    

最终版本更新必须由 Artifact Manager 原子控制。

## 12.5 Sandbox 安全边界

|风险|防护|
|---|---|
|容器逃逸|非特权容器、强隔离运行时|
|宿主机访问|禁止敏感目录挂载和 Docker Socket|
|网络外传|默认关闭网络，必要时白名单代理|
|内网攻击|禁止访问未授权内网地址|
|密钥泄露|不注入长期凭证|
|资源耗尽|CPU、内存、磁盘、进程数限制|
|子进程失控|进程组管理和强制清理|
|文件越权|独立工作目录和文件权限|
|系统调用攻击|Seccomp、AppArmor 或 SELinux|
|执行审计缺失|记录命令、调用主体和执行结果|

高风险代码执行场景应评估 gVisor 或 Firecracker 等更强隔离方案，不能将普通 Docker 容器视为绝对安全边界。

## 12.6 Sandbox 生命周期

```
stateDiagram-v2
    [*] --> creating
    creating --> ready
    ready --> running
    running --> stopping
    stopping --> destroyed
    creating --> failed
    running --> failed
    failed --> destroyed
```

增加：

- 心跳检测。
    
- 租约过期回收。
    
- Worker 崩溃后的资源清理。
    
- 子进程统一终止。
    
- 临时文件生命周期。
    
- Sandbox 销毁审计。
    

---

# 第十三章 文件解析与非结构化数据处理

## 13.1 文件解析服务独立部署

文件解析不与 Agent Runtime 共用资源池。

文件解析可能涉及 CPU、内存和 GPU 密集型任务，需要独立队列和 Worker。

```
flowchart LR
    A["用户上传文件"] --> B["文件接入服务"]
    B --> C["格式和大小校验"]
    C --> D["安全扫描"]
    D --> E["解析任务队列"]
    E --> F["解析 Worker"]
    F --> G["MinerU / Office 解析"]
    G --> H["结构化结果"]
    H --> I["解析质量校验"]
    I --> J["Artifact Manager"]
```

## 13.2 文件安全检查

需要限制：

- 最大文件大小。
    
- 最大解压后大小。
    
- 最大页面数。
    
- 最大 Sheet 数。
    
- 最大单元格数量。
    
- 最大解析时间。
    
- CPU、内存和磁盘配额。
    

同时检查：

- 文件真实格式。
    
- 恶意宏。
    
- 压缩炸弹。
    
- 病毒和恶意脚本。
    
- 损坏文件。
    
- 异常嵌套结构。
    

## 13.3 表格解析质量

对于复杂表格，需要检查：

- 合并单元格关系。
    
- 多级表头。
    
- 跨页表格。
    
- 单位和数值。
    
- 行列关系。
    
- 表格注释。
    
- OCR 识别置信度。
    

关键业务参数应保留原始文件、页码和必要的表格坐标，以便回溯验证。

低质量解析结果应进入人工核验流程，不能直接作为正式业务结论。

---

# 第十四章 统一权限与数据安全体系

## 14.1 权限模型

采用 RBAC + 资源级 ACL。

RBAC 负责角色权限。

ACL 负责具体资源访问范围。

资源包括：

- User。
    
- Tenant。
    
- Project。
    
- Session。
    
- Task。
    
- Memory。
    
- Artifact。
    
- Sandbox。
    

## 14.2 身份传递

身份信息由后端认证上下文获取。

子 Agent 通过受限委托获得权限范围，不自动继承主 Agent 的全部权限。

统一身份上下文：

```
tenant_id
user_id
project_id
session_id
task_id
agent_id
delegation_id
permission_scope
```

每次工具调用重新验证当前主体和目标资源权限。

## 14.3 多租户隔离

至少实施三层隔离：

1. 应用层统一权限检查。
    
2. 数据访问层统一注入租户范围。
    
3. 数据库层根据场景使用行级安全、独立 Schema 或独立数据库。
    

Redis、对象存储和向量数据库同样需要租户隔离。

向量检索必须在可信服务端进行权限过滤，不能让模型自己判断哪些结果可以使用。

## 14.4 权限撤销

权限撤销流程：

1. 更新数据库权威权限记录。
    
2. 产生权限变更事件。
    
3. 清理相关权限缓存。
    
4. 使权限版本失效。
    
5. 关键资源读取实时验证。
    
6. 后台定期进行缓存和数据库对账。
    

## 14.5 Prompt Injection 防护

用户输入、文档、网页、RAG 结果、工具返回结果都属于不可信内容。

需要：

- 指令和数据分离。
    
- 明确标记外部数据来源。
    
- 不允许检索内容覆盖系统指令。
    
- 工具调用后端重新授权。
    
- 高风险操作审批。
    
- 结构化校验工具结果。
    
- 限制敏感信息读取和外传。
    

Prompt Injection 检测只能作为辅助防线，不能作为唯一安全机制。

## 14.6 日志脱敏

禁止默认记录完整敏感文件和全部模型上下文。

日志需要：

- 敏感字段脱敏。
    
- 严格访问控制。
    
- 分级保留。
    
- 操作审计。
    
- 加密存储。
    
- 访问追踪。
    

调试日志不得默认开放给所有开发人员。

---

# 第十五章 模型服务与 RAG 质量管理

## 15.1 Model Gateway

所有 Agent 通过统一 Model Gateway 调用模型。

负责：

- 模型供应商接入。
    
- 模型路由。
    
- 模型版本管理。
    
- 限流。
    
- 超时。
    
- 有限重试。
    
- 熔断。
    
- 降级。
    
- Token 统计。
    
- 成本统计。
    

## 15.2 模型异常处理

|异常|处理策略|
|---|---|
|HTTP 429|遵循 Retry-After，退避重试|
|HTTP 500/503|有限次数重试|
|请求超时|判断是否可安全重试|
|模型不可用|按业务策略切换备用模型|
|输出格式异常|Schema 校验和有限修复|
|Tool Call 异常|参数校验，不合法则拒绝|
|流式中断|根据已持久化状态恢复或终止|

重试必须设置上限和随机退避，避免故障时出现请求雪崩。

## 15.3 模型和 Prompt 版本管理

模型、Prompt、工具定义和 Agent 配置必须版本化。

发布流程：

```
flowchart TD
    A["模型或 Prompt 变更"] --> B["离线评测"]
    B --> C["业务质量检查"]
    C --> D{"达到发布标准"}
    D -->|否| E["拒绝发布"]
    D -->|是| F["灰度环境"]
    F --> G["小流量验证"]
    G --> H{"线上指标正常"}
    H -->|否| I["回滚"]
    H -->|是| J["扩大流量"]
    J --> K["正式发布"]
```

## 15.4 规范知识库

电力设计规范知识库需要管理：

```
document_id
document_name
document_version
standard_number
publish_date
effective_date
expiry_date
applicable_scope
chapter
article_number
source_file
parse_version
review_status
```

检索流程：

1. 识别专业领域。
    
2. 确定规范类型和适用范围。
    
3. 过滤失效规范。
    
4. 关键词和向量混合检索。
    
5. Reranker 重排。
    
6. 获取完整条款和相邻上下文。
    
7. 校验来源及版本。
    
8. 生成带条款引用的回答。
    
9. 对重要结论进行证据校验。
    

规范更新需要支持新旧版本关联、废止状态管理和索引重建。

---

# 第十六章 数据存储架构

## 16.1 MySQL

MySQL 作为核心业务数据权威存储。

存储：

- 用户和租户。
    
- 项目和成员。
    
- Session 和消息。
    
- Task 和执行记录。
    
- Task Dependency。
    
- Memory 和 Memory Version。
    
- Memory Snapshot。
    
- Artifact 和 Artifact Version。
    
- 权限和 ACL。
    
- Approval。
    
- Sandbox 元数据。
    
- 文件版本和锁。
    
- Outbox 事件。
    
- 审计日志。
    

## 16.2 Redis

Redis 作为缓存和高并发协调组件。

存储：

- 活跃 Session 缓存。
    
- Task 状态缓存。
    
- 热点 Memory。
    
- 分布式锁。
    
- 限流计数。
    
- Sandbox 运行状态。
    

重要业务状态不能只存储在 Redis。

## 16.3 对象存储

存储：

- 原始文件。
    
- 解析结果。
    
- 报告文件。
    
- 数据比对结果。
    
- 大型结构化产物。
    
- Sandbox 提交产物。
    

## 16.4 向量数据库

用于：

- Memory 语义检索。
    
- 历史 Session 检索。
    
- 规范知识检索。
    
- 文档片段检索。
    

第一阶段不强制所有数据进入向量数据库。

向量索引可以重建，不作为唯一数据源。

## 16.5 存储架构图

```
flowchart TB
    A["业务服务"] --> B["数据访问层"]

    B --> C[("MySQL：权威业务数据")]
    B --> D[("Redis：缓存和协调")]
    B --> E[("对象存储：文件和产物")]
    B --> F[("向量数据库：语义索引")]

    C --> G["数据备份"]
    E --> G
```

---

# 第十七章 并发控制与数据一致性

## 17.1 Task 并发

采用：

- Task 状态机。
    
- 乐观锁。
    
- 执行租约。
    
- Execution ID。
    
- 消息幂等。
    
- 任务检查点。
    

同一个 Task 不允许多个 Worker 无控制地同时执行同一个 Execution。

## 17.2 Memory 并发

采用：

- 版本控制。
    
- 条件更新。
    
- 冲突检测。
    
- 来源权威等级。
    
- Task Snapshot。
    

关键参数不能采用简单的最后写入覆盖。

## 17.3 Artifact 并发

采用：

- 固定版本读取。
    
- 独立工作副本。
    
- 文件级锁。
    
- Fencing Token。
    
- 乐观版本校验。
    
- 原子版本提交。
    

## 17.4 Session 并发

一个 Session 可以有多个 Task。

`active_task_id` 只代表当前关注任务，不代表执行互斥。

消息必须明确关联 Task，避免不同任务之间的消息和执行结果串线。

## 17.5 跨系统一致性

MySQL、RabbitMQ、对象存储和 Redis 不能依靠一个普通数据库事务实现整体原子性。

采用：

- Transactional Outbox。
    
- 消费幂等。
    
- 状态机。
    
- 补偿机制。
    
- 定期对账。
    
- 可恢复的中间状态。
    

---

# 第十八章 异常处理与系统恢复

## 18.1 异常分类

|异常类别|处理机制|
|---|---|
|模型调用异常|有限重试、熔断、降级|
|工具调用异常|按工具类型重试或等待|
|数据库异常|连接恢复、事务回滚|
|消息队列异常|Outbox 重发、死信处理|
|Sandbox 异常|隔离、销毁、任务恢复|
|文件解析异常|重新解析或人工核验|
|权限异常|拒绝执行并审计|
|Artifact 异常|校验、回滚和版本恢复|
|Task 异常|根据执行检查点恢复|

## 18.2 熔断与降级

对模型服务、工具服务和外部业务系统分别设置熔断策略。

防止：

- 请求持续堆积。
    
- 无限制重试。
    
- Worker 长期占用。
    
- 下游服务进一步故障。
    

## 18.3 故障隔离

不同任务类型使用独立资源池：

- Agent Runtime Worker。
    
- 文件解析 Worker。
    
- Sandbox Worker。
    
- Memory Extractor Worker。
    

避免文件解析任务耗尽 Agent Runtime 资源。

## 18.4 数据恢复

关键数据需要备份：

- MySQL。
    
- 对象存储。
    
- RabbitMQ 持久化数据。
    
- 系统配置。
    
- 关键执行记录。
    

明确：

- RPO：最大允许数据丢失时间。
    
- RTO：最大允许恢复时间。
    

定期开展故障恢复演练。

---

# 第十九章 可观测性与 Agent 评测体系

## 19.1 可观测性架构

平台采用统一 Trace 体系。

一个 Task 对应一个 Trace。

模型调用、工具调用、Sandbox 执行和 Artifact 操作对应不同 Span。

```
flowchart TB
    A["Task Trace"] --> B["路由 Span"]
    A --> C["上下文组装 Span"]
    A --> D["Agent Runtime Span"]
    D --> E["模型调用 Span"]
    D --> F["工具调用 Span"]
    D --> G["Sandbox 执行 Span"]
    A --> H["Artifact Span"]
    A --> I["结果校验 Span"]
```

建议采用 OpenTelemetry 作为基础链路追踪标准。

Agent 专属调用记录和评测可以结合 Langfuse 等系统。

## 19.2 Trace 记录字段

```
trace_id
span_id
parent_span_id
task_id
execution_id
agent_id
model_name
model_version
prompt_version
tool_name
tool_version
start_time
end_time
status
error_code
token_usage
cost
```

敏感上下文和文件内容必须经过脱敏和访问控制。

## 19.3 系统监控

监控：

- CPU。
    
- 内存。
    
- 磁盘。
    
- API 延迟。
    
- 数据库连接数。
    
- Redis 状态。
    
- RabbitMQ 积压。
    
- Worker 并发。
    
- Sandbox 数量。
    
- 模型请求成功率。
    
- 模型响应时间。
    

## 19.4 Agent 业务评测

|评测维度|指标|
|---|---|
|意图识别|路由准确率|
|工具选择|工具选择准确率|
|工具参数|参数准确率|
|任务执行|任务完成率|
|RAG|Recall@K、MRR、NDCG|
|数据比对|Precision、Recall、错误率|
|报告生成|完整性、事实一致性|
|任务效率|平均工具调用次数|
|成本|单任务 Token 和费用|
|用户体验|P50、P95、P99 延迟|

业务正确率不能只依赖 LLM Judge。

重要业务应建立人工标注的 Ground Truth 数据集，结合确定性校验和人工抽检。

## 19.5 线上质量闭环

```
flowchart LR
    A["用户使用 Agent"] --> B["任务执行"]
    B --> C["用户反馈和人工审核"]
    C --> D["问题分类"]
    D --> E["归因分析"]
    E --> F["更新测试集"]
    F --> G["优化 Prompt、工具和知识库"]
    G --> H["离线回归评测"]
    H --> I["灰度发布"]
```

用户反馈不能直接全部写入 Memory，需要先识别反馈类型和可信度。

---

# 第二十章 前端交互与任务状态同步

## 20.1 前端等待模式

用户提交任务后，前端等待任务执行完成。

后端可以异步执行，通过 SSE 或轮询向前端返回状态。

前端连接断开不影响 Task 执行。

## 20.2 SSE 事件

建议定义：

```
task.created
task.started
agent.thinking
tool.started
tool.completed
artifact.created
task.waiting_input
task.completed
task.failed
task.cancelled
```

不需要把模型每一个 Token 都作为业务事件持久化。

## 20.3 断线恢复

```
sequenceDiagram
    actor 用户
    participant 前端
    participant API
    participant 任务管理器
    participant Worker

    用户->>前端: 提交任务
    前端->>API: 创建任务
    API->>任务管理器: 创建 Task
    任务管理器-->>前端: 返回 Task ID

    任务管理器->>Worker: 调度执行
    前端->>API: 建立 SSE
    Worker->>任务管理器: 更新执行事件
    任务管理器-->>前端: 推送进度

    Note over 前端: 网络断开
    Worker->>任务管理器: 继续执行

    前端->>API: 根据 Task ID 重连
    API-->>前端: 返回当前状态和事件
    Worker->>任务管理器: 保存最终结果
    任务管理器-->>前端: 推送完成状态
```

支持：

- Task ID 查询。
    
- SSE 断线重连。
    
- Last-Event-ID。
    
- 事件持久化。
    
- 请求幂等。
    
- 任务结果恢复。
    

---

# 第二十一章 容量规划与高可用设计

## 21.1 容量规划

需要评估：

- 同时在线用户数。
    
- 同时运行 Task 数。
    
- 单 Task 平均模型调用次数。
    
- 单 Task 平均工具调用次数。
    
- 每分钟 Token 消耗。
    
- 文件上传量。
    
- 文件解析并发量。
    
- Sandbox 并发量。
    
- Artifact 存储增长量。
    
- 数据库 QPS。
    
- RabbitMQ 消息吞吐量。
    

Agent 系统不能仅按 API QPS 估算容量。

一个用户请求可能触发多次模型调用、工具调用和文件操作。

## 21.2 队列隔离

不同任务类型使用独立队列：

```
agent_task_queue
file_parse_queue
sandbox_execution_queue
memory_extract_queue
artifact_process_queue
```

每个队列配置：

- 最大积压阈值。
    
- 消费者并发。
    
- Worker 数量上限。
    
- 消息超时。
    
- 死信队列。
    
- 重试策略。
    
- 告警阈值。
    

下游资源不足时采用背压机制，不能无限增加 Worker。

## 21.3 数据库连接管理

采用统一连接池。

设置：

- 最大连接数。
    
- 工具调用并发限制。
    
- 查询超时。
    
- 慢 SQL 监控。
    
- 大查询资源隔离。
    

不能让 Agent 在整个推理过程中长期占用数据库连接和事务。

## 21.4 灾难恢复

必须明确：

|组件|恢复策略|
|---|---|
|MySQL|定期备份、主从切换|
|Redis|缓存重建、必要的持久化|
|RabbitMQ|消息持久化和恢复|
|对象存储|版本控制和备份|
|Sandbox|故障回收和重新创建|
|Task|根据检查点恢复|
|系统配置|版本化和备份|

需要通过实际故障演练验证恢复能力。

---

# 第二十二章 部署、发布与运维管理

## 22.1 部署原则

优先保障：

- 服务资源隔离。
    
- 故障隔离。
    
- 独立扩容。
    
- 配置管理。
    
- 日志集中管理。
    
- 服务健康检查。
    

## 22.2 版本管理

以下内容全部版本化：

- Agent 配置。
    
- Prompt。
    
- 模型配置。
    
- Tool Schema。
    
- 知识库解析版本。
    
- Artifact Schema。
    
- Memory Schema。
    

## 22.3 灰度发布

采用：

- 测试环境。
    
- 预发布环境。
    
- 小流量灰度。
    
- 指标监控。
    
- 快速回滚。
    

正在执行的 Task 固定必要的配置版本。

数据库采用向前兼容的 Schema 迁移方式，避免发布过程影响运行中任务。

## 22.4 自动化测试

至少包括：

- 单元测试。
    
- 集成测试。
    
- 端到端测试。
    
- Agent 工具调用测试。
    
- Prompt 回归测试。
    
- RAG 评测。
    
- 权限越权测试。
    
- Prompt Injection 测试。
    
- Sandbox 安全测试。
    
- 高并发测试。
    
- 故障恢复测试。
    

---

# 第二十三章 第一版实施范围与迭代计划

## 23.1 第一阶段：核心执行底座

目标：建立可运行、可追踪、可恢复的 Agent 平台。

实施：

1. 用户、项目和 Session 管理。
    
2. Task Router。
    
3. Task Manager。
    
4. Task 状态机。
    
5. Transactional Outbox。
    
6. Agent Runtime。
    
7. Model Gateway。
    
8. Tool Registry。
    
9. 基础权限校验。
    
10. 基础执行日志和 Trace。
    

## 23.2 第二阶段：上下文和数据管理

实施：

1. User / Project / Session Memory。
    
2. Memory Extractor。
    
3. Memory 版本管理。
    
4. Memory Snapshot。
    
5. Context Builder。
    
6. Artifact Manager。
    
7. Artifact 版本管理。
    
8. 跨 Session 检索。
    
9. 跨 Task Artifact 传递。
    

## 23.3 第三阶段：隔离执行与安全

实施：

1. Sandbox Manager。
    
2. Task 级隔离执行环境。
    
3. 文件独立工作副本。
    
4. 文件锁和版本校验。
    
5. 网络出口控制。
    
6. 文件安全扫描。
    
7. 高风险操作审批。
    
8. 统一审计。
    

## 23.4 第四阶段：生产可靠性

实施：

1. 执行检查点。
    
2. 任务失败恢复。
    
3. 取消机制。
    
4. 消息积压治理。
    
5. 限流和熔断。
    
6. 自动化评测。
    
7. 故障演练。
    
8. 备份和灾难恢复。
    
9. 容量规划。
    

## 23.5 第一版暂不强制引入

以下内容根据实际业务规模和需求逐步引入：

- 全面微服务化。
    
- 多 Agent Team。
    
- 复杂动态 Workflow Engine。
    
- 全量向量化 Memory。
    
- 独立 Memory Agent。
    
- 复杂知识图谱。
    
- 跨区域多活部署。
    

优先保证核心链路可靠，再增加复杂能力。

---

# 第二十四章 关键架构决策总结

|设计问题|最终决策|
|---|---|
|是否必须创建项目才能对话|否|
|无项目 Session 是否可以共享上下文|可以，但仅限当前用户相关内容|
|项目不同 Session 是否可以共享记忆|可以，必须经过权限校验|
|一个 Session 是否允许多个 Task|允许|
|Task 是否独立执行|是|
|Task 是否拥有独立 Sandbox|是，或等效强隔离单元|
|Agent 是否可以自主多轮调用工具|可以，受执行预算限制|
|所有 Agent 是否使用相同工作流|否|
|是否使用独立 Memory Agent|第一版不需要|
|Memory 是否自动生效|按可信度和风险分级|
|关键参数是否直接由 Memory 决定|否|
|跨任务数据如何传递|Artifact|
|Artifact 是否允许覆盖历史版本|不允许，采用版本管理|
|多任务修改同一文件怎么办|独立副本、锁、版本校验|
|Agent 是否直接访问数据库|不允许，必须通过受控工具|
|Agent 是否可以任意执行代码|仅限隔离 Sandbox|
|高风险工具是否自动执行|根据风险等级进行审批|
|Task 是否依赖前端连接|不依赖|
|任务失败是否从头重跑|根据检查点恢复|
|是否需要 Outbox|需要|
|是否需要统一可观测性|需要|
|是否需要 Agent 自动化评测|需要|
|第一版是否拆成大量微服务|不需要|

---

# 附录一：核心数据模型建议

主要数据实体：

```
users
tenants
projects
project_members

sessions
messages

tasks
task_dependencies
task_executions
task_execution_steps
task_events
outbox_events

memories
memory_versions
memory_snapshots

artifacts
artifact_versions
artifact_references

tools
tool_versions

approvals
approval_records

sandboxes
sandbox_executions

file_locks
file_versions

permission_roles
permission_resources
resource_acls

audit_logs
```

实际数据库设计阶段需要进一步明确字段类型、索引、唯一约束、外键策略和数据保留周期。

# 附录二：详细设计阶段待确定事项

以下内容不在当前架构阶段强行确定，进入详细设计和容量评估时再决定：

1. Agent Runtime 具体采用自研执行循环还是基于 LangGraph 等框架改造。
    
2. RabbitMQ 的队列类型、持久化策略和消费者并发参数。
    
3. MySQL 表结构、分库分表策略。
    
4. Sandbox 采用 Docker、gVisor 还是 Firecracker。
    
5. 文件解析服务采用独立 GPU Worker 还是 CPU Worker。
    
6. SSE 事件存储与重连方案。
    
7. Model Gateway 的具体实现。
    
8. Memory 向量检索是否需要独立向量数据库。
    
9. 规范知识库的混合检索和重排策略。
    
10. 生产环境 RPO、RTO 和容量指标。
    
11. 高风险操作的审批角色和审批流程。
    
12. 数据分类分级、保留和删除策略。
    
13. Agent 评测数据集及上线质量门槛。
    

---

**文档版本变更记录**

|版本|主要内容|
|---|---|
|V1.0|初始架构设计|
|V1.1|完善 Session、Task、Memory、Artifact、Runtime 和 Sandbox|
|V1.2|增加生产可靠性、安全防护、幂等恢复、审批、可观测性、评测、容量与灾备设计|