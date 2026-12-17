"""Offline re-scoring of a saved Groq run (no model call): original scores are kept, variants are added.

- quote check re-run with the fixed proximity rule (narrow no-break space in "p. N");
- values_correct_normalised: status values compared ignoring case and "_" vs " " (NOT_SATISFIED == Not satisfied),
  to measure how much of values_correct is a spelling artefact; reported next to, never instead of, the original.

    python eval/groq_run_rescore.py eval/results/phase4/groq_run_2026-11-24
"""

import json
import re
import sys
from pathlib import Path

from grantpilot.benchmark import agent_eval
from grantpilot.benchmark.dataset import load_dataset
from grantpilot.benchmark.metrics import value_present

STATUS = re.compile(r"^(?:NOT_SATISFIED|SATISFIED|INDETERMINATE)$")


def normalised_value(value: str, answer: str) -> bool:
    if STATUS.match(value):
        return re.search(value.replace("_", r"[\s_-]"), answer, re.IGNORECASE) is not None
    return value_present(value, answer)


def main(run_dir: Path) -> None:
    questions = {q.id: q for p in ("eval/questions.jsonl", "eval/agent_questions_v2.jsonl") for q in load_dataset(p)}
    rows = [json.loads(line) for line in (run_dir / "raw.jsonl").read_text(encoding="utf-8").splitlines()]
    out = []
    for r in rows:
        if "score" not in r:
            out.append({"id": r["id"], "run_error": r["run_error"]})
            continue
        q, s = questions[r["id"]], r["score"]
        fixed = agent_eval.citation_checks(q, r["answer"])
        values = q.agent.expected_values
        factual = q.answerable and not q.agent.expect_refusal
        out.append({
            "id": r["id"], "tags": r["tags"], "passed": s["passed"], "passed_strict": s["passed_strict"],
            "values_correct": s["values_correct"],
            "values_correct_normalised": all(normalised_value(v, r["answer"]) for v in values)
            if factual and values else None,
            "quotes_checked_original": s.get("quotes_checked"), "quotes_verified_original": s.get("quotes_verified"),
            "quotes_checked": fixed["quotes_checked"], "quotes_verified": fixed["quotes_verified"],
            # the answer cites the PDF page but not the topic ID that citation_present requires
            "cites_document_instead_of_topic": s["citation_present"] is False and bool(s["cited_pages"])
            and bool(re.search(r"\(\s*cluster5\.pdf\s*,\s*pp?\.", r["answer"])),
        })
    scored = [o for o in out if "passed" in o]

    def rate(key):
        vals = [float(o[key]) for o in scored if o.get(key) is not None]
        return {"rate": round(sum(vals) / len(vals), 4) if vals else None, "n": len(vals)}

    summary = {
        "values_correct (original)": rate("values_correct"),
        "values_correct_normalised": rate("values_correct_normalised"),
        "quotes": {"checked_original": sum(o["quotes_checked_original"] or 0 for o in scored),
                   "checked_fixed": sum(o["quotes_checked"] for o in scored),
                   "verified_fixed": sum(o["quotes_verified"] for o in scored),
                   "unverified_fixed": [o["id"] for o in scored if o["quotes_verified"] < o["quotes_checked"]]},
        "citation_present_failures_citing_document_instead_of_topic": [o["id"] for o in scored
                                                                      if o["cites_document_instead_of_topic"]],
    }
    (run_dir / "rescored_offline.json").write_text(json.dumps({"summary": summary, "questions": out}, indent=2),
                                                   encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
