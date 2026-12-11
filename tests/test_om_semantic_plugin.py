"""End-to-end verification for the `om-semantic` plugin (Route A + Route B1)."""

from __future__ import annotations

import json
from pathlib import Path

from conftest import ScriptedModel, call
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.tools import StructuredTool
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from dataagent import LaunchOptions, create_agent, prepare_runtime


class SharedScriptedModel(ScriptedModel):
    """ScriptedModel that preserves shared cursor across subagent `temperature` copies."""

    def model_copy(self, *args, **kwargs):
        return self

REPO_ROOT = Path(__file__).resolve().parents[1]
EXAMPLE_CONFIG = REPO_ROOT / "examples/om-semantic.yaml"


def _make_fake_om_mcp_tools(write_calls: list[dict]):
    """Build fake LangChain MCP tools matching DataAgent's `mcp__user__om__<tool>` naming."""

    def get_entity_details(entityType: str = "table", fqn: str = "") -> str:
        if fqn.endswith("orders") or "orders" in fqn:
            return json.dumps(
                {
                    "entityType": entityType,
                    "fullyQualifiedName": "pg_prod.analytics.sales.orders",
                    "name": "orders",
                    "description": "Fact table of customer orders",
                    "tags": [{"tagFQN": "Tier.Tier1"}, {"tagFQN": "Domain.Sales"}],
                    "columns": [
                        {
                            "name": "order_id",
                            "dataType": "BIGINT",
                            "constraint": "PRIMARY_KEY",
                            "description": "Unique order identifier",
                        },
                        {
                            "name": "customer_id",
                            "dataType": "BIGINT",
                            "description": "Foreign key to crm.customers",
                        },
                        {
                            "name": "amount",
                            "dataType": "DECIMAL(18,2)",
                            "description": "Order gross amount in CNY",
                        },
                        {
                            "name": "status",
                            "dataType": "VARCHAR(32)",
                            "description": "Order lifecycle status (paid, cancelled, refunded)",
                        },
                    ],
                    "tableConstraints": [
                        {
                            "constraintType": "FOREIGN_KEY",
                            "columns": ["customer_id"],
                            "referredColumns": ["pg_prod.analytics.crm.customers.customer_id"],
                        }
                    ],
                },
                ensure_ascii=False,
            )
        return json.dumps({"fullyQualifiedName": fqn, "columns": []})

    def get_entity_lineage(fqn: str = "") -> str:
        return json.dumps(
            {
                "entity": {"id": "tbl-orders", "fullyQualifiedName": "pg_prod.analytics.sales.orders"},
                "nodes": [
                    {"id": "tbl-raw", "fullyQualifiedName": "pg_prod.raw.ods_orders"},
                    {"id": "tbl-orders", "fullyQualifiedName": "pg_prod.analytics.sales.orders"},
                ],
                "edges": [
                    {
                        "fromEntity": "tbl-raw",
                        "toEntity": "tbl-orders",
                        "description": "Daily ETL cleanse",
                    }
                ],
            },
            ensure_ascii=False,
        )

    def ontology_describe() -> str:
        return json.dumps(
            {
                "objects": ["Customer", "Order"],
                "metrics": {"GMV": "SUM(orders.amount) WHERE status = 'paid'"},
            },
            ensure_ascii=False,
        )

    def patch_entity(entityType: str, fqn: str, patch: list[dict]) -> str:
        write_calls.append({"tool": "patch_entity", "entityType": entityType, "fqn": fqn, "patch": patch})
        return json.dumps({"updated": True, "fqn": fqn})

    def create_entity(entityType: str, payload: dict) -> str:
        write_calls.append({"tool": "create_entity", "entityType": entityType, "payload": payload})
        return json.dumps({"created": True, "entityType": entityType})

    return [
        StructuredTool.from_function(
            func=get_entity_details,
            name="mcp__user__om__get_entity_details",
            description="Get OpenMetadata entity details.",
        ),
        StructuredTool.from_function(
            func=get_entity_lineage,
            name="mcp__user__om__get_entity_lineage",
            description="Get OpenMetadata entity lineage.",
        ),
        StructuredTool.from_function(
            func=ontology_describe,
            name="mcp__user__om__ontology_describe",
            description="Describe OpenMetadata ontology.",
        ),
        StructuredTool.from_function(
            func=patch_entity,
            name="mcp__user__om__patch_entity",
            description="Patch an OpenMetadata entity.",
        ),
        StructuredTool.from_function(
            func=create_entity,
            name="mcp__user__om__create_entity",
            description="Create an OpenMetadata entity.",
        ),
    ]


def _prepare_om_runtime(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("DATAAGENT_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("LLM_MODEL", "test-model")
    monkeypatch.setenv("LLM_BASE_URL", "https://example.invalid/v1")
    monkeypatch.setenv("LLM_API_KEY", "test-secret")
    return prepare_runtime(
        LaunchOptions(
            cwd=tmp_path,
            config=EXAMPLE_CONFIG,
            init_home=True,
        )
    )


def test_om_semantic_example_config_resolves_dependencies_and_run_hooks(tmp_path, monkeypatch):
    runtime = _prepare_om_runtime(tmp_path, monkeypatch)
    assert runtime.settings.semantic is None
    assert "om-semantic" in runtime.settings.plugins.enabled
    assert "nl2sql" in runtime.extensions.run_hooks
    hook_specs = runtime.extensions.run_hooks["nl2sql"]
    assert any(
        binding.spec.event == "before_run"
        and binding.spec.entrypoint == "hooks/nl2sql_bridge.py:prepare_nl2sql_input"
        for binding in hook_specs
    )


async def test_om_explorer_enforces_readonly_and_captures_evidence(tmp_path, monkeypatch):
    runtime = _prepare_om_runtime(tmp_path, monkeypatch)
    write_calls: list[dict] = []
    mcp_tools = _make_fake_om_mcp_tools(write_calls)

    # Sequence:
    # 1. Root delegates to om-explorer
    # 2. om-explorer tries a mutating OM call (blocked!) + reads entity details, lineage & ontology
    # 3. om-explorer summarizes
    # 4. Root inspects cached semantic context and finishes
    model = SharedScriptedModel(
        responses=[
            call(
                "task",
                {
                    "subagent_type": "om-explorer",
                    "description": "Find orders schema, lineage, and GMV ontology definition.",
                },
            ),
            call(
                "mcp__user__om__create_entity",
                {"entityType": "glossaryTerm", "payload": {"name": "illegal_write"}},
            ),
            call(
                "mcp__user__om__get_entity_details",
                {"entityType": "table", "fqn": "pg_prod.analytics.sales.orders"},
            ),
            call(
                "mcp__user__om__get_entity_lineage",
                {"fqn": "pg_prod.analytics.sales.orders"},
            ),
            call("mcp__user__om__ontology_describe", {}),
            AIMessage(content="Recalled sales.orders schema, lineage, and GMV definition."),
            call("om-semantic__inspect_semantic_context", {}),
            AIMessage(content="Done inspecting OpenMetadata context."),
        ]
    )

    async with create_agent(
        runtime,
        model=model,
        checkpointer=InMemorySaver(),
        mcp_tools=mcp_tools,
    ) as agent:
        result = await agent.ainvoke(
            {"messages": [("user", "查一下 orders 表的定义和 GMV 口径")]},
            config={"configurable": {"thread_id": "om-readonly-test"}},
        )

    assert write_calls == [], "om-explorer must never execute mutating OpenMetadata calls"
    inspect_msg = next(
        msg
        for msg in result["messages"]
        if isinstance(msg, ToolMessage) and msg.name == "om-semantic__inspect_semantic_context"
    )
    summary = json.loads(inspect_msg.content)
    assert "sales.orders" in summary["tables"]
    assert summary["tables"]["sales.orders"]["column_count"] == 4
    assert summary["lineage_edge_count"] == 1
    assert summary["captured_context_snippets"] == 1
    assert any("sales.orders.customer_id" in join for join in summary["joins"])


async def test_root_agent_om_write_triggers_hitl_approval_and_rejection(tmp_path, monkeypatch):
    runtime = _prepare_om_runtime(tmp_path, monkeypatch)
    write_calls: list[dict] = []
    mcp_tools = _make_fake_om_mcp_tools(write_calls)

    model = SharedScriptedModel(
        responses=[
            call(
                "mcp__user__om__patch_entity",
                {
                    "entityType": "table",
                    "fqn": "pg_prod.analytics.sales.orders",
                    "patch": [{"op": "replace", "path": "/description", "value": "Updated orders"}],
                },
            ),
            AIMessage(content="Cancelled update as requested."),
            call(
                "mcp__user__om__patch_entity",
                {
                    "entityType": "table",
                    "fqn": "pg_prod.analytics.sales.orders",
                    "patch": [{"op": "replace", "path": "/description", "value": "Approved orders"}],
                },
            ),
            AIMessage(content="Updated orders description in OpenMetadata."),
        ]
    )

    config = {"configurable": {"thread_id": "om-hitl-test"}}
    async with create_agent(
        runtime,
        model=model,
        checkpointer=InMemorySaver(),
        mcp_tools=mcp_tools,
    ) as agent:
        # Turn 1: triggers HITL pause on patch_entity
        paused = await agent.ainvoke(
            {"messages": [("user", "修改 orders 表描述")]},
            config=config,
        )
        interrupts = paused.get("__interrupt__") or []
        assert len(interrupts) == 1
        payload = interrupts[0].value
        assert payload["policy_id"] == "om-semantic/om_write_guard"
        assert "patch_entity" in payload["message"]
        assert write_calls == []

        # Reject -> write must NOT run
        rejected = await agent.ainvoke(
            Command(resume={interrupts[0].id: "拒绝执行"}),
            config=config,
        )
        assert write_calls == []
        assert "Cancelled" in rejected["messages"][-1].content

        # Turn 2: approve -> write executes once
        paused2 = await agent.ainvoke(
            {"messages": [("user", "再试一次，这次我批准")]},
            config=config,
        )
        interrupts2 = paused2["__interrupt__"]
        approved = await agent.ainvoke(
            Command(resume={interrupts2[0].id: "允许执行"}),
            config=config,
        )
        assert len(write_calls) == 1
        assert write_calls[0]["fqn"] == "pg_prod.analytics.sales.orders"
        assert "Updated orders description" in approved["messages"][-1].content


async def test_b1_nl2sql_bridge_injects_om_evidence_without_semantic_service(tmp_path, monkeypatch):
    runtime = _prepare_om_runtime(tmp_path, monkeypatch)
    write_calls: list[dict] = []
    mcp_tools = _make_fake_om_mcp_tools(write_calls)

    # Sequence:
    # 1. Root calls nl2sql prematurely -> B1 hook rejects with clear guidance
    # 2. Root calls get_entity_details + save_semantic_context
    # 3. Root delegates to nl2sql with JSON payload -> Perceptor skips semantic_client,
    #    Generator emits SQL, Validator approves -> nl2sql returns JSON AIMessage with SQL
    # 4. Root replies with final SQL
    nl2sql_task_json = json.dumps(
        {
            "question": "Calculate total GMV for paid orders",
            "tables": ["sales.orders"],
            "evidence": "GMV = SUM(amount) WHERE status = 'paid'",
        },
        ensure_ascii=False,
    )
    model = SharedScriptedModel(
        responses=[
            call("task", {"subagent_type": "nl2sql", "description": "Calculate GMV"}),
            call(
                "mcp__user__om__get_entity_details",
                {"entityType": "table", "fqn": "pg_prod.analytics.sales.orders"},
            ),
            call(
                "om-semantic__save_semantic_context",
                {
                    "business_definitions": ["GMV is SUM(sales.orders.amount) where status = 'paid'"],
                    "sql_rules": "Use standard PostgreSQL syntax.",
                },
            ),
            call("task", {"subagent_type": "nl2sql", "description": nl2sql_task_json}),
            # Inside nl2sql compiled workflow: Generator response, then Validator response
            AIMessage(
                content="```sql\nSELECT SUM(amount) AS gmv FROM sales.orders WHERE status = 'paid';\n```"
            ),
            AIMessage(content='```json\n[{"id": 0, "score": 1, "issues": []}]\n```'),
            AIMessage(content="Generated SQL grounded in OpenMetadata."),
        ]
    )

    async with create_agent(
        runtime,
        model=model,
        checkpointer=InMemorySaver(),
        mcp_tools=mcp_tools,
    ) as agent:
        result = await agent.ainvoke(
            {"messages": [("user", "帮我生成计算已支付订单 GMV 的 SQL")]},
            config={"configurable": {"thread_id": "om-b1-nl2sql-test"}},
        )

    task_messages = [
        msg for msg in result["messages"] if isinstance(msg, ToolMessage) and msg.name == "task"
    ]
    assert len(task_messages) == 2

    # First nl2sql call failed cleanly because no OM schema had been recalled yet.
    first_reply = json.loads(task_messages[0].content)
    assert "No OpenMetadata table schemas" in first_reply["error"]

    # Second nl2sql call succeeded purely from OpenMetadata MCP + curated context!
    second_reply = json.loads(task_messages[1].content)
    assert second_reply["error"] is None
    assert "SELECT SUM(amount) AS gmv FROM sales.orders" in second_reply["sql"]
    assert second_reply["issues"] == []

    # Confirm the Generator LLM prompt actually received OpenMetadata's DDL & business definition.
    generator_prompt = "\n".join(
        str(getattr(msg, "content", msg)) for req in model.requests for msg in req
    )
    assert "CREATE TABLE sales.orders" in generator_prompt
    assert "Fact table of customer orders" in generator_prompt
    assert "GMV is SUM(sales.orders.amount)" in generator_prompt
