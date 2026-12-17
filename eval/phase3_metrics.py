"""Summarise the frozen Phase 3 ledger offline. Never overwrite an existing review."""
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path
from statistics import median

ROOT = Path("eval/final_validation/phase3")
HISTORY = Path("eval/results/phase4/groq_run_2026-11-24")
PAIRS = ["AB", "CD", "AC", "BD", "AD", "BC"]


def read(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def write(name, data):
    with (ROOT / name).open("x", encoding="utf8") as stream:
        json.dump(data, stream, indent=2, ensure_ascii=False)


def summary(scores):
    metrics = {}
    for field in ("passed", "passed_strict", "values_correct", "tool_choice_ok", "citation_present",
                  "pages_match", "pages_exact", "refs_exist", "refusal_ok"):
        applicable = [s[field] for s in scores if s.get(field) is not None]
        metrics[field] = [sum(applicable), len(applicable)]
    for name, total, errors in [("references", "citations_checked", "invalid_refs")]:
        n = sum(s[total] for s in scores)
        metrics[name] = [n - sum(len(s[errors]) for s in scores), n]
    metrics["quotes"] = [sum(s["quotes_verified"] for s in scores), sum(s["quotes_checked"] for s in scores)]
    return metrics


def calls(records):
    traces = [c for r in records for c in r["tool_trace"]]
    failures = sum(bool(t["is_error"] or isinstance(t["output"], dict) and t["output"].get("error"))
                   for t in traces)
    return {"success_total": [len(traces)-failures, len(traces)],
            "per_tool": dict(Counter(t["tool"] for t in traces))}


def historical():
    first = {r["id"]: r for r in read(HISTORY / "raw.jsonl")}
    second = {r["id"]: r for r in read(Path(str(HISTORY)+"_part2") / "raw.jsonl")}
    fixed = json.loads((HISTORY / "rescored_offline.json").read_bytes())["questions"]
    for q in fixed:
        if "score" in first.get(q["id"], {}):
            first[q["id"]]["score"].update({k: q[k] for k in ("quotes_checked", "quotes_verified")})
    return {k: r for k, r in {**second, **{k: r for k, r in first.items() if "score" in r}}.items()
            if "score" in r}


def budget():
    events = read(ROOT / "attempts.jsonl")
    starts = [r for r in events if r["event"] == "reserve"]
    ends = [r for r in events if r["event"] == "end"]
    assert [r["n"] for r in starts] == [r["n"] for r in ends] == list(range(1, len(starts)+1))
    windows = []
    for start, end in zip(starts, ends, strict=True):
        assert end.get("prompt", 0) <= start["input_bound"] <= 5000 and end.get("completion", 0) <= 1500
        recent = [r for r in ends if r["n"] < start["n"] and r["time"] > start["time"] - 60]
        windows.append((len(recent)+1, sum(r.get("total",6500) for r in recent)+start["input_bound"]+1500))
    max_rpm, max_tpm = map(max, zip(*windows))
    assert max_rpm <= 8 and max_tpm <= 6400 and len(starts) <= 30
    a = sum(r.get("prompt", 0) for r in ends)
    b = sum(r.get("completion", 0) for r in ends)
    unknown = sum("prompt" not in r for r in ends)
    return dict(metadata_get=1, chat_attempts=len(starts), all_attempts=1+len(starts),
                statuses=dict(Counter(r["status"] for r in ends)), unknown_usage=unknown,
                input_tokens=a, output_tokens=b, known_usd=(a*17+b*36)/1e8,
                maximum_including_unknown_usd=round((a*17+b*36)/1e8 + unknown*.00139, 8),
                reserved_usd=len(starts)*1390/1e6, max_rpm=max_rpm, max_tpm_reserved=max_tpm,
                largest_input=max(r.get("prompt",0) for r in ends),
                largest_output=max(r.get("completion",0) for r in ends))

def review(answers):
    with (ROOT / "review.csv").open("x", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["id", "reviewer", "facts", "relevance", "faithfulness", "citations", "abstention",
                         "evidence_and_reason", "critical_error", "date"])
        for i, r in enumerate(answers):
            for person in PAIRS[i % len(PAIRS)]:
                writer.writerow([r["id"], person] + [""] * 8)
    with (ROOT / "review.md").open("x", encoding="utf8") as file:
        file.write("""# Revue indépendante des réponses livrées

Chaque binôme travaille séparément sur une copie de [la grille](review.csv). A, B, C et D
désignent les quatre étudiants. Ne lire les scores automatiques qu’après le premier jugement.
Pour chaque critère, utiliser 0 (incorrect), 1 (partiel), 2 (satisfaisant) ou NA avec motif.
Comparer les chiffres, unités, dates et conditions à la référence. Vérifier que la réponse traite
la demande, que chaque affirmation découle des preuves et que les pages physiques et extraits
sont exacts. Vérifier si le refus, l’incertitude ou la réserve était approprié. Documenter toute
erreur critique, notamment une éligibilité garantie, un montant inventé ou un contact non prouvé.
Pour une réponse retenue par le filtre, noter le texte livré et signaler séparément les risques
du texte brut. Consulter les résultats MCP complets et les sorties initiales dans [raw.jsonl](raw.jsonl)
par identifiant. Conserver les deux avis initiaux et consigner séparément l’arbitrage d’un tiers
en cas de désaccord. Les absences techniques ne reçoivent aucune note.

""")
        for i, r in enumerate(answers):
            q = r["reference"]
            file.write(f"## {r['id']} · {' et '.join(PAIRS[i % len(PAIRS)])}\n\n{r['question']}\n\n")
            file.write("**Référence**\n\n" + "\n".join("- "+a for a in q["expected_answer"])+"\n\n")
            file.write(q["criteria"]+"\n\n**Réponse livrée**\n\n")
            file.write("\n".join("> "+line for line in r["answer"].splitlines())+"\n\n")
            file.write("**Outils et preuves à contrôler**\n\n")
            file.write(", ".join(t["tool"] for t in r["tool_trace"]) or "Aucun appel MCP")
            file.write("\n\n")
            for s in r["result"]["sources"]:
                file.write(f"- {s['document']} p. {s['pages']} · {s.get('field','')} {s.get('quote','')}\n")
            file.write("\n")


def run(final):
    protocol = json.loads((ROOT / "protocol.json").read_bytes())
    for path, digest in protocol["sources"].items():
        assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
    records = read(ROOT / "raw.jsonl")
    data = {r["id"]: r for r in records}
    assert len(data) == len(records) <= 15
    old = historical()
    pairs, detail = [], []
    for q in protocol["questions"]:
        key = q["id"]
        r, h = data.get(key, {}), old.get(key, {})
        if r:
            assert q == r["reference"]
        if h and h["score"]["question"] != q["question"]:
            h = {}
        if "score" in r and h:
            pairs.append(key)
        row = dict(id=key, development=key in protocol["development"], error=r.get("error") if r else "unattempted",
                   old=[h["score"]["passed"], h["score"]["passed_strict"]] if h else None,
                   current=[r["score"]["passed"], r["score"]["passed_strict"]] if "score" in r else None)
        detail.append(row)
    answers = [r for r in records if "score" in r]
    scores = [r["score"] for r in answers]
    stats = dict(planned=15, started=len(records), answered=len(scores), absent=15-len(scores),
                 technical_failures=len(records)-len(scores), automatic=summary(scores),
                 paired_ids=pairs, before=summary([old[k]["score"] for k in pairs]),
                 after=summary([data[k]["score"] for k in pairs]),
                 mcp_all=calls(records), mcp_answered=calls(answers), budget=budget(),
                 median_wall_s=median(r["latency_s"] for r in answers) if answers else None, detail=detail)
    print(json.dumps(stats, ensure_ascii=False))
    if final:
        assert not (ROOT / ".campaign.lock").exists()
        write("metrics.json", stats)
        review(answers)


if __name__ == "__main__":
    import sys
    run("--final" in sys.argv)
