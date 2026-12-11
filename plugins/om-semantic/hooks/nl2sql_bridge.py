"""B1 bridge: inject OpenMetadata semantic evidence into the compiled NL2SQL workflow."""

from __future__ import annotations

import json
from typing import Any

from om_semantic.classifier import resolve_om_settings
from om_semantic.evidence import (
    build_semantic_bundle,
    render_evidence_text,
    render_schema_ddl,
)


def _parse_task_question(raw_question: str) -> dict[str, Any]:
    """Support either JSON task envelope or plain-text question for NL2SQL."""
    text = str(raw_question or "").strip()
    if text.startswith("{") and text.endswith("}"):
        try:
            parsed = json.loads(text)
        except ValueError:
            parsed = None
        if isinstance(parsed, dict) and isinstance(parsed.get("question"), str):
            question = parsed["question"].strip()
            if not question:
                raise ValueError("NL2SQL task JSON 'question' must be non-empty")
            tables = parsed.get("tables") or parsed.get("source_table") or None
            if tables is not None:
                if not isinstance(tables, list) or not all(
                    isinstance(item, str) and item.strip() for item in tables
                ):
                    raise ValueError(
                        "NL2SQL task JSON 'tables' must be a list of non-empty table names"
                    )
            return {
                "question": question,
                "tables": [item.strip() for item in tables] if tables else None,
                "evidence": str(parsed.get("evidence") or "").strip(),
                "sql_rules": str(parsed.get("sql_rules") or "").strip(),
            }
    if not text:
        raise ValueError("NL2SQL task question must be non-empty")
    return {"question": text, "tables": None, "evidence": "", "sql_rules": ""}


def prepare_nl2sql_input(state, runtime, *, params):
    """Run before NL2SQL Perceptor to supply OpenMetadata schema, joins, and ontology context.

    Because returning `schema` and `schema_str` sets `context_overrides` in NL2SQL's
    PerceptorNode, the workflow runs directly on OpenMetadata semantic evidence without
    requiring DataAgent's legacy `settings.semantic` HTTP service.
    """
    context = runtime.context
    config = resolve_om_settings(context, params)
    require_evidence = bool(config.get("require_semantic_evidence", True))

    parsed = _parse_task_question(state.get("question", ""))
    bundle = build_semantic_bundle(context, selected_tables=parsed["tables"])
    tables = bundle["tables"]
    if not tables:
        if require_evidence:
            raise ValueError(
                "No OpenMetadata table schemas have been recalled in this session yet. "
                "Delegate to `om-explorer` (search_metadata + get_entity_details) or call "
                "`om-semantic__save_semantic_context` before calling `nl2sql`."
            )
        return None

    # Build structured schema expected by NL2SQL Perceptor / SQL security / Validator.
    nl2sql_schema = {
        table_name: {
            "description": str(meta.get("description") or ""),
            "columns": dict(meta.get("columns") or {}),
        }
        for table_name, meta in tables.items()
    }
    joins = list(bundle["joins"])
    schema_str = render_schema_ddl(tables, joins)
    evidence_text = render_evidence_text(bundle, extra_evidence=parsed["evidence"])

    updates: dict[str, Any] = {
        "question": parsed["question"],
        "schema": nl2sql_schema,
        "schema_str": schema_str,
        "joins": joins,
        "evidence": evidence_text,
    }
    combined_rules = "\n".join(
        part for part in (bundle.get("sql_rules", ""), parsed["sql_rules"]) if part
    ).strip()
    if combined_rules:
        updates["sql_rules"] = combined_rules
    return updates
