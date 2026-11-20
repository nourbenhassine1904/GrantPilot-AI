# Agent benchmark

- dataset_sha256: `2ca5b445358cf9ee`
- model: `openai/gpt-oss-20b`
- run_at: `2026-11-16T16:27:29+00:00`

| metric | value | n |
|---|---|---|
| questions | 24 | |
| run_errors | [] | |
| model_calls | 59 | |
| tool_choice_ok | 1.0 | 24 |
| mcp_call_success | 0.875 | 35 |
| citation_present | 0.7778 | 18 |
| pages_match | 1.0 | 14 |
| values_correct | 0.8667 | 15 |
| refusal_ok (heuristic) | 0.8333 | 6 |
| answers_with_unverified_ids | 1 | |

Automatic, rule-based: tool choice, MCP call success, citation presence (topic ID + page), cited pages within tool-result pages, exact dates/budgets/TRL, refusal wording (heuristic). Human review (agent_review.csv): faithfulness, completeness, absence of eligibility claims.
