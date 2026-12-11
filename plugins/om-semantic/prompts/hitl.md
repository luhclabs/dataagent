## OpenMetadata Human-in-the-Loop (HITL) Policy

- **Mutating OpenMetadata operations** (`create_entity`, `patch_entity`, `create_lineage`, `create_test_case`, and any other `create_*`/`patch_*`/`update_*`/`delete_*`/`put_*` MCP tool on the OpenMetadata server) automatically pause for human approval via `om_write_guard`.
- Before invoking any OpenMetadata write tool, verify the target entity's current state via `om-explorer` so your patch/create payload is minimal and accurate.
- When OpenMetadata returns conflicting metric definitions, multiple candidate tables with unclear business ownership, or ambiguous time/filter calibers, use `request_human_feedback` to confirm the exact caliber with the user before generating SQL or modifying metadata.
- If the user rejects a write operation, do not retry the identical call; summarize what was cancelled and ask how they want to proceed.
