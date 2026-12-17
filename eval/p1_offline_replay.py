"""Replay the P1 guards on the saved Groq answers (no model call): what would the new checks have reported?

Inputs: raw.jsonl of runs 1 and 2 (answers, exact tool arguments and tool results). Real PDFs and catalog.
What it can measure: citation problems found, profile arguments that would be dropped, unsourced answers,
new eligibility statuses for the profiles actually sent. What it cannot measure: how the model would have
behaved with the new tool schema, notes and prompt (needs a new Groq run).

    python eval/p1_offline_replay.py
"""

import json
from contextlib import closing
from pathlib import Path

from grantpilot import agent, catalog, compliance

RUNS = (Path("eval/results/phase4/groq_run_2026-11-24"), Path("eval/results/phase4/groq_run_2026-11-24_part2"))
OUT = Path("eval/results/phase4/p1_offline_replay")


def main() -> None:
    rows = [json.loads(line) for run in RUNS for line in (run / "raw.jsonl").read_text(encoding="utf-8").splitlines()]
    answered = [r for r in rows if "answer" in r]
    with closing(catalog.open_catalog(Path("data/processed/catalog.db"))) as db:
        records = {r.topic_id: r for r in catalog.search_calls(db)}
    replay = []
    for r in answered:
        sources = [s for t in r["tool_trace"] for s in agent.sources_from(t["output"])]
        problems = agent.citation_problems(r["answer"], sources)
        guard, statuses = [], {}
        for t in r["tool_trace"]:
            if t["tool"] != "check_eligibility":
                continue
            kept, removed = agent.guard_profile(t["arguments"], r["question"])
            guard.append({"sent": t["arguments"], "would_drop": removed})
            profile = compliance.EligibilityProfile(**{k: v for k, v in kept.items() if k != "topic_id"})
            new = compliance.check_eligibility(records[kept["topic_id"]], profile)
            old = t["output"]
            statuses = {"old_overall": old.get("overall"), "new_overall": new.overall,
                        "changed_criteria": {c.id: [next((o["status"] for o in old["criteria"] if o["id"] == c.id), None),
                                                    c.status] for c in new.criteria
                                             if next((o["status"] for o in old["criteria"] if o["id"] == c.id), None)
                                             != c.status}}
        replay.append({"id": r["id"], "citation_problems": problems, "profile_guard": guard,
                       "eligibility_with_guard_and_not_applicable": statuses or None,
                       "unsourced_specifics": not r["tool_trace"] and bool(agent.SPECIFIC.search(r["answer"]))})
    OUT.mkdir(parents=True, exist_ok=True)
    summary = {
        "answers_replayed": len(replay),
        "answers_with_citation_problems": {x["id"]: x["citation_problems"] for x in replay if x["citation_problems"]},
        "profile_arguments_dropped": {x["id"]: [g["would_drop"] for g in x["profile_guard"]]
                                      for x in replay if any(g["would_drop"] for g in x["profile_guard"])},
        "eligibility_changes": {x["id"]: x["eligibility_with_guard_and_not_applicable"] for x in replay
                                if x["eligibility_with_guard_and_not_applicable"]
                                and x["eligibility_with_guard_and_not_applicable"]["changed_criteria"]},
        "unsourced_answers": [x["id"] for x in replay if x["unsourced_specifics"]],
        "not_replayable": "model behaviour after the new schema/notes/prompt (the 9 unanswered questions) needs Groq",
    }
    (OUT / "replay.json").write_text(json.dumps({"summary": summary, "questions": replay}, indent=2,
                                                ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
