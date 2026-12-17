# Retrieval benchmark

- dataset: `eval\questions.jsonl`
- dataset_sha256: `1644f2047ceaf26f`
- collection: `grantpilot_minilm_final_v1`
- indexed_chunks: `1450`
- embedding_model: `sentence-transformers/all-MiniLM-L6-v2`
- top_k: `5`
- mode: `vector`
- run_at: `2026-12-17T14:52:38+00:00`

## Results (chunk-level, answerable questions only)

| scope | questions | answerable | recall@1 | recall@3 | recall@5 | mrr | page_recall@5 |
|---|---|---|---|---|---|---|---|
| **overall** | 65 | 58 | 0.147 | 0.267 | 0.353 | 0.232 | 0.371 |
| general | 11 | 11 | 0.091 | 0.364 | 0.636 | 0.276 | 0.727 |
| eligibility | 12 | 12 | 0.333 | 0.667 | 0.833 | 0.533 | 0.833 |
| dates_budgets | 16 | 16 | 0.125 | 0.125 | 0.125 | 0.125 | 0.125 |
| technical | 12 | 12 | 0.083 | 0.083 | 0.083 | 0.083 | 0.083 |
| multi_passage | 7 | 7 | 0.071 | 0.071 | 0.071 | 0.143 | 0.071 |

## Unanswerable questions (no relevant chunk exists)

- questions: 7 (excluded from Recall and MRR)
- abstention rate (top-1 cosine < 0.25): 0.000
- mean best vector cosine: 0.533 vs 0.662 for answerable questions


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

- `gen-01` (general): top-1 = general_annexes.pdf p.9
- `gen-06` (general): top-1 = cluster5.pdf p.70
- `gen-07` (general): top-1 = cluster5.pdf p.99
- `gen-09` (general): top-1 = cluster5.pdf p.24
- `eli-09` (eligibility): top-1 = cluster5.pdf p.212
- `eli-10` (eligibility): top-1 = cluster5.pdf p.102
- `dat-01` (dates_budgets): top-1 = cluster5.pdf p.48
- `dat-02` (dates_budgets): top-1 = cluster5.pdf p.346
- `dat-03` (dates_budgets): top-1 = cluster5.pdf p.48
- `dat-04` (dates_budgets): top-1 = cluster5.pdf p.48
- `dat-05` (dates_budgets): top-1 = cluster5.pdf p.48
- `dat-06` (dates_budgets): top-1 = cluster5.pdf p.146
- `dat-07` (dates_budgets): top-1 = cluster5.pdf p.146
- `dat-08` (dates_budgets): top-1 = cluster5.pdf p.146
- `dat-09` (dates_budgets): top-1 = cluster5.pdf p.146
- `dat-10` (dates_budgets): top-1 = cluster5.pdf p.289
- `dat-11` (dates_budgets): top-1 = cluster5.pdf p.289
- `dat-12` (dates_budgets): top-1 = cluster5.pdf p.346
- `dat-13` (dates_budgets): top-1 = cluster5.pdf p.346
- `dat-14` (dates_budgets): top-1 = cluster5.pdf p.184
- `tec-01` (technical): top-1 = cluster5.pdf p.7
- `tec-02` (technical): top-1 = cluster5.pdf p.7
- `tec-03` (technical): top-1 = cluster5.pdf p.5
- `tec-04` (technical): top-1 = cluster5.pdf p.7
- `tec-05` (technical): top-1 = cluster5.pdf p.6
- `tec-06` (technical): top-1 = cluster5.pdf p.300
- `tec-07` (technical): top-1 = cluster5.pdf p.5
- `tec-08` (technical): top-1 = cluster5.pdf p.5
- `tec-09` (technical): top-1 = cluster5.pdf p.105
- `tec-11` (technical): top-1 = cluster5.pdf p.17
- `tec-12` (technical): top-1 = cluster5.pdf p.184
- `mul-01` (multi_passage): top-1 = cluster5.pdf p.27
- `mul-02` (multi_passage): top-1 = cluster5.pdf p.346
- `mul-03` (multi_passage): top-1 = cluster5.pdf p.145
- `mul-04` (multi_passage): top-1 = cluster5.pdf p.224
- `mul-06` (multi_passage): top-1 = general_annexes.pdf p.9
- `mul-07` (multi_passage): top-1 = cluster5.pdf p.346

Recall@k: share of a question's evidence items with at least one containing chunk in the top k (1/0 for `match: any`). MRR: mean of 1/rank of the first chunk containing any evidence (0 if not in the top 5). page_recall uses (document, page) instead of chunk IDs, as a diagnostic.
