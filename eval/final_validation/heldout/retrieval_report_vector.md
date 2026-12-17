# Retrieval benchmark

- dataset: `eval\heldout_questions.jsonl`
- dataset_sha256: `5908f347cb22eb73`
- collection: `grantpilot_minilm_final_v1`
- indexed_chunks: `1450`
- embedding_model: `sentence-transformers/all-MiniLM-L6-v2`
- top_k: `5`
- mode: `vector`
- run_at: `2026-12-17T14:53:00+00:00`

## Results (chunk-level, answerable questions only)

| scope | questions | answerable | recall@1 | recall@3 | recall@5 | mrr | page_recall@5 |
|---|---|---|---|---|---|---|---|
| **overall** | 37 | 32 | 0.219 | 0.312 | 0.438 | 0.297 | 0.469 |
| general | 12 | 12 | 0.417 | 0.500 | 0.583 | 0.479 | 0.583 |
| eligibility | 4 | 4 | 0.000 | 0.250 | 0.750 | 0.250 | 1.000 |
| dates_budgets | 4 | 4 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| technical | 9 | 9 | 0.111 | 0.222 | 0.333 | 0.194 | 0.333 |
| multi_passage | 3 | 3 | 0.333 | 0.333 | 0.333 | 0.333 | 0.333 |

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

- `hld-01` (technical): top-1 = cluster5.pdf p.86
- `hld-04` (dates_budgets): top-1 = cluster5.pdf p.146
- `hld-05` (technical): top-1 = cluster5.pdf p.298
- `hld-06` (eligibility): top-1 = cluster5.pdf p.224
- `hld-07` (technical): top-1 = cluster5.pdf p.134
- `hld-08` (dates_budgets): top-1 = cluster5.pdf p.146
- `hld-09` (general): top-1 = cluster5.pdf p.145
- `hld-10` (technical): top-1 = cluster5.pdf p.117
- `hld-11` (general): top-1 = general_annexes.pdf p.34
- `hld-12` (general): top-1 = general_annexes.pdf p.32
- `hld-13` (dates_budgets): top-1 = cluster5.pdf p.289
- `hld-14` (technical): top-1 = cluster5.pdf p.7
- `hld-16` (general): top-1 = general_intro.pdf p.1
- `hld-17` (technical): top-1 = cluster5.pdf p.6
- `hld-20` (dates_budgets): top-1 = cluster5.pdf p.27
- `hld-21` (general): top-1 = cluster5.pdf p.191
- `hld-31` (multi_passage): top-1 = cluster5.pdf p.346
- `hld-32` (multi_passage): top-1 = cluster5.pdf p.345

Recall@k: share of a question's evidence items with at least one containing chunk in the top k (1/0 for `match: any`). MRR: mean of 1/rank of the first chunk containing any evidence (0 if not in the top 5). page_recall uses (document, page) instead of chunk IDs, as a diagnostic.
