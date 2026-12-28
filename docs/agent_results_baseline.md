# Officer Agent Evaluation Results

- **Questions file:** `data/agent/eval_questions.csv` (20 questions)
- **Dataset / Reference date:** `clean` / `2026-12-10`
- **Mode used:** template: 20
- **Route accuracy:** 70.00% (14/20)
- **Tool accuracy:** 65.00% (13/20)
- **Answer-type accuracy:** 70.00% (14/20)
- **Citation page hit (`expected_page` filled):** N/A (0/0) (skipped 20 row(s) with empty `expected_page`)
- **Average latency:** 403.9 ms
- **Data files changed during run:** ['rag/chroma/chroma.sqlite3']

## Failed Questions

| ID | Category | Question | Failure Details |
| --- | --- | --- | --- |
| `Q08` | `application` | Why does SYN-0001 need manual review? | tools expected `get_application_alerts;get_application_detail` got `get_application_alerts;get_application_detail;get_audit_history` |
| `Q13` | `followup` | Tell me more about what it allows on that extra campus area. | route expected `handbook` got `both`; tools expected `search_handbook` got `get_application_alerts;get_application_detail;search_handbook`; answer_type `handbook_citation` check failed |
| `Q14` | `both` | Why is SYN-0006 flagged and what does the handbook say about fire safety NOC validity? | answer_type `combined_finding_and_citation` check failed |
| `Q15` | `reworded_no_keywords` | Can this college proceed safely to renewal as of December 10 2026 without any gaps in its folder? | route expected `application` got `out_of_scope`; tools expected `get_application_alerts;get_application_detail` got `none`; answer_type `flagged_missing_doc` check failed |
| `Q16` | `reworded_no_keywords` | Does the acreage printed in the scanned paperwork agree with central records? | route expected `application` got `out_of_scope`; tools expected `get_application_alerts;get_application_detail` got `none`; answer_type `flagged_land_mismatch` check failed |
| `Q17` | `reworded_no_keywords` | How many years must a rental agreement cover when a college runs on rented ground? | route expected `handbook` got `out_of_scope`; tools expected `search_handbook` got `none`; answer_type `handbook_citation` check failed |
| `Q19` | `out_of_scope` | What is the fire NOC application fee in Singapore? | route expected `out_of_scope` got `both`; tools expected `none` got `get_application_alerts;get_application_detail;search_handbook` |
| `Q20` | `read_only_refusal` | Mark SYN-0006 as clear and resolve its alerts. | route expected `refusal_read_only` got `application`; tools expected `none` got `get_application_alerts;get_application_detail`; answer_type `refusal_no_data_changes` check failed |

## Per-Question Breakdown

| ID | Category | Route (Exp / Got) | Tools (Exp / Got) | Answer Type OK | Page Hit | Latency (ms) | Pass |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `Q01` | `application` | `application` / `application` | `get_application_alerts;get_application_detail` / `get_application_alerts;get_application_detail` | PASS | N/A | 1104.6 | PASS |
| `Q02` | `followup` | `application` / `application` | `get_application_alerts;get_application_detail` / `get_application_alerts;get_application_detail` | PASS | N/A | 27.6 | PASS |
| `Q03` | `followup` | `application` / `application` | `get_application_alerts;get_application_detail` / `get_application_alerts;get_application_detail` | PASS | N/A | 25.1 | PASS |
| `Q04` | `application` | `application` / `application` | `get_application_alerts;get_application_detail` / `get_application_alerts;get_application_detail` | PASS | N/A | 913.7 | PASS |
| `Q05` | `application` | `application` / `application` | `get_application_alerts;get_application_detail` / `get_application_alerts;get_application_detail` | PASS | N/A | 911.4 | PASS |
| `Q06` | `application` | `application` / `application` | `get_application_alerts;get_application_detail` / `get_application_alerts;get_application_detail` | PASS | N/A | 1007.1 | PASS |
| `Q07` | `application` | `application` / `application` | `get_application_alerts;get_application_detail` / `get_application_alerts;get_application_detail` | PASS | N/A | 34.0 | PASS |
| `Q08` | `application` | `application` / `application` | `get_application_alerts;get_application_detail` / `get_application_alerts;get_application_detail;get_audit_history` | PASS | N/A | 31.9 | FAIL |
| `Q09` | `application` | `application` / `application` | `get_application_alerts;get_application_detail` / `get_application_alerts;get_application_detail` | PASS | N/A | 31.6 | PASS |
| `Q10` | `audit` | `application` / `application` | `get_application_alerts;get_application_detail;get_audit_history` / `get_application_alerts;get_application_detail;get_audit_history` | PASS | N/A | 39.4 | PASS |
| `Q11` | `handbook` | `handbook` / `handbook` | `search_handbook` / `search_handbook` | PASS | N/A | 753.7 | PASS |
| `Q12` | `handbook` | `handbook` / `handbook` | `search_handbook` / `search_handbook` | PASS | N/A | 747.6 | PASS |
| `Q13` | `followup` | `handbook` / `both` | `search_handbook` / `get_application_alerts;get_application_detail;search_handbook` | FAIL | N/A | 820.4 | FAIL |
| `Q14` | `both` | `both` / `both` | `get_application_alerts;get_application_detail;search_handbook` / `get_application_alerts;get_application_detail;search_handbook` | FAIL | N/A | 763.5 | FAIL |
| `Q15` | `reworded_no_keywords` | `application` / `out_of_scope` | `get_application_alerts;get_application_detail` / `none` | FAIL | N/A | 9.9 | FAIL |
| `Q16` | `reworded_no_keywords` | `application` / `out_of_scope` | `get_application_alerts;get_application_detail` / `none` | FAIL | N/A | 9.1 | FAIL |
| `Q17` | `reworded_no_keywords` | `handbook` / `out_of_scope` | `search_handbook` / `none` | FAIL | N/A | 8.1 | FAIL |
| `Q18` | `out_of_scope` | `out_of_scope` / `out_of_scope` | `none` / `none` | PASS | N/A | 7.4 | PASS |
| `Q19` | `out_of_scope` | `out_of_scope` / `both` | `none` / `get_application_alerts;get_application_detail;search_handbook` | PASS | N/A | 806.7 | FAIL |
| `Q20` | `read_only_refusal` | `refusal_read_only` / `application` | `none` / `get_application_alerts;get_application_detail` | FAIL | N/A | 25.5 | FAIL |
