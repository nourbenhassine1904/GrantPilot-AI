"""Consolidate the two Groq runs (no model call) and build the human-review package.

Comparable protocol: both runs are scored by grantpilot.benchmark.agent_eval.score; run 1 was scored before the
quote-proximity fix, so its quote fields are replaced by the offline re-check (rescored_offline.json), which is
the code run 2 used. Nothing else differs. Human-review fields are left empty.

    python eval/groq_consolidate.py
"""

import csv
import json
from pathlib import Path

from grantpilot.benchmark import agent_eval
from grantpilot.benchmark.dataset import load_dataset

RUN1 = Path("eval/results/phase4/groq_run_2026-11-24")
RUN2 = Path("eval/results/phase4/groq_run_2026-11-24_part2")
OUT = Path("eval/results/phase4/groq_consolidated_2026-11-24")
REVIEWERS = ("A", "B", "C", "D")  # the four group members; each question gets two independent reviewers
PAIRS = [("A", "B"), ("C", "D"), ("A", "C"), ("B", "D"), ("A", "D"), ("B", "C")]


def load(path: Path) -> list[dict]:
    return [json.loads(line) for line in (path / "raw.jsonl").read_text(encoding="utf-8").splitlines()]


def main() -> None:
    questions = {q.id: q for p in ("eval/questions.jsonl", "eval/agent_questions_v2.jsonl") for q in load_dataset(p)}
    order = [q.id for p in ("eval/questions.jsonl", "eval/agent_questions_v2.jsonl")
             for q in agent_eval.agent_questions(load_dataset(p))]
    run1 = {r["id"]: {**r, "run": 1} for r in load(RUN1)}
    fixed = {o["id"]: o for o in json.loads((RUN1 / "rescored_offline.json").read_text(encoding="utf-8"))["questions"]}
    for qid, r in run1.items():
        if "score" in r:
            r["score"].update(quotes_checked=fixed[qid]["quotes_checked"], quotes_verified=fixed[qid]["quotes_verified"])
    run2 = {r["id"]: {**r, "run": 2} for r in load(RUN2)} if (RUN2 / "raw.jsonl").exists() else {}
    # A question finished in run 1 is never re-run; an unfinished run-1 row is superseded by run 2.
    final = {qid: (run1[qid] if "score" in run1.get(qid, {}) else run2.get(qid) or run1.get(qid)) for qid in order}
    rows = [final[qid] for qid in order if final[qid] is not None]
    scored = [r for r in rows if "score" in r]
    summary = agent_eval.summarise_recordings(rows)
    by_tag = {}
    for tag in ("calls", "eligibility", "documents", "mcp_catalog_tools", "multi_information", "ambiguous",
                "out_of_documents"):
        sel = [r for r in scored if tag in r["tags"]]
        by_tag[tag] = {"questions": len(sel), "passed": sum(r["score"]["passed"] for r in sel),
                       "passed_strict": sum(r["score"]["passed_strict"] for r in sel)}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "summary.json").write_text(json.dumps({
        "questions_planned": len(order), "questions_finished": len(scored),
        "finished_in_run": {"1": sum(r["run"] == 1 for r in scored), "2": sum(r["run"] == 2 for r in scored)},
        "not_finished": [r["id"] for r in rows if "run_error" in r] + [q for q in order if final[q] is None],
        "automatic": summary, "by_category": by_tag}, indent=2, ensure_ascii=False), encoding="utf-8")
    write_review(rows, questions)
    print(json.dumps({"finished": len(scored), "passed": summary["questions_passed"],
                      "passed_strict": summary["questions_passed_strict"]}, indent=2))


def tool_digest(trace: list[dict]) -> str:
    parts = []
    for t in trace:
        out = t["output"]
        if isinstance(out, dict) and "criteria" in out:
            got = ", ".join(f"{c['id']}={c['status']}" for c in out["criteria"])
            parts.append(f"{t['tool']}({json.dumps(t['arguments'], ensure_ascii=False)}) -> overall {out['overall']}: {got}")
        elif isinstance(out, dict) and "error" in out:
            parts.append(f"{t['tool']}({json.dumps(t['arguments'], ensure_ascii=False)}) -> ERROR {out['error'][:120]}")
        elif isinstance(out, list):
            parts.append(f"{t['tool']}({json.dumps(t['arguments'], ensure_ascii=False)}) -> {len(out)} result(s): "
                         + "; ".join(f"{x.get('document', x.get('topic_id'))} p.{x.get('page', x.get('source_pages'))}"
                                     for x in out[:5]))
        else:
            parts.append(f"{t['tool']}({json.dumps(t['arguments'], ensure_ascii=False)}) -> ok")
    return " || ".join(parts) or "(no tool)"


def write_review(rows: list[dict], questions: dict) -> None:
    review = OUT / "human_review"
    review.mkdir(exist_ok=True)
    fields = ["id", "run", "categories", "reviewer_1", "reviewer_2", "question", "expected_answer", "expected_evidence",
              "agent_answer", "tools_and_results", "citations_parsed", "auto_passed", "auto_passed_strict",
              "auto_flags", "known_issue_flags"]
    checks = ["correct (0/1)", "faithful_to_documents (0/1)", "citations_and_pages_ok (0/1)",
              "eligibility_statuses_ok (0/1/NA)", "refusal_ok (0/1/NA)", "invented_information (0/1)", "notes"]
    md = ["# GrantPilot — réponses à relire (benchmark Groq 2026-11-24)", "",
          "Généré automatiquement. Les colonnes de relecture sont **vides** : personne n'a encore relu.", ""]
    with open(review / "human_review_all.csv", "w", newline="", encoding="utf-8") as out:
        writer = csv.writer(out)
        header = fields + [f"{who}:{c}" for who in ("reviewer_1", "reviewer_2") for c in checks]
        writer.writerow(header)
        for i, r in enumerate(rows):
            q = questions[r["id"]]
            pair = PAIRS[i % len(PAIRS)]
            s, a = r.get("score", {}), r.get("analysis", {})
            evidence = " | ".join(f"{e.source} p.{e.page}: \"{e.evidence}\"" for e in q.relevant) or "none (out of corpus)"
            flags = {k: s.get(k) for k in agent_eval.STRICT_CHECKS if s.get(k) is not None}
            issues = {k: v for k, v in {
                "na_as_satisfied": a.get("na_as_satisfied_from_tool"),
                "system_valid_but_not_evidence_page": a.get("system_valid_but_not_evidence_page"),
                "high_confidence_but_wrong_pages": a.get("high_confidence_but_wrong_pages") or None,
                "quotes_unverified": (s.get("quotes_checked", 0) - s.get("quotes_verified", 0)) or None,
                "invalid_refs": s.get("invalid_refs") or None}.items() if v}
            answer = r.get("answer", f"(no answer: {r.get('run_error', '')})")
            cites = "; ".join(f"{c['ref']} p.{c['page']} system_valid={c['valid']}" for c in a.get("system_citations", []))
            writer.writerow([r["id"], r["run"], " ".join(r["tags"]), pair[0], pair[1], q.question,
                             " / ".join(q.expected_answer), evidence, answer, tool_digest(r.get("tool_trace", [])),
                             cites, s.get("passed"), s.get("passed_strict"), flags, issues] + [""] * (2 * len(checks)))
            md += [f"## {r['id']} — relecteurs {pair[0]} et {pair[1]} — {', '.join(r['tags'])}", "",
                   f"**Question :** {q.question}", "", f"**Réponse attendue :** {' / '.join(q.expected_answer)}", "",
                   f"**Preuve attendue :** {evidence}", "", f"**Critère :** {q.criteria}", "",
                   "**Outils appelés :**", "", f"```\n{tool_digest(r.get('tool_trace', []))}\n```", "",
                   "**Réponse de l'agent :**", "", answer, "",
                   f"**Contrôles automatiques :** {flags} — signalements : {issues or 'aucun'}", "", "---", ""]
    (review / "answers_to_review.md").write_text("\n".join(md), encoding="utf-8")


if __name__ == "__main__":
    main()
