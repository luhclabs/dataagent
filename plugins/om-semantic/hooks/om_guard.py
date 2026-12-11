"""Tool Hooks for OpenMetadata MCP read-only isolation and automatic evidence capture."""

from __future__ import annotations

import json
import logging

from langchain_core.messages import ToolMessage
from om_semantic.classifier import is_om_mcp_tool, is_om_write_tool, parse_mcp_tool_name
from om_semantic.evidence import append_om_evidence

logger = logging.getLogger(__name__)


def enforce_readonly_in_explorer(request, *, params):
    """Block mutating OpenMetadata MCP calls inside the read-only `om-explorer` subagent."""
    tool_call = request.tool_call
    tool_name = str(tool_call.get("name") or "")
    runtime_context = getattr(getattr(request, "runtime", None), "context", None)
    if is_om_write_tool(tool_name, runtime_context=runtime_context, params=params):
        return ToolMessage(
            content=json.dumps(
                {
                    "error": "readonly_subagent_blocked",
                    "tool": tool_name,
                    "message": (
                        "om-explorer is strictly read-only and cannot execute mutating "
                        "OpenMetadata tools. Return the proposed change to the root agent "
                        "so it can execute under human-in-the-loop approval."
                    ),
                },
                ensure_ascii=False,
            ),
            tool_call_id=tool_call.get("id"),
            name=tool_name,
            status="error",
        )
    return None


def capture_om_evidence(request, result, *, params):
    """Persist read-only OpenMetadata MCP results to the session evidence log for B1 NL2SQL."""
    tool_call = request.tool_call
    tool_name = str(tool_call.get("name") or "")
    runtime_context = getattr(getattr(request, "runtime", None), "context", None)
    if runtime_context is None:
        return None
    if not is_om_mcp_tool(tool_name, runtime_context=runtime_context, params=params):
        return None
    if is_om_write_tool(tool_name, runtime_context=runtime_context, params=params):
        return None
    parsed = parse_mcp_tool_name(tool_name)
    if parsed is None:
        return None
    try:
        append_om_evidence(
            runtime_context,
            tool_name=parsed.tool_name,
            full_tool_name=tool_name,
            args=tool_call.get("args") or {},
            result=result,
            tool_call_id=tool_call.get("id"),
        )
    except Exception:
        logger.warning("Failed to record OpenMetadata evidence for %s", tool_name, exc_info=True)
    return None
