# OpenMetadata 语义层快速启动指南（`om-semantic`）

本指南提供**从零启动本地 OpenMetadata → 导入 AML 本体演示数据 → 接入 DataAgent `om-semantic` 插件**的完整操作步骤。接入后即可使用：

- **路线 A（只读本体/元数据探索 + 写操作 HITL 审批）**：通过隔离的只读子代理 `om-explorer` 检索本体、表结构、血缘、质量告警与口径；所有写操作（`create_*` / `patch_*` / `update_*` / `delete_*`）自动触发人工审批后执行。
- **路线 B1（语义驱动 NL2SQL）**：自动将 OpenMetadata 召回的表结构、外键 Join、血缘与业务口径注入内置 `nl2sql` 工作流，**无需额外部署 `/api/semantic/v1` 中间服务**。

---

## 1. 环境准备

确认本地已安装以下工具（以下所有命令均在仓库根目录执行）：

- **Docker** 与 **Docker Compose v2**（建议分配给 Docker 至少 **6–8 GB 内存**，用于运行 MySQL、Elasticsearch 9.3、OpenMetadata 2.1.1 和 Airflow Ingestion）
- **Node.js** `>= 22.12.0` 与 **npm**（仅运行后端/SDK 时可跳过）
- **uv** 与 **Python 3.11 或 3.12**（不支持 3.13+）
- 可访问的 **OpenAI 兼容大模型服务**

首次使用先安装 DataAgent 前后端依赖：

```bash
npm install --include=dev
uv sync
```

> 如国内下载较慢，可附带镜像源：
>
> ```bash
> npm_config_registry=https://registry.npmmirror.com npm install --include=dev
> UV_DEFAULT_INDEX=https://pypi.tuna.tsinghua.edu.cn/simple uv sync
> ```

---

## 2. 启动 OpenMetadata（`docker-compose.yml`）

仓库根目录的 [`docker-compose.yml`](../../../docker-compose.yml) 定义了完整的本地 **OpenMetadata 2.1.1** 环境，包含 5 个服务：`mysql`（3306）、`elasticsearch`（9200）、一次性库表迁移任务 `execute-migrate-all`、`openmetadata-server`（8585 / 8586）以及 `ingestion`（Airflow，8080）。

### 2.1 启动容器栈

```bash
docker compose -f docker-compose.yml up -d
```

首次启动需要拉取镜像并等待 `execute-migrate-all` 完成数据库初始化（约 1–3 分钟）。可以查看状态和日志：

```bash
docker compose -f docker-compose.yml ps
docker compose -f docker-compose.yml logs -f openmetadata-server
```

### 2.2 验证 OpenMetadata 就绪

当 `openmetadata-server` 的管理健康接口返回 `200` 时即表示启动成功：

```bash
curl -s http://localhost:8586/healthcheck
```

随后可在浏览器访问 OpenMetadata UI：**http://localhost:8585**

- **默认管理员邮箱**：`admin@open-metadata.org`
- **默认管理员密码**：`admin`

### 2.3 获取 MCP 访问所需的 JWT Token

登录后在 OpenMetadata UI 中获取任意一种有效 Bearer Token，用于后续 DataAgent 连接 OpenMetadata MCP：

- **方式 A（推荐，个人访问令牌）**：点击右上角头像 `admin` → **Access Token** → 生成并复制 JWT Token。
- **方式 B（Bot 令牌）**：进入 **Settings → Bots → `ingestion-bot`** → 复制 JWT Token。

---

## 3. 导入 AML 本体演示数据（`seed_aml_ontology.py`）

仓库根目录的 [`seed_aml_ontology.py`](../../../seed_aml_ontology.py) 仅依赖 Python 3 标准库（零第三方依赖），会向刚启动的 OpenMetadata 写入一套完整的 **银行业反洗钱（AML）运营本体（Operational Ontology）演示数据**，涵盖 8 大模块：

1. **组织与治理**：Users、Teams（`AML_Compliance_Group`、`FIU_Investigation_Team` 等）、Domains（`AML_Compliance` 及其子域）
2. **分类与标签**：`OntologyRole`、`AML_Compliance`、`RiskTier`、`DataLayer`
3. **自定义属性**：GlossaryTerm / Table / APIEndpoint 上的本体结构属性
4. **语义层**：3 套 Glossaries（含 RDF/OWL 命名空间）、24 个业务术语（带 IRI 与关联关系）、4 个核心指标
5. **物理数据资产**：6 个服务、19 张表（库 `bank_data_platform.enterprise_aml_dw` 下分 `ods_core_banking`、`aml_ontology_objects`、`aml_ontology_links` 三个 Schema，含 PK/FK、样例数据与 Profile）、3 个 Kafka Topics
6. **执行与操作层**：4 条 Pipelines、3 个 ML 模型、5 个 Action APIs、3 个 Dashboards
7. **数据产品与血缘**：3 个 Data Products，以及端到端表级/列级血缘
8. **数据质量与可观测性**：Test Suites 与 10 条 Test Cases（其中包含 1 条刻意制造的 **OFAC 制裁名单 SLA 失败告警**，方便体验根因分析 RCA）

### 运行导入脚本

**方式 1：使用默认管理员账号自动登录并导入（最简单）**

```bash
python3 seed_aml_ontology.py \
  --url http://localhost:8585 \
  --email admin@open-metadata.org \
  --password admin
```

**方式 2：使用 JWT Token 导入**

```bash
export OM_URL="http://localhost:8585"
export OM_TOKEN="<你在第 2.3 步复制的 JWT Token>"
python3 seed_aml_ontology.py
```

看到类似以下输出即表示导入完成（重复运行会自动跳过已存在对象）：

```text
============================================================
AML Operational Ontology Demo Seeding Complete!
Summary -> OK: ... | Skipped: ... | Failed: 0
============================================================
```

> 此时刷新 **http://localhost:8585**，即可在 **Explore → Tables**、**Glossaries**、**Domains** 与 **Data Quality** 中看到刚导入的 `AML_Compliance` 与 `enterprise_aml_dw` 资产。

---

## 4. 配置 DataAgent 环境变量（`.env`）

如仓库根目录尚无 `.env`，先从模板复制：

```bash
cp .env.example .env
```

编辑 `.env`，填入大模型配置以及第 2 步启动的 OpenMetadata MCP 信息：

```dotenv
# 大模型（OpenAI 兼容接口）
LLM_MODEL=your-model-name
LLM_BASE_URL=https://your-openai-compatible-host/v1
LLM_API_KEY=replace-with-your-key

# OpenMetadata MCP 语义层（对接本地 docker-compose）
OPENMETADATA_MCP_URL=http://localhost:8585/mcp
OPENMETADATA_TOKEN=<你在第 2.3 步复制的 JWT Token>
```

> **提示**：`$env{...}` 在启动和扩展刷新时展开；若引用的环境变量未设置或为空，服务启动会直接报错。若你连接的是无鉴权内网 MCP 端点，可在下一步删去 `headers` 字段，无需填写 `OPENMETADATA_TOKEN`。

---

## 5. 配置 OpenMetadata MCP（`.mcp.yaml`）

将模板复制为实际生效的 `.mcp.yaml`（推荐放在插件根目录，随插件启停）：

```bash
cp plugins/om-semantic/.mcp.yaml.example plugins/om-semantic/.mcp.yaml
```

> 也可将其合并到全局 `~/.dataagent/.mcp.yaml`（适用于跨插件复用）。

默认的 Streamable HTTP 配置如下：

```yaml
mcpServers:
  om:
    type: http
    url: $env{OPENMETADATA_MCP_URL}
    headers:
      Authorization: Bearer $env{OPENMETADATA_TOKEN}
```

按实际端点情况调整：

- **SSE 模式**：将 `type: http` 改为 `type: sse`，`url` 填完整 SSE 端点。
- **无鉴权内网模式**：直接删除 `headers:` 段即可。
- **重要约定**：服务名请保持简短（推荐 `om`），因为 DataAgent 校验拼接后的工具全名 `mcp__<scope>__<server>__<tool>` 必须满足 `[A-Za-z0-9_-]{1,64}`（**最长 64 字符**），服务名过长会导致工具发现失败。

---

## 6. 启动 DataAgent（加载 `om-semantic` 插件）

仓库已提供开箱可用的配置文件 [`examples/om-semantic.yaml`](../../../examples/om-semantic.yaml)（自动启用 `om-semantic` 及其依赖的 `nl2sql`）。

### 方式 A：全栈启动（Web 工作台 + 后端服务，推荐）

```bash
npm run build
npm run start -- --config examples/om-semantic.yaml
```

启动完成后，浏览器打开：**http://127.0.0.1:3000/data-tasks**

### 方式 B：前后端分离启动（二次开发 / 调试插件推荐）

**终端 1 — 启动 Python 后端（支持源码热重载）：**

```bash
uv run --no-sync --env-file .env dataagent serve \
  --config examples/om-semantic.yaml \
  --reload
```

**终端 2 — 启动 Web 工作台或 TUI：**

```bash
# Web 工作台（默认连接 127.0.0.1:8790）
npm run build:web
npm run start:web

# 或使用终端 TUI：
npm run start:tui
```

### 方式 C：Python SDK 嵌入式调用

```python
import asyncio
from pathlib import Path
from langgraph.checkpoint.memory import InMemorySaver
from dataagent import LaunchOptions, create_agent, load_mcp_tools, prepare_runtime


async def main():
    runtime = prepare_runtime(
        LaunchOptions(config=Path("examples/om-semantic.yaml"), env_file=Path(".env"))
    )
    mcp_tools = await load_mcp_tools(runtime)
    async with create_agent(
        runtime, checkpointer=InMemorySaver(), mcp_tools=mcp_tools
    ) as agent:
        result = await agent.ainvoke(
            {"messages": [("user", "通过 OpenMetadata 梳理 AML_Compliance 域下的核心本体对象与关键表")]},
            config={"configurable": {"thread_id": "om-aml-demo-1"}},
        )
        print(result["messages"][-1].content)


asyncio.run(main())
```

---

## 7. 验证服务与 MCP 连接是否正常

在另一终端执行健康检查：

```bash
curl -s http://127.0.0.1:8790/healthz
curl -s http://127.0.0.1:8790/ready
```

预期 `/ready` 返回 HTTP `200`，且响应 `data.conversation` 中包含：

- `"ready": true`
- `"plugins": ["om-semantic"]`（其依赖的 `nl2sql` 会自动加载）

若 `/ready` 返回 `503`，查看日志 `~/.dataagent/runtime/logs/backend.log` 中的 `MCP discovery failed` 或 `MCP discovery timed out`。

---

## 8. 基于 AML 演示数据的 4 个核心验证场景

打开 Web 工作台（`http://127.0.0.1:3000/data-tasks`）后，可直接用以下基于 `seed_aml_ontology.py` 真实资产的提问体验完整闭环：

### 场景 1：本体、业务域与术语口径问答（Route A 只读探索）
> 帮我查看 OpenMetadata 中 `AML_Compliance` 业务域的本体结构，列出 `aml_ontology_objects` 下有哪些核心对象表、它们的业务含义、负责人和关键字段。

- 主 Agent 会委派只读子代理 `om-explorer` 调用 `ontology_describe` / `search_metadata` / `get_entity_details` 等工具。
- 所有只读查询结果会自动沉淀到当前会话产物目录 `<session>/outputs/om_semantic/evidence.jsonl`。

### 场景 2：数据血缘与 SLA 异常根因分析（Route A）
> 检查 `bank_data_platform.enterprise_aml_dw.aml_ontology_objects.obj_aml_alert` 和 OFAC Watchlist 相关表的数据质量测试结果与上下游血缘，定位最近一次 SLA 失败的根因。

- `om-explorer` 组合调用 `get_entity_lineage`、`get_test_definitions`、`root_cause_analysis`，可定位到脚本预埋的 **OFAC SDN & PEP 名单 24 小时无新增记录（SLA BREACH）** 及其下游影响面。

### 场景 3：基于 OpenMetadata 语义层生成 SQL（Route B1）
> 先从 OpenMetadata 确认 `obj_aml_alert` 和 `obj_str_report` 两张表的字段、外键关联与告警评分口径，再帮我生成统计高分告警（`alert_score >= 80`）转化为 SAR/STR 报告比率的 SQL。

- 执行过程：`om-explorer` 召回并沉淀 Schema/Join/口径 → 主 Agent 调用 `nl2sql` → B1 `before_run` 钩子自动把带注释的 DDL 与业务口径注入 `nl2sql` → 输出校验通过的 SQL。
- 若未先查 OpenMetadata 而强行生成 SQL，Recall Gate 会自动拦截并要求先做语义召回。

### 场景 4：受 HITL 审批保护的元数据变更（Route A 治理写操作）
> 帮我给 `bank_data_platform.enterprise_aml_dw.aml_ontology_objects.obj_aml_alert` 表的描述补充一句：“已通过 2026 Q4 AML 本体治理核验”。

- 主 Agent 调用 `patch_entity` 前会被 `om_write_guard` 暂停并持久化 Checkpoint，前端弹出审批卡片展示完整 JSON 参数：
  - 选择 **「允许执行」**：真正写入 OpenMetadata（刷新 `http://localhost:8585` 可立即看到新描述）；
  - 选择 **「拒绝执行」**：取消写操作，OpenMetadata 零改动；
  - 输入修改建议：退回模型重新规划（新写操作仍需重新审批）。

---

## 9. 进阶配置

### 9.1 开启 `nl2sql` 真库执行（默认仅生成并校验 SQL）

[`examples/om-semantic.yaml`](../../../examples/om-semantic.yaml) 默认运行在**纯 SQL 生成+校验模式**（无需配置真实业务库连接）。如需同时连库执行查询并导出 CSV 产物，在配置文件的 `plugins.config` 下取消 `nl2sql` 段落注释并填入目标库信息：

```yaml
plugins:
  config:
    nl2sql:
      model: primary
      nodes:
      - perceptor
      - generator
      - validator
      - reflector
      - executor
      - selector
      database:
        db_id: enterprise_aml_dw
        dialect: postgres        # sqlite | mysql | postgres | hive | spark | trino
        engine: gaussvector      # sqlite | mysql | gaussvector | spark | hive | mcp
        host: $env{DB_HOST}
        port: 5432
        user: $env{DB_USER}
        password: $env{DB_PASSWORD}
        database: $env{DB_NAME}
```

### 9.2 `om-semantic` 可调参数

位于配置文件的 `plugins.config.om-semantic` 下：

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `server_names` | `["om", "openmetadata"]` | 识别为 OpenMetadata 的 MCP 服务名列表 |
| `write_tool_prefixes` | `["create_", "patch_", "update_", "delete_", "put_", "remove_", "drop_"]` | 判定为写操作的工具名前缀（同时作用于子代理只读拦截与 HITL 审批） |
| `write_tools` | `[]` | 额外显式指定需要 HITL 审批的工具名 |
| `require_semantic_evidence` | `true` | 调用 `nl2sql` 前是否强制要求本会话已从 OpenMetadata 召回表结构 |

### 9.3 会话产物位置

每次对话的语义层与查询产物保存在当前会话目录（默认 `~/.dataagent/outputs/<user>/<thread_id>/`）：

- `om_semantic/evidence.jsonl`：自动采集的 OpenMetadata 只读工具返回记录
- `om_semantic/curated_context.json`：经模型整理的结构化表、Join、口径与 SQL 规则
- `nl2sql/<query_id>.csv` 与 `.meta.json`：开启真库执行后的查询快照

---

## 10. 常见问题排查与环境清理

| 现象 | 原因与处理 |
| --- | --- |
| `docker compose up` 后 `openmetadata-server` 一直重启 | 多为 Docker 内存不足导致 Elasticsearch 或迁移容器 OOM，建议调大 Docker 内存至 6–8 GB 后重试。 |
| `seed_aml_ontology.py` 报连接拒绝或认证失败 | 确认 `curl http://localhost:8586/healthcheck` 已返回 `200`；若修改过默认密码，改用 `--token <JWT>` 运行。 |
| DataAgent `/ready` 返回 `503`，日志出现 `MCP discovery failed` | 检查 `OPENMETADATA_MCP_URL`（本地默认 `http://localhost:8585/mcp`）、JWT Token 是否有效，以及 `type`（`http` vs `sse`）是否正确。 |
| 报错 `MCP returned a tool name outside [A-Za-z0-9_-]{1,64}` | 拼接后的工具全名超过 64 字符。将 `.mcp.yaml` 中的服务名缩短为 `om`。 |
| 报错 `missing environment variable OPENMETADATA_...` | 检查 `.env` 是否已配置对应变量；独立运行 `dataagent serve` 时需传 `--env-file .env` 或在终端 `export`。 |
| `nl2sql` 提示 `No OpenMetadata table schemas have been recalled` | 触发了语义优先闸门（`require_semantic_evidence: true`）。先让 `om-explorer` 查询目标表详情，或调用 `om-semantic__save_semantic_context` 后再生成 SQL。 |
| 修改插件文件后何时生效 | 修改 `.mcp.yaml`、提示词、Hook 或 Python 代码后，下一轮新对话会自动按 SHA-256 指纹热刷新；修改 `.env` 环境变量或 `models`/`server` 配置需重启后端。 |

### 运行自动化验证测试

无需真实大模型和 OpenMetadata 容器，即可一键验证插件装配、只读隔离、HITL 审批与 B1 NL2SQL 桥接链路：

```bash
uv run pytest -q tests/test_om_semantic_plugin.py
```

### 停止与清理本地 OpenMetadata

```bash
# 仅停止容器（保留 MySQL / Elasticsearch 中已导入的 AML 数据）
docker compose -f docker-compose.yml down

# 彻底停止并清空所有数据卷（下次启动需重新运行 seed_aml_ontology.py）
docker compose -f docker-compose.yml down -v
```

---

## 相关文档

- 本地 OpenMetadata 编排文件：[`docker-compose.yml`](../../../docker-compose.yml)
- AML 本体演示数据导入脚本：[`seed_aml_ontology.py`](../../../seed_aml_ontology.py)
- 插件源码与设计说明：[`plugins/om-semantic/README.md`](../../../plugins/om-semantic/README.md)
- 示例产品配置：[`examples/om-semantic.yaml`](../../../examples/om-semantic.yaml)
- 英文架构汇报 PPT：[`docs/presentations/om-semantic-architecture.pptx`](../../presentations/om-semantic-architecture.pptx)
- DataAgent MCP 配置参考：[`docs/zh/reference/mcp-configuration.md`](../reference/mcp-configuration.md)
