---
name: ontology-semantic-workflow
description: Standard operating procedures for using OpenMetadata MCP as an Ontology & Semantic Layer for Q&A, lineage/RCA, HITL-governed metadata changes, and NL2SQL grounded in verified OpenMetadata schemas.
---

# Ontology & Semantic Layer Workflow (OpenMetadata MCP)

Use this skill whenever the user asks about business concepts, data assets, lineage, data quality, ontology governance, or analytics queries backed by OpenMetadata.

## Playbook 1: Ontology & Business Caliber Q&A
1. Delegate to `om-explorer` to query `ontology_describe`, `company_context`, `find_context`, or `get_concept_context` depending on the question.
2. Follow up with `search_metadata` / `semantic_search` and `get_entity_details` to map abstract business concepts to concrete tables, columns, owners, and tags.
3. Answer with explicit FQN citations, owners, and verified glossary definitions. Call out any gaps in documentation.

## Playbook 2: Lineage & Root Cause Analysis (RCA)
1. Use `om-explorer` to locate the target table/dashboard/pipeline FQN via `search_metadata`.
2. Trace upstream and downstream impact using `get_entity_lineage`.
3. When investigating anomalies, broken metrics, or test failures, combine `root_cause_analysis` and `get_test_definitions`.
4. Present a clear upstream-to-downstream impact graph and actionable remediation options.

## Playbook 3: Semantic-Grounded NL2SQL (Route B1)
1. Delegate to `om-explorer` to:
   - Clarify business terms and metric formulas (`find_context` / `get_concept_context`).
   - Find candidate tables (`semantic_search` / `search_metadata`).
   - Fetch exact schemas (`get_entity_details`) and relationships (`get_entity_lineage`).
   - Call `om-semantic__save_semantic_context` with the verified tables, join keys, and business definitions.
2. If any metric definition or table choice is ambiguous, call `request_human_feedback` to confirm with the user.
3. Check cached context via `om-semantic__inspect_semantic_context` if unsure.
4. Delegate SQL generation/execution to `task(subagent_type="nl2sql")` with JSON input:
   ```json
   {
     "question": "...",
     "tables": ["schema.table_1", "schema.table_2"],
     "evidence": "Verified calibers and filters from OpenMetadata"
   }
   ```
5. Present the resulting SQL, key findings, and any generated CSV artifact path clearly.

## Playbook 4: Governed Ontology & Metadata Changes (HITL)
1. Always inspect the existing entity first using `om-explorer` (`get_entity_details`, `describe_entity_type`).
2. Prepare a minimal, well-structured payload for `create_entity`, `patch_entity`, `create_lineage`, or `create_test_case`.
3. Invoke the write tool from the root agent. The `om_write_guard` HITL policy will pause for user approval.
4. After execution, confirm the updated entity state and report the resulting FQN/change summary.
