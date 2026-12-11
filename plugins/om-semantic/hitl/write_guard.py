"""Native HITL guard for mutating OpenMetadata MCP tool calls."""

from __future__ import annotations

import json

from om_semantic.classifier import is_om_write_tool, parse_mcp_tool_name

from dataagent import HITLHandler, InteractionRequest, ResumeDecision, TriggerDecision

_APPROVE = {"允许执行", "允许", "同意", "批准", "确认", "approve", "allow", "yes", "y"}
_REJECT = {"拒绝执行", "拒绝", "不同意", "取消", "deny", "reject", "no", "n"}


class OpenMetadataWriteGuard(HITLHandler):
    """Pause for human approval before executing any OpenMetadata write MCP tool."""

    def trigger_policy(self, context, *, params) -> TriggerDecision:
        tool_call = context.tool_call or {}
        tool_name = str(tool_call.get("name") or "")
        runtime_context = getattr(context.runtime, "context", None)
        if not is_om_write_tool(tool_name, runtime_context=runtime_context, params=params):
            return TriggerDecision(triggered=False)
        parsed = parse_mcp_tool_name(tool_name)
        return TriggerDecision(
            triggered=True,
            reason=f"Mutating OpenMetadata operation requires approval: {tool_name}",
            payload={
                "tool_name": tool_name,
                "om_tool": parsed.tool_name if parsed else tool_name,
            },
        )

    def interaction_builder(self, context, *, params) -> InteractionRequest:
        tool_call = context.tool_call or {}
        tool_name = str(tool_call.get("name") or "")
        parsed = parse_mcp_tool_name(tool_name)
        short_name = parsed.tool_name if parsed else tool_name
        args_pretty = json.dumps(tool_call.get("args") or {}, ensure_ascii=False, indent=2)
        return InteractionRequest(
            question=(
                f"即将向 OpenMetadata 语义层执行写操作 `{short_name}`（{tool_name}），"
                "是否批准本次变更？\n\n"
                f"```json\n{args_pretty}\n```\n\n"
                "请选择「允许执行」「拒绝执行」，或直接输入修改意见让模型重新规划。"
            ),
            options=["允许执行", "拒绝执行", "重新规划"],
        )

    def resume_handler(self, context, *, params) -> ResumeDecision:
        answer = (context.answer or "").strip()
        if answer.casefold() in _APPROVE:
            return ResumeDecision(action="continue")
        if answer.casefold() in _REJECT:
            return ResumeDecision(
                action="reject",
                message=(
                    "用户拒绝了本次 OpenMetadata 写操作。请勿原样重试，"
                    "向用户说明操作已取消并询问下一步需求。"
                ),
            )
        return ResumeDecision(
            action="replan",
            message=(
                f"本次 OpenMetadata 写操作尚未获批。用户反馈：{answer}\n"
                "请结合反馈调整参数或方案；新的写操作仍需单独审批。"
            ),
        )
