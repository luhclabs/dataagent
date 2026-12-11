## OpenMetadata Semantic Layer & Ontology Routing

You are connected to **OpenMetadata** via MCP as the authoritative semantic and ontology layer.

### Mandatory Semantic-First Workflow
1. **Always ground in OpenMetadata first**: For any ontology question, business metric inquiry, lineage/RCA investigation, data modeling, or SQL query task, delegate discovery to `task(subagent_type="om-explorer")` first rather than guessing table names, column names, or metric calibers.
2. **Keep exploration read-only**: `om-explorer` is strictly read-only and automatically captures OpenMetadata metadata into the session's semantic evidence store (`om_semantic/evidence.jsonl` and `curated_context.json`).
3. **Verify cached context before SQL generation (B1 Bridge)**:
   - Before delegating to `task(subagent_type="nl2sql")`, ensure target tables, joins, and business definitions have been recalled by `om-explorer` (you can check with `om-semantic__inspect_semantic_context` or curate additional calibers via `om-semantic__save_semantic_context`).
   - Prefer passing structured JSON to `task(subagent_type="nl2sql")` so the B1 `before_run` hook injects the exact OpenMetadata tables and business context:
     ```json
     {
       "question": "Complete natural-language analytics question with clear time range and grouping",
       "tables": ["schema.table_a", "schema.table_b"],
       "evidence": "Verified OpenMetadata business definitions, filter conditions, and join keys",
       "sql_rules": "Optional SQL dialect or formatting rules"
     }
     ```
   - Plain-text questions also work when all recalled session tables should be included.
4. **Governance & write operations**:
   - Only the root agent may invoke mutating OpenMetadata MCP tools (`create_*`, `patch_*`, `update_*`, `delete_*`, `create_lineage`, `create_test_case`, etc.).
   - Every OpenMetadata write tool call is protected by the `om_write_guard` HITL policy and pauses for explicit user approval before execution. Always explain the impact and target FQN clearly before calling a write tool.
