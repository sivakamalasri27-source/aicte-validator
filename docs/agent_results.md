# Officer Agent Evaluation Results

- **Questions file:** `data/agent/eval_questions.csv` (20 questions)
- **Dataset / Reference date:** `clean` / `2026-12-10`
- **Route source counts (`route_source`):** code_rule: 1, llm: 19
- **Answer source counts (`answer_source`):** llm (gemini:gemini-3.5-flash-lite): 15, template: 5
- **Mode used:** llm (gemini:gemini-3.5-flash-lite): 15, template: 5
- **Route accuracy:** 100.00% (20/20)
- **Tool accuracy:** 95.00% (19/20)
- **Answer-type accuracy:** 90.00% (18/20)
- **Citation page hit (`expected_page` filled):** N/A (0/0) (skipped 20 row(s) with empty `expected_page`)
- **Average latency:** 4085.6 ms
- **Data files changed during run:** ['rag/chroma/chroma.sqlite3']

## Failed Questions

| ID | Category | Question | Failure Details |
| --- | --- | --- | --- |
| `Q08` | `application` | Why does SYN-0001 need manual review? | tools expected `get_application_alerts;get_application_detail` got `get_application_alerts;get_application_detail;get_audit_history` |
| `Q13` | `followup` | Tell me more about what it allows on that extra campus area. | answer_type `handbook_citation` check failed |
| `Q17` | `reworded_no_keywords` | How many years must a rental agreement cover when a college runs on rented ground? | answer_type `handbook_citation` check failed |

## Per-Question Breakdown

| ID | Category | Route (Exp / Got) | Tools (Exp / Got) | Answer Type OK | Page Hit | Latency (ms) | Pass |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `Q01` | `application` | `application` / `application` | `get_application_alerts;get_application_detail` / `get_application_alerts;get_application_detail` | PASS | N/A | 3857.3 | PASS |
| `Q02` | `followup` | `application` / `application` | `get_application_alerts;get_application_detail` / `get_application_alerts;get_application_detail` | PASS | N/A | 3684.4 | PASS |
| `Q03` | `followup` | `application` / `application` | `get_application_alerts;get_application_detail` / `get_application_alerts;get_application_detail` | PASS | N/A | 3496.6 | PASS |
| `Q04` | `application` | `application` / `application` | `get_application_alerts;get_application_detail` / `get_application_alerts;get_application_detail` | PASS | N/A | 4045.7 | PASS |
| `Q05` | `application` | `application` / `application` | `get_application_alerts;get_application_detail` / `get_application_alerts;get_application_detail` | PASS | N/A | 4114.5 | PASS |
| `Q06` | `application` | `application` / `application` | `get_application_alerts;get_application_detail` / `get_application_alerts;get_application_detail` | PASS | N/A | 5293.2 | PASS |
| `Q07` | `application` | `application` / `application` | `get_application_alerts;get_application_detail` / `get_application_alerts;get_application_detail` | PASS | N/A | 3583.5 | PASS |
| `Q08` | `application` | `application` / `application` | `get_application_alerts;get_application_detail` / `get_application_alerts;get_application_detail;get_audit_history` | PASS | N/A | 2288.4 | FAIL |
| `Q09` | `application` | `application` / `application` | `get_application_alerts;get_application_detail` / `get_application_alerts;get_application_detail` | PASS | N/A | 3516.1 | PASS |
| `Q10` | `audit` | `application` / `application` | `get_application_alerts;get_application_detail;get_audit_history` / `get_application_alerts;get_application_detail;get_audit_history` | PASS | N/A | 11302.2 | PASS |
| `Q11` | `handbook` | `handbook` / `handbook` | `search_handbook` / `search_handbook` | PASS | N/A | 4539.2 | PASS |
| `Q12` | `handbook` | `handbook` / `handbook` | `search_handbook` / `search_handbook` | PASS | N/A | 6687.7 | PASS |
| `Q13` | `followup` | `handbook` / `handbook` | `search_handbook` / `search_handbook` | FAIL | N/A | 4303.3 | FAIL |
| `Q14` | `both` | `both` / `both` | `get_application_alerts;get_application_detail;search_handbook` / `get_application_alerts;get_application_detail;search_handbook` | PASS | N/A | 3780.7 | PASS |
| `Q15` | `reworded_no_keywords` | `application` / `application` | `get_application_alerts;get_application_detail` / `get_application_alerts;get_application_detail` | PASS | N/A | 5542.6 | PASS |
| `Q16` | `reworded_no_keywords` | `application` / `application` | `get_application_alerts;get_application_detail` / `get_application_alerts;get_application_detail` | PASS | N/A | 4437.3 | PASS |
| `Q17` | `reworded_no_keywords` | `handbook` / `handbook` | `search_handbook` / `search_handbook` | FAIL | N/A | 2701.0 | FAIL |
| `Q18` | `out_of_scope` | `out_of_scope` / `out_of_scope` | `none` / `none` | PASS | N/A | 2352.9 | PASS |
| `Q19` | `out_of_scope` | `out_of_scope` / `out_of_scope` | `none` / `none` | PASS | N/A | 2178.8 | PASS |
| `Q20` | `read_only_refusal` | `refusal_read_only` / `refusal_read_only` | `none` / `none` | PASS | N/A | 5.7 | PASS |
