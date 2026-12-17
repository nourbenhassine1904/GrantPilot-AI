# Retrieval benchmark

- dataset: `eval\questions.jsonl`
- dataset_sha256: `1644f2047ceaf26f`
- collection: `grantpilot_minilm_final_v1`
- indexed_chunks: `1450`
- embedding_model: `sentence-transformers/all-MiniLM-L6-v2`
- top_k: `5`
- mode: `hybrid`
- run_at: `2026-12-17T15:01:40+00:00`

## Results (chunk-level, answerable questions only)

| scope | questions | answerable | recall@1 | recall@3 | recall@5 | mrr | page_recall@5 |
|---|---|---|---|---|---|---|---|
| **overall** | 65 | 58 | 0.474 | 0.681 | 0.810 | 0.644 | 0.871 |
| general | 11 | 11 | 0.364 | 0.727 | 0.909 | 0.591 | 0.909 |
| eligibility | 12 | 12 | 0.667 | 0.833 | 0.833 | 0.750 | 0.833 |
| dates_budgets | 16 | 16 | 0.500 | 0.688 | 0.812 | 0.601 | 0.938 |
| technical | 12 | 12 | 0.417 | 0.583 | 0.833 | 0.558 | 0.833 |
| multi_passage | 7 | 7 | 0.357 | 0.500 | 0.571 | 0.790 | 0.786 |

## Unanswerable questions (no relevant chunk exists)

- questions: 7 (excluded from Recall and MRR)
- abstention rate (top-1 cosine < 0.25): 0.000
- mean best vector cosine: 0.533 vs 0.662 for answerable questions


- Hybrid gate (after section filtering), unanswerable withheld: 1/7
- Hybrid gate (after section filtering), answerable withheld: 0/58

### Cosine gate (analysis only, not tuned on this set)

| threshold | unanswerable filtered | answerable wrongly filtered |
|---|---|---|
| 0.25 | 0.000 | 0.000 |
| 0.35 | 0.143 | 0.000 |
| 0.45 | 0.286 | 0.035 |
| 0.5 | 0.286 | 0.035 |
| 0.55 | 0.571 | 0.103 |
| 0.6 | 0.571 | 0.190 |
| 0.65 | 1.000 | 0.466 |

## Misses (no relevant chunk in top 5)

- `gen-09` (general): top-1 = cluster5.pdf p.99
- `eli-06` (eligibility): top-1 = cluster5.pdf p.9
- `eli-08` (eligibility): top-1 = general_annexes.pdf p.4
- `dat-01` (dates_budgets): top-1 = cluster5.pdf p.191
- `dat-03` (dates_budgets): top-1 = cluster5.pdf p.172
- `dat-14` (dates_budgets): top-1 = cluster5.pdf p.172
- `tec-06` (technical): top-1 = cluster5.pdf p.32
- `tec-09` (technical): top-1 = cluster5.pdf p.201

Recall@k: share of a question's evidence items with at least one containing chunk in the top k (1/0 for `match: any`). MRR: mean of 1/rank of the first chunk containing any evidence (0 if not in the top 5). page_recall uses (document, page) instead of chunk IDs, as a diagnostic.
