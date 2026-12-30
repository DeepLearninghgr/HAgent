# hagent

华北院智能体平台统一运行底座，面向电力设计及相关业务场景，在统一底座之上承载不同业务 Agent。

## 目录结构

```
hagent/
├── app/
│   ├── api/            # 统一 API 服务
│   ├── core/           # 配置、公共基础能力
│   ├── models/         # 数据模型（ORM）
│   ├── schemas/        # 请求/响应 Pydantic 模型
│   ├── services/       # 领域服务（Session、Task、Memory、Context、Artifact 等）
│   ├── agents/         # Agent 运行时与业务 Agent
│   ├── workflow/       # 任务规划与编排
│   ├── workers/        # 异步 Worker（Runtime、事件处理等）
│   ├── tools/          # Tool Registry 与工具实现
│   ├── artifacts/      # 产物管理
│   └── observability/  # Trace、Metrics、Logs 与评测
├── migrations/         # 数据库迁移
├── tests/              # 测试
├── scripts/            # 运维与辅助脚本
├── docker/             # 容器化配置
├── .env.example        # 环境变量示例
├── .gitignore
├── pyproject.toml
└── docker-compose.yml
```

## 本地启动

1. 复制环境变量示例：`cp .env.example .env`
2. 启动基础设施依赖：`docker compose up -d`
3. 安装依赖：`pip install -e ".[dev]"`
