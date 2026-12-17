"""Retrieval benchmark: Recall@k and MRR on chunk IDs, vector or hybrid retrieval (no Groq)."""

import time
from collections import defaultdict

from grantpilot.benchmark.dataset import TYPES, Question
from grantpilot.benchmark.metrics import (
    mean,
    percentile,
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
)
from grantpilot.index import hit_from_payload, search

KS = (1, 3, 5)
CLI_THRESHOLD = 0.25  # default --score-threshold of the search/ask commands


def scroll_chunks(client, collection: str) -> list[dict]:
    chunks, offset = [], None
    while True:
        points, offset = client.scroll(collection, limit=512, offset=offset, with_payload=True)
        chunks += [point.payload for point in points]
        if offset is None:
            return chunks


def evaluate_question(q: Question, hits: list) -> dict:
    ranked = [hit.document.metadata["chunk_id"] for hit in hits]
    row = {
        "id": q.id, "type": q.type, "answerable": q.answerable,
        "top_score": round(hits[0].score, 4) if hits else None,
        "retrieved": [{"chunk_id": h.document.metadata["chunk_id"], "source": h.document.metadata["source"],
                       "page": h.document.metadata["page"], "score": round(h.score, 4)} for h in hits],
    }
    if not q.answerable:
        # No relevant chunk exists: recall/MRR are undefined, abstention is measured instead.
        row["abstains_at_threshold"] = not hits or hits[0].score < CLI_THRESHOLD
        return row
    relevant = [set(item.chunk_ids) for item in q.relevant]
    pages = [{(item.source, item.page)} for item in q.relevant]
    ranked_pages = [(h.document.metadata["source"], h.document.metadata["page"]) for h in hits]
    for k in KS:
        row[f"recall@{k}"] = recall_at_k(ranked, relevant, k, q.match)
        row[f"page_recall@{k}"] = recall_at_k(ranked_pages, pages, k, q.match)
    row["precision@5"] = precision_at_k(ranked, relevant, 5)
    row["rr"] = reciprocal_rank(ranked, relevant)
    row["first_relevant_rank"] = round(1 / row["rr"]) if row["rr"] else None
    return row


def summarise(rows: list[dict]) -> dict:
    def block(selected: list[dict]) -> dict:
        answerable = [r for r in selected if r["answerable"]]
        out = {"questions": len(selected), "answerable": len(answerable)}
        for k in KS:
            out[f"recall@{k}"] = mean([r[f"recall@{k}"] for r in answerable])
        out["mrr"] = mean([r["rr"] for r in answerable])
        for k in KS:
            out[f"page_recall@{k}"] = mean([r[f"page_recall@{k}"] for r in answerable])
        return out

    by_type = defaultdict(list)
    for row in rows:
        by_type[row["type"]].append(row)
    unanswerable = [r for r in rows if not r["answerable"]]
    answerable = [r for r in rows if r["answerable"]]
    return {
        "overall": block(rows),
        "by_type": {t: block(by_type[t]) for t in TYPES if t in by_type and t != "unanswerable"},
        "unanswerable": {
            "questions": len(unanswerable),
            "abstention_rate_at_threshold": mean([float(r["abstains_at_threshold"]) for r in unanswerable]),
            # Best vector cosine (top_cosine); older saved runs only have top_score, which was the cosine.
            "mean_top_score": mean([c for r in unanswerable if (c := r.get("top_cosine", r["top_score"])) is not None]),
            "answerable_mean_top_score": mean([c for r in answerable if (c := r.get("top_cosine", r["top_score"])) is not None]),
        },
    }


MODES = ("vector", "bm25", "hybrid-rrf", "hybrid")


def bm25_search(index, question: str, top_k: int) -> list:
    """BM25 alone (chunk text + section-ID context); score = BM25, not a cosine."""
    return [hit_from_payload(index.payloads[i], s) for i, s in index.lexical(question, top_k)]


def question_topics(q: Question, chunk_topics: dict[str, set[str]], topics: list[str]) -> list[str]:
    """Catalog topics a question is about: named in it, or owning the section of one of its evidence chunks."""
    found = {t for t in topics if t in q.question}
    for item in q.relevant:
        for cid in item.chunk_ids:
            found |= chunk_topics.get(cid, set())
    return sorted(found)


def run_retrieval(questions: list[Question], client, collection: str, model, mode: str = "vector",
                  topics: list[str] | None = None) -> list[dict]:
    """Rank top-5 chunks per question; threshold -1 so every rank is observed.

    mode "hybrid" ranks with BM25 + vectors (RRF); the abstention gate always uses the best
    vector cosine, measured separately, because RRF scores are not comparable to a threshold.
    `latency_ms` times only the ranking call of the mode: query encoding + Qdrant query (vector, hybrid*)
    and in-process BM25 scoring (bm25, hybrid*). MiniLM and the BM25 index are loaded/built before.
    """
    from grantpilot.hybrid import HybridIndex, hybrid_search

    if mode not in MODES:
        raise ValueError(f"Unknown mode {mode}; choose from {MODES}")
    index = HybridIndex.from_collection(client, collection)
    topics = topics or []
    chunk_topics = {p["chunk_id"]: {t for t in topics if t in ctx}
                    for p, ctx in zip(index.payloads, index.contexts, strict=True)}
    rows = []
    for q in questions:
        started = time.perf_counter()
        if mode == "vector":
            hits = search(client, collection, model, q.question, top_k=max(KS), score_threshold=-1)
        elif mode == "bm25":
            hits = bm25_search(index, q.question, max(KS))
        else:
            hits = hybrid_search(client, collection, model, q.question, top_k=max(KS), index=index,
                                 entity_filter=mode == "hybrid")
        latency = (time.perf_counter() - started) * 1000
        vector = hits if mode == "vector" else search(client, collection, model, q.question, top_k=1,
                                                      score_threshold=-1)
        row = evaluate_question(q, hits)
        row["latency_ms"] = round(latency, 2)
        row["topics"] = question_topics(q, chunk_topics, topics)
        # Keep the historical unfiltered cosine diagnostic separate from the actual hybrid gate.
        if mode == "hybrid":
            cosines = [h.document.metadata.get("vector_score") for h in hits]
            row["hybrid_abstains"] = not any(c is not None and c >= CLI_THRESHOLD for c in cosines)
        row["top_cosine"] = round(vector[0].score, 4) if vector else None
        if not q.answerable:
            row["abstains_at_threshold"] = row["top_cosine"] is None or row["top_cosine"] < CLI_THRESHOLD
        rows.append(row)
    return rows


def extended_summary(rows: list[dict]) -> dict:
    """Precision@5, per-topic metrics and latency (kept apart so older summaries stay comparable)."""
    def block(selected: list[dict]) -> dict:
        answerable = [r for r in selected if r["answerable"]]
        out = {"answerable": len(answerable)}
        for key in ("recall@1", "recall@3", "recall@5", "precision@5"):
            out[key] = mean([r[key] for r in answerable if key in r])
        out["mrr"] = mean([r["rr"] for r in answerable])
        return out

    by_topic = defaultdict(list)
    for row in rows:
        for topic in row.get("topics") or ["(no catalog topic)"]:
            by_topic[topic].append(row)
    latencies = [r["latency_ms"] for r in rows if "latency_ms" in r]
    following = latencies[1:]
    return {
        "overall": block(rows),
        "by_topic": {t: block(by_topic[t]) for t in sorted(by_topic)},
        "latency_ms": {
            "first": latencies[0] if latencies else None, "following_mean": mean(following),
            "following_p50": percentile(following, 50), "following_p95": percentile(following, 95),
            "following_max": max(following, default=None), "n": len(latencies),
        },
    }


def abstention_curve(rows: list[dict], thresholds=(0.25, 0.35, 0.45, 0.5, 0.55, 0.6, 0.65)) -> list[dict]:
    """For each cosine gate: share of unanswerable questions filtered vs answerable ones wrongly filtered.

    Reported for analysis only: picking a threshold on this same set would overfit it.
    """
    unanswerable = [r["top_cosine"] for r in rows if not r["answerable"]]
    answerable = [r["top_cosine"] for r in rows if r["answerable"]]
    return [{"threshold": t,
             "unanswerable_filtered": mean([float(s < t) for s in unanswerable]),
             "answerable_lost": mean([float(s < t) for s in answerable])} for t in thresholds]


def markdown_report(meta: dict, summary: dict, rows: list[dict]) -> str:
    def fmt(v):
        return "n/a" if v is None else f"{v:.3f}" if isinstance(v, float) else str(v)

    cols = ["questions", "answerable", "recall@1", "recall@3", "recall@5", "mrr", "page_recall@5"]
    lines = ["# Retrieval benchmark", ""]
    lines += [f"- {key}: `{value}`" for key, value in meta.items() if key != "abstention_curve"]
    lines += ["", "## Results (chunk-level, answerable questions only)", "",
              "| scope | " + " | ".join(cols) + " |", "|" + "---|" * (len(cols) + 1)]
    lines.append("| **overall** | " + " | ".join(fmt(summary["overall"][c]) for c in cols) + " |")
    for qtype, block in summary["by_type"].items():
        lines.append(f"| {qtype} | " + " | ".join(fmt(block[c]) for c in cols) + " |")
    u = summary["unanswerable"]
    lines += ["", "## Unanswerable questions (no relevant chunk exists)", "",
              f"- questions: {u['questions']} (excluded from Recall and MRR)",
              f"- abstention rate (top-1 cosine < {CLI_THRESHOLD}): {fmt(u['abstention_rate_at_threshold'])}",
              (f"- mean best vector cosine: {fmt(u['mean_top_score'])} vs {fmt(u['answerable_mean_top_score'])} "
              "for answerable questions"), "",
              ""]
    if meta.get("mode") == "hybrid" and all("hybrid_abstains" in r for r in rows):
        for label, answerable in (("unanswerable", False), ("answerable", True)):
            group = [r for r in rows if r["answerable"] == answerable]
            lines.append(f"- Hybrid gate (after section filtering), {label} withheld: "
                         f"{sum(r['hybrid_abstains'] for r in group)}/{len(group)}")
        lines.append("")
    if curve := meta.get("abstention_curve"):
        lines += ["### Cosine gate (analysis only, not tuned on this set)", "",
                  "| threshold | unanswerable filtered | answerable wrongly filtered |", "|---|---|---|"]
        lines += [f"| {c['threshold']} | {fmt(c['unanswerable_filtered'])} | {fmt(c['answerable_lost'])} |" for c in curve]
        lines.append("")
    lines += ["## Misses (no relevant chunk in top 5)", ""]
    misses = [r for r in rows if r["answerable"] and r["recall@5"] == 0]
    for row in misses:
        best = row["retrieved"][0] if row["retrieved"] else None
        label = f"{best['source']} p.{best['page']}" if best else "no hit"
        lines.append(f"- `{row['id']}` ({row['type']}): top-1 = {label}")
    if not misses:
        lines.append("- none")
    lines += ["", ("Recall@k: share of a question's evidence items with at least one containing chunk in the top k "
              "(1/0 for `match: any`). MRR: mean of 1/rank of the first chunk containing any evidence (0 if not "
              "in the top 5). page_recall uses (document, page) instead of chunk IDs, as a diagnostic."), ""]
    return "\n".join(lines)
