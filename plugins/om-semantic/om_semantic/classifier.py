"""Classify discovered OpenMetadata MCP tools into read-only vs write operations."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

DEFAULT_SERVER_NAMES: tuple[str, ...] = ("om", "openmetadata")
DEFAULT_WRITE_PREFIXES: tuple[str, ...] = (
    "create_",
    "patch_",
    "update_",
    "delete_",
    "put_",
    "remove_",
    "drop_",
)


@dataclass(frozen=True)
class ParsedMCPTool:
    """Normalized parts of a DataAgent MCP tool name `mcp__<scope>__<server>__<tool>`."""

    full_name: str
    scope: str
    server: str
    tool_name: str


def parse_mcp_tool_name(full_name: str) -> ParsedMCPTool | None:
    """Parse `mcp__<scope>__<server>__<tool>` into components, or return None."""
    if not isinstance(full_name, str) or not full_name.startswith("mcp__"):
        return None
    parts = full_name.split("__", 3)
    if len(parts) != 4 or any(not part for part in parts):
        return None
    return ParsedMCPTool(
        full_name=full_name,
        scope=parts[1],
        server=parts[2],
        tool_name=parts[3],
    )


def resolve_om_settings(
    runtime_context: Any = None, params: Mapping[str, Any] | None = None
) -> dict[str, Any]:
    """Read effective `om-semantic` settings from AgentContext and hook/policy params."""
    config: dict[str, Any] = {}
    if runtime_context is not None and hasattr(runtime_context, "get_plugin_config"):
        try:
            config.update(runtime_context.get_plugin_config("om-semantic") or {})
        except ValueError:
            pass
    if params:
        for key, value in params.items():
            if value is not None:
                config[key] = value
    return config


def _string_tuple(value: Any, default: Sequence[str]) -> tuple[str, ...]:
    if not isinstance(value, (list, tuple, set)):
        return tuple(default)
    items = tuple(str(item).strip().lower() for item in value if str(item).strip())
    return items or tuple(default)


def is_om_mcp_tool(
    full_name: str,
    *,
    runtime_context: Any = None,
    params: Mapping[str, Any] | None = None,
) -> bool:
    """Return True when `full_name` belongs to a configured OpenMetadata MCP server."""
    parsed = parse_mcp_tool_name(full_name)
    if parsed is None:
        return False
    config = resolve_om_settings(runtime_context, params)
    servers = _string_tuple(config.get("server_names"), DEFAULT_SERVER_NAMES)
    return parsed.server.lower() in servers


def is_om_write_tool(
    full_name: str,
    *,
    runtime_context: Any = None,
    params: Mapping[str, Any] | None = None,
) -> bool:
    """Return True when `full_name` is a mutating OpenMetadata MCP tool."""
    parsed = parse_mcp_tool_name(full_name)
    if parsed is None:
        return False
    config = resolve_om_settings(runtime_context, params)
    servers = _string_tuple(config.get("server_names"), DEFAULT_SERVER_NAMES)
    if parsed.server.lower() not in servers:
        return False
    explicit_writes = _string_tuple(config.get("write_tools"), ())
    tool_lower = parsed.tool_name.lower()
    if tool_lower in explicit_writes or full_name.lower() in explicit_writes:
        return True
    prefixes = _string_tuple(config.get("write_tool_prefixes"), DEFAULT_WRITE_PREFIXES)
    return any(tool_lower.startswith(prefix) for prefix in prefixes)
