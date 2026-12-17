# Retrieval benchmark

- dataset: `eval\heldout_questions.jsonl`
- dataset_sha256: `5908f347cb22eb73`
- collection: `grantpilot_minilm_final_v1`
- indexed_chunks: `1450`
- embedding_model: `sentence-transformers/all-MiniLM-L6-v2`
- top_k: `5`
- mode: `bm25`
- run_at: `2026-12-17T14:53:03+00:00`

## Results (chunk-level, answerable questions only)

| scope | questions | answerable | recall@1 | recall@3 | recall@5 | mrr | page_recall@5 |
|---|---|---|---|---|---|---|---|
| **overall** | 37 | 32 | 0.500 | 0.750 | 0.891 | 0.656 | 0.922 |
| general | 12 | 12 | 0.750 | 0.833 | 0.917 | 0.808 | 0.917 |
| eligibility | 4 | 4 | 0.500 | 0.500 | 0.750 | 0.562 | 1.000 |
| dates_budgets | 4 | 4 | 0.250 | 0.750 | 1.000 | 0.508 | 1.000 |
| technical | 9 | 9 | 0.333 | 0.889 | 1.000 | 0.639 | 1.000 |
| multi_passage | 3 | 3 | 0.333 | 0.333 | 0.500 | 0.417 | 0.500 |

## Unanswerable questions (no relevant chunk exists)

- questions: 5 (excluded from Recall and MRR)
- abstention rate (top-1 cosine < 0.25): 0.000
- mean best vector cosine: 0.529 vs 0.663 for answerable questions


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

- `hld-06` (eligibility): top-1 = cluster5.pdf p.4
- `hld-09` (general): top-1 = cluster5.pdf p.4
- `hld-31` (multi_passage): top-1 = cluster5.pdf p.5

Recall@k: share of a question's evidence items with at least one containing chunk in the top k (1/0 for `match: any`). MRR: mean of 1/rank of the first chunk containing any evidence (0 if not in the top 5). page_recall uses (document, page) instead of chunk IDs, as a diagnostic.
