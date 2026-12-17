# Phase 4 — eligibility pre-check and documents to prepare

Measured on the 4 catalog topics and the real PDFs (no model). Expectations are written from the General Annexes and topic texts in `eval/compliance_eval.py`.

## Eligibility

- cases (profile x topic): 36; overall status as expected: 36/36
- targeted criterion checks: 72/72
- China-control criterion only where the topic states it: 4/4
- proofs verified on their page: 402/402; criteria without proof: 0
- positive 'eligible' claims in summaries/justifications: 0; SATISFIED cases: 4; French disclaimer exact in every result: True

| kind | cases | overall as expected |
|---|---|---|
| satisfying | 4 | 4 |
| not_satisfying | 12 | 12 |
| incomplete | 8 | 8 |
| ambiguous | 12 | 12 |

| profile | -09-D4-01 | -09-D4-03 | -02-D3-24 | -05-D4-06 |
|---|---|---|---|---|
| complete_satisfying | SATISFIED | SATISFIED | SATISFIED | SATISFIED |
| russia_sme | NOT_SATISFIED | NOT_SATISFIED | NOT_SATISFIED | NOT_SATISFIED |
| two_country_consortium | NOT_SATISFIED | NOT_SATISFIED | NOT_SATISFIED | NOT_SATISFIED |
| university_without_gep | NOT_SATISFIED | NOT_SATISFIED | NOT_SATISFIED | NOT_SATISFIED |
| empty_profile | INDETERMINATE | INDETERMINATE | INDETERMINATE | INDETERMINATE |
| country_only | INDETERMINATE | INDETERMINATE | INDETERMINATE | INDETERMINATE |
| ukraine_ambiguous | INDETERMINATE | INDETERMINATE | INDETERMINATE | INDETERMINATE |
| unlisted_country | INDETERMINATE | INDETERMINATE | INDETERMINATE | INDETERMINATE |
| unknown_org_type | INDETERMINATE | INDETERMINATE | INDETERMINATE | INDETERMINATE |

## Documents to prepare

- checks passed: 32/32
- failed: none

| topic | lump sum | Part B limit | mandatory | conditional | optional | undetermined |
|---|---|---|---|---|---|---|
| HORIZON-CL5-2026-09-D4-01 | True | 45 | 7 | 2 | 1 | 1 |
| HORIZON-CL5-2026-09-D4-03 | True | 45 | 7 | 2 | 0 | 1 |
| HORIZON-CL5-2027-02-D3-24 | False | 40 | 6 | 2 | 0 | 1 |
| HORIZON-CL5-2027-05-D4-06 | True | 45 | 7 | 2 | 0 | 1 |

## Missing or invalid evidence

- PDFs unavailable: criteria ['INDETERMINATE'], documents ['UNDETERMINED'] -> ok: True
- right quote on the wrong page (gender equality plan): INDETERMINATE, verified=False -> ok: True
