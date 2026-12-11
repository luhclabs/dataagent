"""Session-scoped OpenMetadata semantic evidence store and NL2SQL context compiler."""

from __future__ import annotations

import json
import re
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from langchain_core.messages import ToolMessage
from langgraph.types import Command

_EVIDENCE_DIR = "om_semantic"
_EVIDENCE_LOG = "evidence.jsonl"
_CURATED_FILE = "curated_context.json"
_MAX_NOTE_CHARS = 2400

_CONTEXT_TOOLS = frozenset(
    {
        "ontology_describe",
        "company_context",
        "get_persona_context",
        "get_user_context",
        "find_context",
        "get_concept_context",
        "describe_entity_type",
        "root_cause_analysis",
        "get_test_definitions",
    }
)


def evidence_dir(context: Any) -> Path:
    """Return `<session.outputs>/om_semantic`, creating it if absent."""
    outputs = getattr(getattr(context, "session", None), "outputs", None)
    if outputs is None:
        raise ValueError("om-semantic requires a session outputs directory")
    path = Path(outputs) / _EVIDENCE_DIR
    path.mkdir(parents=True, exist_ok=True)
    return path


def _extract_raw_content(result: Any, tool_call_id: str | None = None) -> tuple[bool, Any]:
    """Return `(is_error, payload)` from a ToolMessage or Command tool return value."""
    message: ToolMessage | None = None
    if isinstance(result, ToolMessage):
        message = result
    elif isinstance(result, Command) and isinstance(result.update, Mapping):
        for candidate in result.update.get("messages") or ():
            if isinstance(candidate, ToolMessage) and (
                tool_call_id is None or candidate.tool_call_id == tool_call_id
            ):
                message = candidate
                break
    if message is None:
        return False, result
    if getattr(message, "status", None) == "error":
        return True, message.content
    return False, message.content


def parse_tool_payload(content: Any) -> Any:
    """Best-effort decode of MCP ToolMessage content (JSON string or text blocks)."""
    if isinstance(content, (dict, list)):
        # LangChain MCP adapters often wrap output as [{"type": "text", "text": "..."}].
        if isinstance(content, list) and content and all(isinstance(item, dict) for item in content):
            text_parts = [
                str(item.get("text", ""))
                for item in content
                if item.get("type") == "text" and isinstance(item.get("text"), str)
            ]
            if text_parts:
                combined = "\n".join(text_parts).strip()
                parsed = _try_json(combined)
                return parsed if parsed is not None else combined
        return content
    if isinstance(content, str):
        parsed = _try_json(content.strip())
        return parsed if parsed is not None else content
    return content


def _try_json(text: str) -> Any | None:
    if not text:
        return None
    if not (
        (text.startswith("{") and text.endswith("}"))
        or (text.startswith("[") and text.endswith("]"))
    ):
        return None
    try:
        return json.loads(text)
    except ValueError:
        return None


def append_om_evidence(
    context: Any,
    *,
    tool_name: str,
    full_tool_name: str,
    args: Mapping[str, Any],
    result: Any,
    tool_call_id: str | None = None,
) -> bool:
    """Append a normalized OpenMetadata tool observation to the session evidence log."""
    is_error, raw = _extract_raw_content(result, tool_call_id=tool_call_id)
    if is_error:
        return False
    payload = parse_tool_payload(raw)
    record = {
        "recorded_at_ns": time.time_ns(),
        "tool": tool_name,
        "full_tool": full_tool_name,
        "args": dict(args or {}),
        "payload": payload,
    }
    path = evidence_dir(context) / _EVIDENCE_LOG
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
    return True


def read_om_evidence(context: Any) -> list[dict[str, Any]]:
    """Read all captured OpenMetadata records in chronological order."""
    path = evidence_dir(context) / _EVIDENCE_LOG
    if not path.is_file():
        return []
    records = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if isinstance(item, dict):
            records.append(item)
    records.sort(key=lambda item: item.get("recorded_at_ns", 0))
    return records


def save_curated_context(
    context: Any,
    *,
    tables: Sequence[Mapping[str, Any]] | None = None,
    joins: Sequence[str | Sequence[str]] | None = None,
    business_definitions: Sequence[str] | None = None,
    ontology_notes: str | None = None,
    sql_rules: str | None = None,
    replace: bool = False,
) -> dict[str, Any]:
    """Merge or replace curated OpenMetadata semantic context for NL2SQL."""
    path = evidence_dir(context) / _CURATED_FILE
    existing: dict[str, Any] = {}
    if not replace and path.is_file():
        try:
            existing = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            existing = {}

    stored_tables: dict[str, dict[str, Any]] = dict(existing.get("tables") or {})
    for table in tables or ():
        normalized = _normalize_curated_table(table)
        if normalized is not None:
            name, info = normalized
            stored_tables[name] = info

    stored_joins: list[list[str]] = list(existing.get("joins") or [])
    for join in joins or ():
        pair = _normalize_join(join)
        if pair is not None and list(pair) not in stored_joins:
            stored_joins.append(list(pair))

    stored_defs: list[str] = list(existing.get("business_definitions") or [])
    for definition in business_definitions or ():
        text = str(definition).strip()
        if text and text not in stored_defs:
            stored_defs.append(text)

    stored_notes = existing.get("ontology_notes") or ""
    if ontology_notes is not None and ontology_notes.strip():
        stored_notes = (
            ontology_notes.strip()
            if replace or not stored_notes
            else f"{stored_notes}\n\n{ontology_notes.strip()}"
        )

    stored_rules = existing.get("sql_rules") or ""
    if sql_rules is not None and sql_rules.strip():
        stored_rules = (
            sql_rules.strip()
            if replace or not stored_rules
            else f"{stored_rules}\n{sql_rules.strip()}"
        )

    payload = {
        "updated_at_ns": time.time_ns(),
        "tables": stored_tables,
        "joins": stored_joins,
        "business_definitions": stored_defs,
        "ontology_notes": stored_notes,
        "sql_rules": stored_rules,
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload


def read_curated_context(context: Any) -> dict[str, Any]:
    """Read the session's curated semantic context if present."""
    path = evidence_dir(context) / _CURATED_FILE
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _normalize_curated_table(entry: Mapping[str, Any]) -> tuple[str, dict[str, Any]] | None:
    if not isinstance(entry, Mapping):
        return None
    name = str(entry.get("name") or entry.get("table") or entry.get("fullyQualifiedName") or "").strip()
    if not name:
        return None
    raw_columns = entry.get("columns") or {}
    columns: dict[str, dict[str, Any]] = {}
    if isinstance(raw_columns, Mapping):
        for col_name, col_meta in raw_columns.items():
            if isinstance(col_meta, Mapping):
                columns[str(col_name)] = _normalize_column_meta(col_meta)
            else:
                columns[str(col_name)] = {"value_type": str(col_meta or ""), "description": ""}
    elif isinstance(raw_columns, list):
        for col in raw_columns:
            if isinstance(col, Mapping) and col.get("name"):
                columns[str(col["name"])] = _normalize_column_meta(col)
    if not columns:
        return None
    return name, {
        "fqn": str(entry.get("fqn") or entry.get("fullyQualifiedName") or name),
        "description": str(entry.get("description") or "").strip(),
        "tags": _extract_tag_names(entry.get("tags")),
        "columns": columns,
    }


def _normalize_column_meta(col: Mapping[str, Any]) -> dict[str, Any]:
    dtype = str(
        col.get("value_type")
        or col.get("dataTypeDisplay")
        or col.get("dataType")
        or col.get("type")
        or ""
    ).strip()
    desc = str(col.get("description") or "").strip()
    constraint = str(col.get("constraint") or "").strip()
    tags = _extract_tag_names(col.get("tags"))
    parts = [part for part in (desc, f"constraint={constraint}" if constraint else "", f"tags={','.join(tags)}" if tags else "") if part]
    meta: dict[str, Any] = {
        "value_type": dtype or "TEXT",
        "description": "; ".join(parts),
    }
    examples = col.get("example_values") or col.get("sample_values")
    if isinstance(examples, list) and examples:
        meta["example_values"] = [str(item) for item in examples[:5]]
    return meta


def _extract_tag_names(raw: Any) -> list[str]:
    if not isinstance(raw, list):
        return []
    names = []
    for item in raw:
        if isinstance(item, str) and item.strip():
            names.append(item.strip())
        elif isinstance(item, Mapping):
            fqn = str(item.get("tagFQN") or item.get("name") or "").strip()
            if fqn:
                names.append(fqn)
    return list(dict.fromkeys(names))


def _normalize_join(join: Any) -> tuple[str, str] | None:
    if isinstance(join, (list, tuple)) and len(join) == 2:
        left, right = str(join[0]).strip(), str(join[1]).strip()
        return (left, right) if left and right else None
    if isinstance(join, str) and "=" in join:
        left, right = join.split("=", 1)
        left, right = left.strip(), right.strip()
        return (left, right) if left and right else None
    return None


def _short_table_name(fqn: str, fallback: str = "") -> str:
    """Turn OpenMetadata FQN `service.db.schema.table` into concise `schema.table` or `table`."""
    parts = [part.strip('"') for part in fqn.split(".") if part.strip()]
    if len(parts) >= 2:
        return ".".join(parts[-2:])
    return fallback or fqn


def _iter_table_candidates(payload: Any):
    """Yield dict objects inside an OpenMetadata MCP response that look like Table entities."""
    if isinstance(payload, list):
        for item in payload:
            yield from _iter_table_candidates(item)
        return
    if not isinstance(payload, Mapping):
        return
    if isinstance(payload.get("columns"), list) and (
        payload.get("fullyQualifiedName") or payload.get("name")
    ):
        yield payload
    for key in ("entity", "table", "data", "result", "results", "hits", "entities", "tables", "nodes"):
        nested = payload.get(key)
        if isinstance(nested, (Mapping, list)):
            yield from _iter_table_candidates(nested)


def _extract_lineage_edges(payload: Any) -> list[dict[str, str]]:
    """Extract readable upstream/downstream lineage edges from OpenMetadata lineage JSON."""
    if not isinstance(payload, Mapping):
        return []
    edges: list[dict[str, str]] = []
    nodes_by_id: dict[str, str] = {}
    for node in payload.get("nodes") or ():
        if isinstance(node, Mapping) and node.get("id"):
            nodes_by_id[str(node["id"])] = str(
                node.get("fullyQualifiedName") or node.get("name") or node["id"]
            )
    entity = payload.get("entity")
    if isinstance(entity, Mapping) and entity.get("id"):
        nodes_by_id[str(entity["id"])] = str(
            entity.get("fullyQualifiedName") or entity.get("name") or entity["id"]
        )
    for key in ("edges", "upstreamEdges", "downstreamEdges"):
        for edge in payload.get(key) or ():
            if not isinstance(edge, Mapping):
                continue
            src = str(edge.get("fromEntity") or edge.get("from") or "")
            dst = str(edge.get("toEntity") or edge.get("to") or "")
            if not src or not dst:
                continue
            edges.append(
                {
                    "from": nodes_by_id.get(src, src),
                    "to": nodes_by_id.get(dst, dst),
                    "description": str(edge.get("description") or "").strip(),
                }
            )
    return edges


def _extract_table_joins(table_entity: Mapping[str, Any], table_name: str) -> list[tuple[str, str]]:
    """Extract join relationships from OpenMetadata tableConstraints or joins metadata."""
    found: list[tuple[str, str]] = []
    joins = table_entity.get("joins")
    if isinstance(joins, Mapping):
        for col_join in joins.get("columnJoins") or ():
            if not isinstance(col_join, Mapping):
                continue
            col_name = str(col_join.get("columnName") or "").strip()
            for joined in col_join.get("joinedWith") or ():
                if not isinstance(joined, Mapping):
                    continue
                target = str(joined.get("fullyQualifiedName") or "").strip()
                if col_name and target:
                    target_parts = target.split(".")
                    target_ref = ".".join(target_parts[-3:]) if len(target_parts) >= 3 else target
                    found.append((f"{table_name}.{col_name}", target_ref))
    for constraint in table_entity.get("tableConstraints") or ():
        if not isinstance(constraint, Mapping):
            continue
        if str(constraint.get("constraintType") or "").upper() != "FOREIGN_KEY":
            continue
        src_cols = constraint.get("columns") or []
        ref_cols = constraint.get("referredColumns") or []
        for src_col, ref_col in zip(src_cols, ref_cols):
            src_name = str(src_col).strip()
            ref_parts = str(ref_col).strip().split(".")
            ref_name = ".".join(ref_parts[-3:]) if len(ref_parts) >= 3 else str(ref_col).strip()
            if src_name and ref_name:
                found.append((f"{table_name}.{src_name}", ref_name))
    return found


def build_semantic_bundle(
    context: Any,
    *,
    selected_tables: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Assemble normalized tables, joins, lineage, and ontology notes from session evidence."""
    tables: dict[str, dict[str, Any]] = {}
    joins: list[tuple[str, str]] = []
    lineage_edges: list[dict[str, str]] = []
    ontology_snippets: list[str] = []

    # 1. Auto-extracted OpenMetadata MCP observations (chronological; newer overwrites older).
    for record in read_om_evidence(context):
        tool = str(record.get("tool") or "")
        payload = record.get("payload")
        for entity in _iter_table_candidates(payload):
            fqn = str(entity.get("fullyQualifiedName") or "").strip()
            raw_name = str(entity.get("name") or "").strip()
            short_name = _short_table_name(fqn, raw_name) if fqn else raw_name
            normalized = _normalize_curated_table(
                {
                    "name": short_name,
                    "fqn": fqn or short_name,
                    "description": entity.get("description") or "",
                    "tags": entity.get("tags") or [],
                    "columns": entity.get("columns") or [],
                }
            )
            if normalized is not None:
                tname, info = normalized
                tables[tname] = info
                for pair in _extract_table_joins(entity, tname):
                    if pair not in joins:
                        joins.append(pair)
        if "lineage" in tool.lower():
            for edge in _extract_lineage_edges(payload):
                if edge not in lineage_edges:
                    lineage_edges.append(edge)
        if tool in _CONTEXT_TOOLS and payload:
            snippet = (
                json.dumps(payload, ensure_ascii=False, default=str)
                if not isinstance(payload, str)
                else payload
            ).strip()
            if snippet:
                if len(snippet) > _MAX_NOTE_CHARS:
                    snippet = snippet[:_MAX_NOTE_CHARS] + "...(truncated)"
                ontology_snippets.append(f"[{tool}] {snippet}")

    # 2. Curated semantic context (overrides auto-extracted tables of the same name).
    curated = read_curated_context(context)
    for tname, info in (curated.get("tables") or {}).items():
        if isinstance(info, Mapping) and info.get("columns"):
            tables[str(tname)] = dict(info)
    for raw_join in curated.get("joins") or ():
        pair = _normalize_join(raw_join)
        if pair is not None and pair not in joins:
            joins.append(pair)

    # 3. Optional table filtering (match by exact name, FQN, or trailing table name).
    if selected_tables:
        wanted = [item.strip() for item in selected_tables if str(item).strip()]
        filtered: dict[str, dict[str, Any]] = {}
        missing: list[str] = []
        for target in wanted:
            match = _match_table(target, tables)
            if match is None:
                missing.append(target)
            else:
                filtered[match] = tables[match]
        if missing:
            available = sorted(tables)
            raise ValueError(
                f"Missing OpenMetadata schema for requested tables {missing}. "
                f"Recalled tables in session: {available or '(none)'}. "
                "Call om-explorer (get_entity_details) or om-semantic__save_semantic_context first."
            )
        tables = filtered

    return {
        "tables": tables,
        "joins": joins,
        "lineage": lineage_edges,
        "business_definitions": list(curated.get("business_definitions") or []),
        "ontology_notes": str(curated.get("ontology_notes") or "").strip(),
        "ontology_snippets": ontology_snippets,
        "sql_rules": str(curated.get("sql_rules") or "").strip(),
    }


def _match_table(target: str, tables: Mapping[str, Mapping[str, Any]]) -> str | None:
    target_lower = target.lower()
    if target in tables:
        return target
    for key, info in tables.items():
        if key.lower() == target_lower:
            return key
        fqn = str(info.get("fqn") or "").lower()
        if fqn and (fqn == target_lower or fqn.endswith(f".{target_lower}")):
            return key
        if key.lower().endswith(f".{target_lower}") or target_lower.endswith(f".{key.lower()}"):
            return key
    return None


def render_schema_ddl(
    tables: Mapping[str, Mapping[str, Any]],
    joins: Sequence[tuple[str, str]] = (),
) -> str:
    """Render OpenMetadata tables and joins into clean annotated DDL for NL2SQL."""
    blocks: list[str] = []
    for table_name, meta in tables.items():
        header_comments = []
        fqn = str(meta.get("fqn") or "").strip()
        if fqn and fqn != table_name:
            header_comments.append(f"-- FQN: {fqn}")
        desc = _single_line(str(meta.get("description") or ""))
        if desc:
            header_comments.append(f"-- Description: {desc}")
        tags = meta.get("tags") or []
        if tags:
            header_comments.append(f"-- Tags: {', '.join(tags)}")
        col_lines = []
        columns = meta.get("columns") or {}
        for col_name, col_meta in columns.items():
            dtype = str(col_meta.get("value_type") or "TEXT").strip() or "TEXT"
            col_desc = _single_line(str(col_meta.get("description") or ""))
            examples = col_meta.get("example_values") or []
            comment_parts = []
            if col_desc:
                comment_parts.append(col_desc)
            if examples:
                comment_parts.append(f"examples: {', '.join(map(str, examples))}")
            suffix = f" -- {'; '.join(comment_parts)}" if comment_parts else ""
            col_lines.append(f"  {col_name} {dtype},{suffix}")
        if col_lines:
            # Remove trailing comma before comment on last column line.
            col_lines[-1] = re.sub(r",(\s*(?:--.*)?)$", r"\1", col_lines[-1])
        body = "\n".join(col_lines)
        block = "\n".join([*header_comments, f"CREATE TABLE {table_name} (\n{body}\n);"])
        blocks.append(block)
    if joins:
        join_lines = [f"-- {left} = {right}" for left, right in joins]
        blocks.append("-- Known join relationships:\n" + "\n".join(join_lines))
    return "\n\n".join(blocks)


def render_evidence_text(
    bundle: Mapping[str, Any],
    *,
    extra_evidence: str = "",
) -> str:
    """Assemble business definitions, ontology context, and lineage into NL2SQL evidence."""
    sections: list[str] = []
    if extra_evidence.strip():
        sections.append(f"## Task-specific business context\n{extra_evidence.strip()}")
    defs = bundle.get("business_definitions") or []
    if defs:
        sections.append(
            "## OpenMetadata business definitions & metric calibers\n"
            + "\n".join(f"- {item}" for item in defs)
        )
    notes = str(bundle.get("ontology_notes") or "").strip()
    if notes:
        sections.append(f"## Ontology & domain notes\n{notes}")
    lineage = bundle.get("lineage") or []
    if lineage:
        lines = [
            f"- {edge['from']} -> {edge['to']}"
            + (f" ({edge['description']})" if edge.get("description") else "")
            for edge in lineage[:25]
        ]
        sections.append("## Table lineage\n" + "\n".join(lines))
    snippets = bundle.get("ontology_snippets") or []
    if snippets:
        # Keep the most recent snippets to avoid blowing up NL2SQL prompt context.
        sections.append(
            "## Captured OpenMetadata semantic context\n" + "\n\n".join(snippets[-4:])
        )
    return "\n\n".join(sections)


def _single_line(text: str) -> str:
    return " ".join(text.split())
