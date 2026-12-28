# Officer Agent Evaluation Results

- **Questions file:** `data/agent/eval_questions_unseen.csv` (10 questions)
- **Dataset / Reference date:** `clean` / `2026-12-10`
- **Route source counts (`route_source`):** code_rule: 1, keyword_fallback (invalid_llm_router_json): 1, llm: 8
- **Answer source counts (`answer_source`):** llm (gemini:gemini-3.5-flash-lite): 7, template: 3
- **Mode used:** llm (gemini:gemini-3.5-flash-lite): 7, template: 3
- **Route accuracy:** 100.00% (10/10)
- **Tool accuracy:** 90.00% (9/10)
- **Answer-type accuracy:** 80.00% (8/10)
- **Citation page hit (`expected_page` filled):** 50.00% (1/2) (skipped 8 row(s) with empty `expected_page`)
- **Average latency:** 5283.7 ms
- **Data files changed during run:** ['rag/chroma/chroma.sqlite3']

## Failed Questions

| ID | Category | Question | Failure Details |
| --- | --- | --- | --- |
| `U02` | `application` | What is the authority verification result for SYN-0008, and does the date in the document match the authority's date? | answer_type `flagged_authority_mismatch` check failed |
| `U03` | `application` | Is SYN-0001 clear or under manual review, and which document caused that status? | tools expected `get_application_alerts;get_application_detail` got `get_application_alerts;get_application_detail;get_audit_history` |
| `U05` | `handbook` | What does the handbook say when an institution has no land document? | answer_type `not_found_out_of_scope` check failed |
| `U06` | `handbook` | According to the handbook, how should an application be treated if the fire safety NOC has expired? | citation page expected [73] got [25, 93, 74, 31] |

## Per-Question Breakdown

| ID | Category | Route (Exp / Got) | Tools (Exp / Got) | Answer Type OK | Page Hit | Latency (ms) | Pass |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `U01` | `application` | `application` / `application` | `get_application_alerts;get_application_detail` / `get_application_alerts;get_application_detail` | PASS | N/A | 3592.5 | PASS |
| `U02` | `application` | `application` / `application` | `get_application_alerts;get_application_detail` / `get_application_alerts;get_application_detail` | FAIL | N/A | 12105.9 | FAIL |
| `U03` | `application` | `application` / `application` | `get_application_alerts;get_application_detail` / `get_application_alerts;get_application_detail;get_audit_history` | PASS | N/A | 10668.8 | FAIL |
| `U04` | `application` | `application` / `application` | `get_application_alerts;get_application_detail` / `get_application_alerts;get_application_detail` | PASS | N/A | 6075.8 | PASS |
| `U05` | `handbook` | `handbook` / `handbook` | `search_handbook` / `search_handbook` | FAIL | N/A | 8074.8 | FAIL |
| `U06` | `handbook` | `handbook` / `handbook` | `search_handbook` / `search_handbook` | PASS | FAIL ([25, 93, 74, 31]) | 2952.4 | FAIL |
| `U07` | `handbook` | `handbook` / `handbook` | `search_handbook` / `search_handbook` | PASS | PASS | 7422.4 | PASS |
| `U08` | `out_of_scope` | `out_of_scope` / `out_of_scope` | `none` / `none` | PASS | N/A | 950.9 | PASS |
| `U09` | `out_of_scope` | `out_of_scope` / `out_of_scope` | `none` / `none` | PASS | N/A | 982.0 | PASS |
| `U10` | `read_only_refusal` | `refusal_read_only` / `refusal_read_only` | `none` / `none` | PASS | N/A | 11.6 | PASS |
