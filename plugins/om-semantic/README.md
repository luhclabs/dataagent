# `om-semantic` 插件（路线 A + B1：OpenMetadata MCP 语义层 + NL2SQL 桥接）

将 **OpenMetadata MCP** 封装为 DataAgent 的 **Ontology 语义层**，同时通过 `nl2sql` 的 `run_hooks.before_run`（路线 B1）把 OpenMetadata 召回的表结构、关联关系与业务口径直接注入内置 `nl2sql` 工作流，**无需部署额外的 `/api/semantic/v1` 中间服务**。

## 包含能力

### 路线 A：OpenMetadata Ontology 语义层与治理闭环
- **只读语义召回子代理 `om-explorer`**（[subagents/om-explorer.yaml](subagents/om-explorer.yaml)）：
  - 自动继承已发现的 OpenMetadata MCP 工具（兼容不同版本 OpenMetadata 工具集）；
  - 通过 `before_tool` 钩子 `enforce_readonly_in_explorer` 强制拦截所有写工具，隔离探索上下文；
  - 通过 `after_tool` 钩子 `capture_om_evidence` 自动将 OpenMetadata 返回的表结构、血缘、本体/概念上下文落盘到当前会话的 `<outputs>/om_semantic/evidence.jsonl`。
- **写操作原生 HITL 审批 `om_write_guard`**（[hitl/write_guard.py](hitl/write_guard.py)）：
  - 在 `before_tool` 拦截所有 OpenMetadata 写操作（`create_*`、`patch_*`、`update_*`、`delete_*`、`put_*` 等，如 `create_entity`、`patch_entity`、`create_lineage`、`create_test_case`），弹出人工确认后再执行；
  - 同时启用原生 `request_human_feedback` 工具，支持口径歧义时主动向用户澄清。
- **语义上下文整理工具**（[tools/semantic_context.py](tools/semantic_context.py)）：
  - `om-semantic__save_semantic_context`：沉淀结构化的表、字段、Join、业务口径与 SQL 规则；
  - `om-semantic__inspect_semantic_context`：查看当前会话已召回的语义层快照。
- **本体与治理 SOP Skill**：[skills/ontology-semantic-workflow/SKILL.md](skills/ontology-semantic-workflow/SKILL.md)。

### 路线 B1：NL2SQL `before_run` 语义桥接
- 通过 [config.yaml](config.yaml)（`defaults_file`）自动向内置 `nl2sql` 注册 `before_run` 钩子 `hooks/nl2sql_bridge.py:prepare_nl2sql_input`。
- 自动合并会话中的 `curated_context.json` 与 `evidence.jsonl`，组装 `schema`、`schema_str`（带 FQN/注释/标签/Join 的 DDL）、`joins` 和 `evidence`（业务口径/本体说明/血缘），直接覆盖 `PerceptorNode`，完全绕开传统 `settings.semantic` 服务。
- 默认 `nl2sql` 以**纯生成+校验+反思模式**运行（不需要先配数据库连接）；在你的配置中覆盖 `plugins.config.nl2sql.database` 和 `nodes` 即可一键开启真库执行。

## 快速启用

1. **配置 OpenMetadata MCP**（二选一）：
   - 方式 1（随插件启停）：复制 `.mcp.yaml.example` 为本目录的 `.mcp.yaml`；
   - 方式 2（全局共用）：将 `.mcp.yaml.example` 内容合并进 `~/.dataagent/.mcp.yaml`。
   - 注意保持服务名为短名称 `om`，确保工具全名不超过 DataAgent 的 64 字符上限。

2. **在 `.env` 填入环境变量**：
   ```dotenv
   OPENMETADATA_MCP_URL=http://你的OM地址:8585/mcp
   OPENMETADATA_TOKEN=你的JWT_Token
   ```

3. **使用示例配置启动**：
   ```bash
   uv run --no-sync --env-file .env dataagent serve --config examples/om-semantic.yaml --reload
   # 或全栈启动：
   npm run start -- --config examples/om-semantic.yaml
   ```

## 配置参数（`plugins.config.om-semantic`）

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `server_names` | `["om", "openmetadata"]` | 识别为 OpenMetadata 的 MCP 服务名列表 |
| `write_tool_prefixes` | `["create_", "patch_", "update_", "delete_", "put_", "remove_", "drop_"]` | 判定为写操作的工具名前缀（触发 HITL & 子代理只读拦截） |
| `write_tools` | `[]` | 额外显式指定需要 HITL 审批的工具名 |
| `require_semantic_evidence` | `true` | 调用 `nl2sql` 前是否强制要求已从 OpenMetadata 召回表结构 |
