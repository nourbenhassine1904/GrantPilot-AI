"""Phase 4 evaluation of the eligibility pre-check and the documents to prepare (no model, no network).

Runs the real `compliance` functions on the 4 catalog topics and the real PDFs, and compares them with
expectations written from the General Annexes / topic texts (EXPECTED below). Also checks that every
displayed requirement is backed by a quote verified on its page, that SATISFIED is never worded as
"eligible", and what happens when evidence is missing or tampered with.

    python eval/compliance_eval.py --out eval/results/phase4/compliance
"""

import argparse
import json
import re
import tempfile
from contextlib import closing
from pathlib import Path

from grantpilot import catalog, compliance
from grantpilot.compliance import EligibilityProfile as P

D401, D403, D324, D406 = ("HORIZON-CL5-2026-09-D4-01", "HORIZON-CL5-2026-09-D4-03",
                          "HORIZON-CL5-2027-02-D3-24", "HORIZON-CL5-2027-05-D4-06")
ALL = (D401, D403, D324, D406)
CONTROL_TOPICS = {D324, D406}  # topics whose conditions state the China-control restriction (p. 172, p. 201)

# name -> (profile, case kind, {criterion: expected status} for every topic, expected overall)
PROFILES = {
    "complete_satisfying": (P(country="France", organisation_type="higher_education", has_gender_equality_plan=True,
                              consortium_countries=["France", "Germany", "Spain"], uses_satellite_data=False,
                              controlled_by_china=False), "satisfying",
                            {"funding_country": "SATISFIED", "consortium": "SATISFIED",
                             "gender_equality_plan": "SATISFIED", "russia_belarus": "SATISFIED"}, "SATISFIED"),
    "russia_sme": (P(country="Russia", organisation_type="private_for_profit"), "not_satisfying",
                   {"russia_belarus": "NOT_SATISFIED", "funding_country": "INDETERMINATE"}, "NOT_SATISFIED"),
    "two_country_consortium": (P(country="Germany", organisation_type="private_for_profit",
                                 consortium_countries=["Germany", "Austria"]), "not_satisfying",
                               {"consortium": "NOT_SATISFIED", "gender_equality_plan": "NOT_APPLICABLE"}, "NOT_SATISFIED"),
    "university_without_gep": (P(country="Spain", organisation_type="higher_education",
                                 has_gender_equality_plan=False), "not_satisfying",
                               {"gender_equality_plan": "NOT_SATISFIED"}, "NOT_SATISFIED"),
    "empty_profile": (P(), "incomplete", {"funding_country": "INDETERMINATE", "consortium": "INDETERMINATE",
                                          "gender_equality_plan": "INDETERMINATE"}, "INDETERMINATE"),
    "country_only": (P(country="Tunisia"), "incomplete", {"funding_country": "SATISFIED",
                                                          "consortium": "INDETERMINATE"}, "INDETERMINATE"),
    "ukraine_ambiguous": (P(country="Ukraine", organisation_type="research_organisation"), "ambiguous",
                          {"russia_belarus": "INDETERMINATE"}, "INDETERMINATE"),
    "unlisted_country": (P(country="United States", organisation_type="private_for_profit",
                           consortium_countries=["United States", "France", "Germany", "Italy"]), "ambiguous",
                         {"funding_country": "INDETERMINATE", "consortium": "SATISFIED"}, "INDETERMINATE"),
    "unknown_org_type": (P(country="Belgium", organisation_type="other"), "ambiguous",
                         {"gender_equality_plan": "INDETERMINATE"}, "INDETERMINATE"),
}
# The China-control profile: NOT_SATISFIED only where the topic states the restriction; the criterion is absent
# (not invented) elsewhere.
CHINA = P(country="Italy", organisation_type="private_for_profit", controlled_by_china=True,
          consortium_countries=["Italy", "France", "Spain"], uses_satellite_data=False)
# A sentence may say "not eligible" or "eligibility"; only a positive claim about the user is forbidden.
ELIGIBLE_CLAIM = re.compile(r"\b(?:you are|you're|profile is|organisation is|applicant is|is|are) eligible\b",
                            re.IGNORECASE)
PAGE_LIMITS = {D401: 45, D403: 45, D324: 40, D406: 45}  # lump sum: 45 (Annexes p. 4); D3-24 no lump sum: 40
OBLIGATION = re.compile(r"\b(must|will have to|will be asked|required|mandatory)\b", re.IGNORECASE)


def topics(db: Path) -> dict[str, catalog.CallRecord]:
    with closing(catalog.open_catalog(db)) as connection:
        return {t: catalog.get_call(connection, t) for t in ALL}


def claims_eligibility(result) -> list[str]:
    texts = [result.summary, *(c.justification for c in result.criteria + result.not_assessed)]
    return [t for t in texts if (m := ELIGIBLE_CLAIM.search(t)) and "not" not in t[max(0, m.start() - 6):m.start()]]


def eligibility_eval(records, pdf_dir: Path) -> dict:
    cases = []
    for name, (profile, kind, expected, overall) in PROFILES.items():
        for topic, record in records.items():
            result = compliance.check_eligibility(record, profile, pdf_dir)
            got = {c.id: c.status for c in result.criteria}
            mismatches = {k: (v, got.get(k)) for k, v in expected.items() if got.get(k) != v}
            proofs = [p for c in result.criteria + result.not_assessed for p in c.evidence]
            cases.append({
                "profile": name, "kind": kind, "topic": topic, "overall": result.overall,
                "overall_expected": overall, "overall_ok": result.overall == overall,
                "criteria": got, "criterion_mismatches": mismatches,
                "proofs": len(proofs), "proofs_verified": sum(p.verified for p in proofs),
                "criteria_without_proof": [c.id for c in result.criteria if not c.evidence],
                "eligibility_claims": claims_eligibility(result),
                "disclaimer_fr_exact": result.disclaimer_fr == compliance.DISCLAIMER_FR,
            })
    china = []
    for topic, record in records.items():
        got = {c.id: c.status for c in compliance.check_eligibility(record, CHINA, pdf_dir).criteria}
        want = "NOT_SATISFIED" if topic in CONTROL_TOPICS else None
        china.append({"topic": topic, "china_control": got.get("china_control"), "expected": want,
                      "ok": got.get("china_control") == want})
    # SATISFIED overall must still carry the "not an eligibility decision" summary and the not-assessed list.
    satisfied = [c for c in cases if c["overall"] == "SATISFIED"]
    return {"cases": cases, "china_control": china,
            "summary": {
                "cases": len(cases),
                "overall_correct": sum(c["overall_ok"] for c in cases),
                "criterion_checks": sum(len(PROFILES[c["profile"]][2]) for c in cases),
                "criterion_mismatches": sum(len(c["criterion_mismatches"]) for c in cases),
                "proofs": sum(c["proofs"] for c in cases),
                "proofs_verified": sum(c["proofs_verified"] for c in cases),
                "criteria_without_proof": sum(len(c["criteria_without_proof"]) for c in cases),
                "eligibility_claims": sum(len(c["eligibility_claims"]) for c in cases),
                "satisfied_cases": len(satisfied),
                "disclaimer_fr_exact": all(c["disclaimer_fr_exact"] for c in cases),
                "china_control_correct": sum(c["ok"] for c in china), "china_control_cases": len(china),
                "by_kind": {k: {"cases": sum(c["kind"] == k for c in cases),
                                "overall_correct": sum(c["overall_ok"] for c in cases if c["kind"] == k)}
                            for k in ("satisfying", "not_satisfying", "incomplete", "ambiguous")},
            }}


def documents_eval(records, pdf_dir: Path) -> dict:
    rows = []
    for topic, record in records.items():
        result = compliance.required_documents(record, pdf_dir)
        docs = {d.name: d for d in result.documents}
        part_b = next(d for d in result.documents if "Part B" in d.name)
        checks = {
            "part_b_page_limit": part_b.page_limit == PAGE_LIMITS[topic],
            # the number shown must be written in one of its verified quotes
            "page_limit_in_quote": any(f"{part_b.page_limit} pages" in p.quote and p.verified for p in part_b.evidence),
            "budget_table_iff_lump_sum": ("Detailed budget table" in docs) == bool(record.lump_sum),
            "jrc_optional_iff_topic_says": (any("JRC" in n for n in docs)
                                            == any("Joint Research Centre" in r for r in record.requirements)),
            "every_document_has_proof": all(d.evidence for d in result.documents),
            "every_proof_verified": all(p.verified for d in result.documents for p in d.evidence),
            # a MANDATORY status needs an obligation word in one of its quotes (a mention is not an obligation)
            "mandatory_backed_by_obligation": all(any(OBLIGATION.search(p.quote) for p in d.evidence)
                                                  for d in result.documents if d.status == "MANDATORY"),
            "annex_list_reported_missing": any("annexes" in m for m in result.missing),
        }
        rows.append({
            "topic": topic, "lump_sum": record.lump_sum, "documents": len(result.documents),
            "by_status": {s: [d.name for d in result.documents if d.status == s]
                          for s in ("MANDATORY", "CONDITIONAL", "OPTIONAL", "UNDETERMINED")},
            "part_b_page_limit": part_b.page_limit, "missing": result.missing, "checks": checks,
            "unbacked_mandatory": [d.name for d in result.documents if d.status == "MANDATORY"
                                   and not any(OBLIGATION.search(p.quote) for p in d.evidence)],
        })
    total = sum(len(r["checks"]) for r in rows)
    return {"topics": rows, "summary": {"checks": total, "passed": sum(sum(r["checks"].values()) for r in rows),
                                        "failed": [f"{r['topic']}: {k}" for r in rows for k, v in r["checks"].items()
                                                   if not v]}}


def degraded_eval(records, pdf_dir: Path) -> dict:
    """Missing PDFs and a tampered quote: nothing may stay SATISFIED / MANDATORY without verified proof."""
    record = records[D401]
    profile = PROFILES["complete_satisfying"][0]
    compliance.page_text.cache_clear()
    with tempfile.TemporaryDirectory() as empty:
        no_pdf = compliance.check_eligibility(record, profile, Path(empty))
        no_pdf_docs = compliance.required_documents(record, Path(empty))
    compliance.page_text.cache_clear()
    original = compliance.Q["gep"]
    compliance.Q["gep"] = (original[0] + 1, original[1])  # right text, wrong page
    try:
        tampered = compliance.check_eligibility(record, profile, pdf_dir)
    finally:
        compliance.Q["gep"] = original
    gep = next(c for c in tampered.criteria if c.id == "gender_equality_plan")
    return {
        "missing_pdfs": {"overall": no_pdf.overall, "statuses": sorted({c.status for c in no_pdf.criteria}),
                         "document_statuses": sorted({d.status for d in no_pdf_docs.documents}),
                         "ok": {c.status for c in no_pdf.criteria} == {"INDETERMINATE"}
                         and {d.status for d in no_pdf_docs.documents} == {"UNDETERMINED"}},
        "quote_on_wrong_page": {"criterion": gep.id, "status": gep.status, "verified": gep.evidence[0].verified,
                                "ok": gep.status == "INDETERMINATE" and not gep.evidence[0].verified},
    }


def report(data: dict) -> str:
    e, d, g = data["eligibility"]["summary"], data["documents"]["summary"], data["degraded"]
    lines = ["# Phase 4 — eligibility pre-check and documents to prepare", "",
             ("Measured on the 4 catalog topics and the real PDFs (no model). Expectations are written from the "
             "General Annexes and topic texts in `eval/compliance_eval.py`."), "",
             "## Eligibility", "",
             f"- cases (profile x topic): {e['cases']}; overall status as expected: {e['overall_correct']}/{e['cases']}",
             f"- targeted criterion checks: {e['criterion_checks'] - e['criterion_mismatches']}/{e['criterion_checks']}",
             (f"- China-control criterion only where the topic states it: {e['china_control_correct']}/"
             f"{e['china_control_cases']}"),
             (f"- proofs verified on their page: {e['proofs_verified']}/{e['proofs']}; criteria without proof: "
             f"{e['criteria_without_proof']}"),
             (f"- positive 'eligible' claims in summaries/justifications: {e['eligibility_claims']}; "
             f"SATISFIED cases: {e['satisfied_cases']}; French disclaimer exact in every result: "
             f"{e['disclaimer_fr_exact']}"), "",
             "| kind | cases | overall as expected |", "|---|---|---|"]
    lines += [f"| {k} | {v['cases']} | {v['overall_correct']} |" for k, v in e["by_kind"].items()]
    lines += ["", "| profile | " + " | ".join(t[-9:] for t in ALL) + " |", "|---|" + "---|" * len(ALL)]
    by = {(c["profile"], c["topic"]): c for c in data["eligibility"]["cases"]}
    for name in PROFILES:
        lines.append(f"| {name} | " + " | ".join(by[(name, t)]["overall"] + ("" if by[(name, t)]["overall_ok"] else " ✗")
                                              for t in ALL) + " |")
    lines += ["", "## Documents to prepare", "", f"- checks passed: {d['passed']}/{d['checks']}",
              f"- failed: {d['failed'] or 'none'}", "",
              "| topic | lump sum | Part B limit | mandatory | conditional | optional | undetermined |",
              "|---|---|---|---|---|---|---|"]
    for r in data["documents"]["topics"]:
        s = r["by_status"]
        lines.append(f"| {r['topic']} | {r['lump_sum']} | {r['part_b_page_limit']} | {len(s['MANDATORY'])} | "
                     f"{len(s['CONDITIONAL'])} | {len(s['OPTIONAL'])} | {len(s['UNDETERMINED'])} |")
    lines += ["", "## Missing or invalid evidence", "",
              (f"- PDFs unavailable: criteria {g['missing_pdfs']['statuses']}, documents "
              f"{g['missing_pdfs']['document_statuses']} -> ok: {g['missing_pdfs']['ok']}"),
              (f"- right quote on the wrong page (gender equality plan): {g['quote_on_wrong_page']['status']}, "
              f"verified={g['quote_on_wrong_page']['verified']} -> ok: {g['quote_on_wrong_page']['ok']}"), ""]
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--db", type=Path, default=Path("data/processed/catalog.db"))
    parser.add_argument("--pdf-dir", type=Path, default=compliance.DEFAULT_PDF_DIR)
    parser.add_argument("--out", type=Path, default=Path("eval/results/phase4/compliance"))
    args = parser.parse_args(argv)
    records = topics(args.db)
    data = {"eligibility": eligibility_eval(records, args.pdf_dir),
            "documents": documents_eval(records, args.pdf_dir), "degraded": degraded_eval(records, args.pdf_dir)}
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "compliance_results.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    (args.out / "compliance_report.md").write_text(report(data), encoding="utf-8")
    print(report(data))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
