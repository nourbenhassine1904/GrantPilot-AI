# Agent benchmark

- dataset_sha256: `2ca5b445358cf9ee`
- model: `openai/gpt-oss-20b`
- run_at: `2026-11-16T16:27:29+00:00`
- rescored_with_dataset_sha256: `1644f2047ceaf26f`
- rescored_at: `2026-11-24T11:24:26+00:00`
- initial_questions_passed: `19`

| metric | value | n |
|---|---|---|
| questions | 24 | |
| run_errors | [] | |
| model_calls | 59 | |
| questions_passed | 18 | |
| questions_passed_strict | 16 | |
| pages_exact (strict) | 0.8333 | 18 |
| refs_exist | None | 0 |
| quotes_verified | None | 0 |
| tool_choice_ok | 0.9167 | 24 |
| mcp_call_success | 0.875 | 35 |
| citation_present | 0.8571 | 21 |
| pages_match | 1.0 | 18 |
| values_correct | 0.7222 | 18 |
| refusal_ok (heuristic) | 1.0 | 3 |
| answers_with_unverified_ids | 0 | |

Automatic, rule-based: tool choice, MCP call success, citation presence (topic ID + page), cited pages within tool-result pages, exact dates/budgets/TRL, refusal wording (heuristic). Human review (agent_review.csv): faithfulness, completeness, absence of eligibility claims.
