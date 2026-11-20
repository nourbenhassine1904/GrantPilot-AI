# GrantPilot AI — Evaluation methodology and results

All figures below come from files in `eval/results/` produced by `python -m grantpilot.benchmark`.
No result was edited by hand. Retrieval runs use no LLM; the agent run used Groq once (2026-11-16).

## 1. Dataset

`eval/questions.jsonl` — 65 questions written against the three official PDFs.

| Type | Questions | What it tests |
|---|---|---|
| general | 11 | Work-programme facts (budgets of horizontal calls, lump sums, two-stage calls) |
| eligibility | 12 | General Annex B rules and topic-specific restrictions |
| dates_budgets | 16 | Opening dates, deadlines, topic and call budgets, per-project contributions |
| technical | 12 | TRL targets, pilots, size ranges, page limits, TRL definitions |
| multi_passage | 7 | Answers needing two passages (often two pages) |
| unanswerable | 7 | Information absent from the corpus (e.g. success rates, evaluators' names) |

- Each answerable question lists **verbatim evidence** with its physical page; all 65 snippets were
  checked against the PDF text. `chunk_ids` are the indexed chunks that contain each snippet
  (resolved from Qdrant; the benchmark refuses to run if they drift from the index).
- `match: all` (every evidence needed) or `match: any` (one location suffices).
- Unanswerable questions were checked by keyword search over the three PDFs.
- Limits: written by one person (no second annotator); English only; 4 catalog topics.

## 2. Retrieval metrics

- **Recall@k**: share of a question's evidence items for which at least one containing chunk is in
  the top k (`match: any`: 1 if any is). **MRR**: mean of 1/rank of the first relevant chunk (0 beyond
  rank 5). Computed on chunk IDs, never on generated text.
- Unanswerable questions have no relevant chunk: Recall and MRR are **undefined** for them, so they are
  excluded (counting them as 0 or 1 would bias the means) and measured separately (abstention).
- `page_recall@k` (document + page) is a diagnostic only.

### Results (58 answerable questions)

| Mode | Recall@1 | Recall@3 | Recall@5 | MRR |
|---|---|---|---|---|
| `vector` (MiniLM only, baseline) | 0.147 | 0.267 | 0.353 | 0.232 |
| `hybrid-rrf` (BM25 + vectors, RRF k=60) | 0.250 | 0.397 | 0.466 | 0.341 |
| `hybrid` (+ entity filter on named IDs) | **0.440** | **0.655** | **0.767** | **0.607** |

Recall@5 by question type:

| Type | vector | hybrid-rrf | hybrid |
|---|---|---|---|
| general | 0.636 | 0.909 | 0.909 |
| eligibility | 0.833 | 0.750 | 0.833 |
| dates_budgets | 0.125 | 0.188 | 0.750 |
| technical | 0.083 | 0.333 | 0.750 |
| multi_passage | 0.071 | 0.143 | 0.500 |

Files: `retrieval_results_{vector,hybrid-rrf,hybrid}.json` and matching `retrieval_report_*.md`.
The vector run reproduces exactly the original reference run (`retrieval_results.json`, kept untouched).

### Why the baseline failed and what changed

Error analysis on the baseline showed two causes:

1. **Identifiers are invisible to MiniLM.** For `tec-01` ("TRL of HORIZON-CL5-2026-09-D4-01") the
   relevant chunk was ranked 122nd by vectors; a table-of-contents page came first.
2. **Boilerplate shared by many topics.** "The total indicative budget for the topic is EUR … million."
   appears in every topic and does not contain the topic ID (`dat-06`: relevant chunk 46th).

Fixes, in order:

- **BM25 + section context** (`hybrid-rrf`): each chunk is indexed lexically with the topic/call ID of
  the section it belongs to (from the `<topic_id>: … Call:` and `<call_id> Overview of this call`
  headers). BM25 then ranked the relevant chunk **first** for `tec-01`, `dat-06` and `mul-01`.
- **Entity filter** (`hybrid`): plain RRF still discarded those BM25 rank-1 hits, because a chunk
  absent from the vector top-50 gets a single 1/61 contribution while chunks moderately ranked in both
  lists get ≈ 2/70. When the question names a topic or call ID, candidates are restricted to that
  section (a topic ID also selects its call's overview).

**Caveat (important for interpretation):** the entity filter was designed *after* the error analysis on
this same evaluation set. The 0.767 Recall@5 is therefore optimistic; it must be confirmed on held-out
questions. `hybrid-rrf` (0.466) was defined a priori (standard BM25 and RRF constants, not tuned).

### Held-out check (2026-11-17)

`eval/heldout_questions.jsonl` (sha256 `5908f347cb22eb73`): 37 new questions (32 answerable, 5
unanswerable) written after the hybrid design was frozen. Pages were drawn at random (fixed seed
20261117, pages already used by the main set excluded: 16 Cluster 5, 5 annexes, 5 introduction);
evidence is verbatim and was resolved against the index before any run. Each mode was run **once**,
with no parameter change. Results in `eval/results/heldout/`.

| Mode | Recall@1 | Recall@3 | Recall@5 | MRR |
|---|---|---|---|---|
| `vector` | 0.219 | 0.312 | 0.438 | 0.297 |
| `hybrid-rrf` | 0.422 | 0.578 | 0.641 | 0.524 |
| `hybrid` | **0.531** | **0.875** | **0.906** | **0.715** |

Split by whether the question names a topic/call ID (Recall@5 / MRR):

| Mode | Names an ID (20) | No ID (12) |
|---|---|---|
| `vector` | 0.100 / 0.037 | 1.000 / 0.729 |
| `hybrid-rrf` | 0.425 / 0.314 | 1.000 / 0.875 |
| `hybrid` | 0.850 / 0.618 | 1.000 / 0.875 |

Reading: the ranking vector < hybrid-rrf < hybrid is confirmed on unseen questions, and the gain comes
from ID-naming questions, as the error analysis predicted. The absolute values are **not** comparable
to the main set and are likely optimistic: same single annotator, questions written while reading the
page (the no-ID questions are worded close to the evidence, hence vector = 1.000), 20/32 questions
name an ID (which favours the entity filter), and only 32 answerable questions. Misses at 5 (`hybrid`):
hld-06, hld-11, hld-12 (boilerplate sentences shared by many topics). Abstention: still 0/5 at the
0.25 gate.

Remaining misses at 5 (`hybrid`, main set): gen-09, eli-06, eli-08, dat-01, dat-03, dat-04, dat-14, tec-05,
tec-09, tec-12, mul-03 — mostly call-overview rows (dates, project counts) and paraphrased questions.

### Out-of-corpus questions (7 unanswerable)

Abstention uses the best vector cosine (RRF scores are not comparable to a threshold). At the
system's a-priori gate of 0.25, **0 of 7** unanswerable questions are filtered. Mean best cosine is 0.533
(unanswerable) vs 0.662 (answerable). Curve, for analysis only (choosing a threshold here would overfit):

| Cosine gate | Unanswerable filtered | Answerable wrongly filtered |
|---|---|---|
| 0.35 | 14 % | 0 % |
| 0.45 | 29 % | 3 % |
| 0.55 | 57 % | 10 % |
| 0.65 | 100 % | 47 % |

So retrieval alone cannot reject out-of-corpus questions; the agent's prompt and evidence checks carry
that responsibility (see §3: refusals were correct on the 6 refusal questions after rescoring).

## 3. Agent benchmark

24 questions with agent expectations (catalog topics, call-level dates, refusals). One run on
2026-11-16 with `openai/gpt-oss-20b` through Groq: **59 model calls**, 35 MCP calls, no run error.

Automatic, rule-based metrics (no LLM judges the agent): tool choice, MCP call success, topic ID + page
cited, cited pages within tool-result pages, exact dates/budgets/TRL, refusal wording (heuristic).
Human-judgement columns (faithfulness, completeness, no eligibility claim) are in `agent_review.csv`.

| Metric | Initial scoring | After scoring fixes R1-R4 (`rescore`, no Groq) |
|---|---|---|
| Questions passed | 19 / 24 | **21 / 24** |
| Tool choice | 1.000 | 0.917 (R4 is stricter) |
| MCP call success | 0.875 (3 errors / 35) | 0.875 |
| Citation present (ID + page) | 0.778 | 0.833 |
| Cited pages within evidence | 1.000 | 1.000 |
| Dates / budgets / TRL exact | 0.867 | 0.867 (both misses are non-answers, no wrong value) |
| Refusal correct | 0.833 | 1.000 |

Scoring fixes (justified independently of the outcome; raw answers unchanged):
R1 `source_pages: N` counts as a page citation; R2 "could not / couldn't find" is a refusal;
R3 a topic ID repeated from the question is not an invented ID; R4 call-level questions only accept
`search_funding_calls` (stricter: it lowered tool choice).

### The three real agent errors

| Question | Observed (2026-11-16) | Root cause | Fix | Validation |
|---|---|---|---|---|
| dat-02 "When does call HORIZON-CL5-2026-09 open?" | `get_funding_call("HORIZON-CL5-2026-09")` → "Unknown topic" → gave up | No call/topic ID distinction in prompt or tool descriptions; error gave no hint | Prompt + tool descriptions; the error now names the call's topics and suggests `search_funding_calls` | Groq replay: `search_funding_calls`, 5 May 2026, p. 31 ✔ |
| dat-04 (same for HORIZON-CL5-2027-02) | Same | Same | Same; then `field_pages` (page per field) because the first replay cited p. 38 instead of p. 39 | Groq replay: 3 Dec 2026, **p. 39** ✔ |
| dat-06 budget of D4-01 | Correct 15.75 M EUR, cited as JSON keys, no page | Citation format not imposed; no code check | Required `(topic_id, p. N)`; code warning; 【】 markers normalized | Groq replay: `(…, p. 191)` ✔ |

These replays are single targeted runs (6 + 2 Groq calls). **The full 24-question benchmark has not been
re-run since the fixes**, so 21/24 describes the system *before* them.

## 4. Limitations

- Retrieval: entity filter tuned on the evaluation set (held-out check by the same annotator); out-of-corpus questions are
  not rejected by retrieval; MiniLM is English-centric.
- Agent: single benchmark run, temperature 0 but not strictly deterministic; the confidence level is a
  rule over evidence checks, not a calibrated probability; a cited page is checked against the topic's
  evidence pages, not against the exact field.
- Dataset: one annotator, 65 questions (+ 37 held-out), 4 catalog topics. The agent expectations of
  dat-10, dat-11 and mul-03 were updated on 2026-11-17 (they now expect 10, 5.25 and 2027-05-05 + 5.25
  instead of a refusal, since the per-project contribution is extracted). Rescoring the 2026-11-16 run
  with them gives 18/24: those three refusals were right then and are wrong now.
- Catalog: 4 hand-selected topics from one PDF; multi-stage deadlines are left null.

## 5. Perspectives

1. Second annotator for a truly independent held-out set (paraphrased, fewer named IDs).
2. Re-run the agent benchmark (≈ 48-72 Groq calls) with the fixes and updated expectations.
3. Out-of-corpus detection combining lexical coverage of rare query terms with the vector gate.
4. Extend the catalog extractor to all Cluster 5 topics and to multi-stage calls.
5. Field-level citation checks (map each cited fact to its evidence field).
