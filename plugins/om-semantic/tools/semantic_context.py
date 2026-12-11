"""Tools for curating and inspecting session-scoped OpenMetadata semantic context."""

from __future__ import annotations

import json
from typing import Any

from langchain.tools import ToolRuntime
from langchain_core.tools import tool
from om_semantic.evidence import build_semantic_bundle, save_curated_context

from dataagent import AgentContext


@tool
def save_semantic_context(
    runtime: ToolRuntime[AgentContext],
    tables: list[dict[str, Any]] | None = None,
    joins: list[str] | None = None,
    business_definitions: list[str] | None = None,
    ontology_notes: str | None = None,
    sql_rules: str | None = None,
    replace: bool = False,
) -> str:
    """Save curated OpenMetadata table schemas, joins, and ontology definitions for NL2SQL.

    Args:
        tables: Optional list of table objects, each with `name` (e.g. `sales.orders`),
            optional `fqn`, `description`, `tags`, and `columns` (list of `{name, type,
            description, constraint, tags, example_values}` or dict mapping column name to info).
        joins: Optional list of join equations such as `"sales.orders.customer_id = crm.customers.id"`.
        business_definitions: Optional list of glossary terms, KPI formulas, or filter calibers.
        ontology_notes: Optional free-form ontology / domain / lineage summary.
        sql_rules: Optional SQL dialect or governance rules to pass to NL2SQL.
        replace: When True, overwrite previous curated context instead of merging.
    """
    saved = save_curated_context(
        runtime.context,
        tables=tables,
        joins=joins,
        business_definitions=business_definitions,
        ontology_notes=ontology_notes,
        sql_rules=sql_rules,
        replace=replace,
    )
    return json.dumps(
        {
            "saved": True,
            "table_count": len(saved.get("tables") or {}),
            "tables": sorted((saved.get("tables") or {}).keys()),
            "join_count": len(saved.get("joins") or []),
            "business_definition_count": len(saved.get("business_definitions") or []),
        },
        ensure_ascii=False,
    )


@tool
def inspect_semantic_context(runtime: ToolRuntime[AgentContext]) -> str:
    """Inspect OpenMetadata tables, joins, lineage, and ontology context cached in this session."""
    bundle = build_semantic_bundle(runtime.context)
    summary = {
        "tables": {
            name: {
                "fqn": meta.get("fqn"),
                "description": meta.get("description"),
                "column_count": len(meta.get("columns") or {}),
                "columns": list((meta.get("columns") or {}).keys()),
            }
            for name, meta in bundle["tables"].items()
        },
        "joins": [f"{left} = {right}" for left, right in bundle["joins"]],
        "lineage_edge_count": len(bundle["lineage"]),
        "business_definitions": bundle["business_definitions"],
        "has_ontology_notes": bool(bundle["ontology_notes"]),
        "captured_context_snippets": len(bundle["ontology_snippets"]),
    }
    return json.dumps(summary, ensure_ascii=False, indent=2)
