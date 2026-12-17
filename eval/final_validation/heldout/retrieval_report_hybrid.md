# Retrieval benchmark

- dataset: `eval\heldout_questions.jsonl`
- dataset_sha256: `5908f347cb22eb73`
- collection: `grantpilot_minilm_final_v1`
- indexed_chunks: `1450`
- embedding_model: `sentence-transformers/all-MiniLM-L6-v2`
- top_k: `5`
- mode: `hybrid`
- run_at: `2026-12-17T15:01:46+00:00`

## Results (chunk-level, answerable questions only)

| scope | questions | answerable | recall@1 | recall@3 | recall@5 | mrr | page_recall@5 |
|---|---|---|---|---|---|---|---|
| **overall** | 37 | 32 | 0.562 | 0.844 | 0.906 | 0.728 | 0.938 |
| general | 12 | 12 | 0.667 | 0.833 | 0.917 | 0.753 | 0.917 |
| eligibility | 4 | 4 | 0.250 | 0.750 | 0.750 | 0.500 | 1.000 |
| dates_budgets | 4 | 4 | 0.500 | 0.750 | 1.000 | 0.688 | 1.000 |
| technical | 9 | 9 | 0.556 | 0.889 | 0.889 | 0.722 | 0.889 |
| multi_passage | 3 | 3 | 0.667 | 1.000 | 1.000 | 1.000 | 1.000 |

## Unanswerable questions (no relevant chunk exists)

- questions: 5 (excluded from Recall and MRR)
- abstention rate (top-1 cosine < 0.25): 0.000
- mean best vector cosine: 0.529 vs 0.663 for answerable questions


- Hybrid gate (after section filtering), unanswerable withheld: 0/5
- Hybrid gate (after section filtering), answerable withheld: 1/32

### Cosine gate (analysis only, not tuned on this set)

| threshold | unanswerable filtered | answerable wrongly filtered |
|---|---|---|
| 0.25 | 0.000 | 0.000 |
| 0.35 | 0.000 | 0.000 |
| 0.45 | 0.200 | 0.000 |
| 0.5 | 0.400 | 0.000 |
| 0.55 | 0.800 | 0.031 |
| 0.6 | 0.800 | 0.219 |
| 0.65 | 1.000 | 0.500 |

## Misses (no relevant chunk in top 5)

- `hld-06` (eligibility): top-1 = cluster5.pdf p.129
- `hld-16` (general): top-1 = cluster5.pdf p.204
- `hld-17` (technical): top-1 = cluster5.pdf p.204

Recall@k: share of a question's evidence items with at least one containing chunk in the top k (1/0 for `match: any`). MRR: mean of 1/rank of the first chunk containing any evidence (0 if not in the top 5). page_recall uses (document, page) instead of chunk IDs, as a diagnostic.
