"""Eligibility pre-check and documents to prepare, built only from verified PDF evidence.

Rules come from the General Annexes (quoted verbatim below) and from the topic's catalog evidence.
Every quote is re-checked on its PDF page before use; an unverifiable quote makes the criterion
INDETERMINATE (or the document UNDETERMINED). This is an indicative pre-check, never an eligibility
decision: an "all satisfied" result only covers the criteria listed, and `not_assessed` names the rest.
"""

import re
from functools import lru_cache
from pathlib import Path
from typing import Literal

import pymupdf
from pydantic import BaseModel, ConfigDict, Field

from grantpilot.catalog.extract import ROW_SEPARATOR, _norm
from grantpilot.catalog.models import CallRecord

DEFAULT_PDF_DIR = Path("data/raw")
ANNEXES = "general_annexes.pdf"
DISCLAIMER = ("This analysis is an indicative pre-check based on the available documents. It is not an official "
              "eligibility decision. Check the conditions with the funding body.")
DISCLAIMER_FR = ("Cette analyse est une pré-vérification indicative fondée sur les documents disponibles. Elle ne "
                 "constitue pas une décision officielle d'éligibilité. Vérifiez les conditions auprès de l'organisme "
                 "financeur.")

# NOT_APPLICABLE: the rule does not concern this profile; it is never counted as a satisfied condition.
Status = Literal["SATISFIED", "NOT_SATISFIED", "INDETERMINATE", "NOT_APPLICABLE"]
Overall = Literal["SATISFIED", "NOT_SATISFIED", "INDETERMINATE"]
DocStatus = Literal["MANDATORY", "CONDITIONAL", "OPTIONAL", "UNDETERMINED"]
OrgType = Literal["public_body", "research_organisation", "higher_education", "private_for_profit", "ngo",
                  "international_organisation", "other"]
GEP_TYPES = {"public_body", "research_organisation", "higher_education"}  # p.17 (private ones included)
GEP_EXEMPT = {"private_for_profit", "ngo"}  # p.18

# Verbatim General Annexes quotes (physical page, text as extracted by PyMuPDF, whitespace-normalized).
Q = {
    "china_ia": (6, ("(1) Innovation Actions: Legal entities established in China are not eligible to participate "
                    "in any Horizon Europe Innovation Action")),
    "china_ria": (6, ("(2) Research and Innovation Actions: Unless otherwise stated, legal entities established in "
                     "China are not eligible to participate in any Horizon Europe Research and Innovation Action (RIA).")),
    "russia": (10, ("legal entities established in Russia, Belarus, or in non-government controlled territories of "
                   "Ukraine")),
    "russia_any": (10, "such legal entities are not eligible to participate in any capacity"),
    "restrictive": (10, ("Entities subject to EU restrictive measures under Article 29 of the Treaty on the European "
                        "Union (TEU)")),
    "not_listed": (12, ("Legal entities which are established in countries not listed above will be eligible for "
                       "funding if provided for in the specific call/topic conditions, or if their participation is "
                       "considered essential for implementing the action by the granting authority.")),
    "associated_partner": (12, ("Entities not eligible for funding (and therefore not able to participate as "
                               "beneficiaries) may participate as associated partners")),
    "consortium": (13, ("the consortium includes, as beneficiaries, three legal entities independent from each other "
                       "and each established in a different country as follows: – at least one independent legal "
                       "entity established in a Member State; and – at least two other independent legal entities, "
                       "each established in different Member States or Associated Countries.")),
    "activities": (13, ("Applications will only be considered eligible if their content corresponds, wholly or in "
                       "part, to the topic description for which it is submitted.")),
    "gep": (17, ("legal entities from Member States and Associated Countries that are public bodies, research "
                "organisations or higher education establishments (including private research organisations and "
                "private higher education establishments) applying as beneficiaries or affiliated entities must have "
                "at the moment of grant signature and during the duration of the grant a gender equality plan")),
    "gep_exempt": (18, ("This eligibility criterion does not apply to other categories of legal entities, such as "
                       "private for-profit organisations, including SMEs")),
    "gep_declaration": (18, "A self-declaration will be requested in the Participant Register."),
    "capacity": (19, "C — Financial and operational capacity and exclusion"),
    "forms": (4, ("Applications must be submitted using the forms provided inside the electronic submission system "
                 "(not the templates available on the topic page, which are only for information).")),
    "complete": (4, ("Applications must be complete and contain all parts and mandatory Annexes and supporting "
                    "documents (see Annex E below).")),
    "exploitation": (4, ("Applications must include a plan for the exploitation and dissemination of results "
                        "including communication activities, unless provided otherwise in the specific call/topic "
                        "conditions.")),
    "limit_general": (4, ("Unless provided otherwise in the specific call/topic conditions, the limit for a full "
                         "application is 40 pages")),
    "limit_lump": (4, ("For topics using lump sum funding, the limit for ‘Research and Innovation’ actions and "
                      "‘Innovation’ actions is 45 pages")),
    "pic": (5, ("Beneficiaries and affiliated entities must register in the Participant Register before submitting "
               "their application, in order to get a participant identification code (PIC)")),
    "legal_docs": (5, ("they will be asked to upload the necessary documents showing their legal status and origin "
                      "during the grant preparation stage")),
    "jrc": (5, "applicants may include in their proposals the possible contribution of the JRC"),
    "part_a": (27, ("Part A (to be filled in directly online) contains administrative information about the "
                   "applicant organisations")),
    "part_b": (27, ("Part B (to be downloaded from the Portal submission system, completed and then assembled and "
                   "re-uploaded as a PDF in the system) contains the technical description of the project.")),
    "annexes": (27, ("Annexes and supporting documents will be directly available in the submission system and must "
                    "be uploaded as PDF files (or other formats allowed by the system).")),
    "budget_table": (27, ("For lump sum grant proposals, the estimated budget must be described in a detailed budget "
                         "table.")),
    "budget_table_exception": (27, ("Exceptionally, the Decision authorising the use of lump sum funding for a "
                                   "specific action might specify that a detailed budget table is not required.")),
    "honour": (27, ("Before signing the grant, each participant will have to confirm this again by signing a "
                   "declaration of honour.")),
    "later_docs": (27, ("Applicants may be asked at a later stage for further documents (for legal entity validation, "
                       "financial capacity check, bank account validation, etc.).")),
}

# Country lists, read from the PDF text itself (no hard-coded country names): (page, regex, group).
COUNTRY_LISTS = {
    "Member State": (11, r"the Member States of the European Union, including their outermost regions: (.+?)\. –"),
    "Overseas Country or Territory": (11, r"linked to the Member States: (.+?)\. –"),
    "Associated Country": (11, r"countries associated to Horizon Europe\d*; (.+?) ?\d* ?\. Other third countries"),
    "low- or middle-income country": (12, r"the following low- and middle-income countries:\d*\. (.+?)\. Legal entities"),
}


class Proof(BaseModel):
    document: str
    page: int = Field(ge=1)
    quote: str
    verified: bool = Field(description="The quote was found on that PDF page when this result was computed.")


class Criterion(BaseModel):
    id: str
    criterion: str = Field(description="Short name; the original wording is in evidence[].quote.")
    status: Status
    justification: str
    evidence: list[Proof]


class EligibilityProfile(BaseModel):
    """Only what the documented criteria need; every field is optional (missing -> INDETERMINATE)."""

    model_config = ConfigDict(extra="forbid")

    country: str | None = Field(None, max_length=100, description="Country of establishment of your organisation")
    organisation_type: OrgType | None = None
    has_gender_equality_plan: bool | None = None
    controlled_by_china: bool | None = Field(None, description="Directly or indirectly controlled by China or by a "
                                                               "legal entity established in China")
    uses_satellite_data: bool | None = Field(None, description="The project uses satellite-based earth observation, "
                                                               "positioning, navigation and/or timing data")
    consortium_countries: list[str] | None = Field(
        None, max_length=50, description="Country of each independent beneficiary, yours included")


class EligibilityResult(BaseModel):
    topic_id: str
    overall: Overall
    summary: str
    criteria: list[Criterion]
    not_assessed: list[Criterion]
    disclaimer: str = DISCLAIMER
    disclaimer_fr: str = DISCLAIMER_FR


class RequiredDocument(BaseModel):
    name: str
    status: DocStatus
    stage: Literal["submission", "grant_preparation"]
    requirement: str
    page_limit: int | None = None
    format: str | None = None
    condition: str | None = None
    evidence: list[Proof]


class DocumentsResult(BaseModel):
    topic_id: str
    documents: list[RequiredDocument]
    missing: list[str] = Field(description="Information the documents do not give")
    disclaimer: str = DISCLAIMER


# --- evidence ------------------------------------------------------------------------------------

@lru_cache(maxsize=256)
def page_text(pdf_dir: str, document: str, page: int) -> str | None:
    """Whitespace-normalized page text, extracted like the catalog does; None if unavailable."""
    path = Path(pdf_dir) / document
    if not path.is_file():
        return None
    with pymupdf.open(path) as pdf:
        return _norm(pdf[page - 1].get_text("text")) if 1 <= page <= pdf.page_count else None


def proof(document: str, page: int, quote: str, pdf_dir: Path) -> Proof:
    text = page_text(str(pdf_dir), document, page)
    found = text is not None and all(_norm(part) in text for part in quote.split(ROW_SEPARATOR))
    return Proof(document=document, page=page, quote=_norm(quote), verified=found)


def annex(key: str, pdf_dir: Path) -> Proof:
    page, quote = Q[key]
    return proof(ANNEXES, page, quote, pdf_dir)


def topic_quotes(record: CallRecord, field: str, needle: str = "") -> list[tuple[int, str]]:
    return [(e.page, e.quote) for e in record.evidence_quotes if e.field == field and needle in e.quote]


def country_lists(pdf_dir: Path) -> dict[str, tuple[Proof, list[str]]]:
    """List name -> (proof of the verbatim list, country names); empty if the PDF is unavailable."""
    found = {}
    for name, (page, pattern) in COUNTRY_LISTS.items():
        text = page_text(str(pdf_dir), ANNEXES, page)
        if text and (match := re.search(pattern, text)):
            # Footnote markers are glued to names ("Kosovo31"); OCTs carry their state ("Aruba (NL)").
            names = [re.sub(r"\s*\d+$|\s*\([A-Z]{2}\)$", "", n).strip() for n in match.group(1).split(", ")]
            found[name] = (proof(ANNEXES, page, match.group(0), pdf_dir), names)
    return found


def _key(country: str) -> str:
    return _norm(country).casefold()


# --- eligibility -----------------------------------------------------------------------------------

def check_eligibility(record: CallRecord, profile: EligibilityProfile,
                      pdf_dir: Path = DEFAULT_PDF_DIR) -> EligibilityResult:
    pdf_dir = Path(pdf_dir)
    lists = country_lists(pdf_dir)
    membership = {_key(n): name for name, (_, names) in lists.items() for n in names}
    member_states = {_key(n) for n in lists.get("Member State", (None, []))[1]}
    associated = {_key(n) for n in lists.get("Associated Country", (None, []))[1]}
    country = _key(profile.country) if profile.country else None
    # An unrecognised spelling cannot establish an exemption or rule out a restricted country.
    if country not in membership and country not in {"china", "russia", "belarus", "ukraine"}:
        country = None
    criteria: list[Criterion] = []

    def add(cid, name, status, why, evidence):
        if not evidence or not all(p.verified for p in evidence):
            status, why = "INDETERMINATE", ("The supporting text could not be verified on the cited PDF page; " \
                                           "this criterion was not assessed.")
        criteria.append(Criterion(id=cid, criterion=name, status=status, justification=why, evidence=evidence))

    # 1. Country eligible for funding (General Annex B, lists on pp. 11-12).
    if country is None:
        add("funding_country", "Established in a country eligible for funding", "INDETERMINATE",
            "Country missing or unrecognised. Check the spelling and funding exceptions.",
            [p for p, _ in lists.values()] or [annex("not_listed", pdf_dir)])
    elif country in membership:
        name = membership[country]
        add("funding_country", "Established in a country eligible for funding", "SATISFIED",
            f"{profile.country} is listed as a {name}.", [lists[name][0]])
    else:
        add("funding_country", "Established in a country eligible for funding", "INDETERMINATE",
            f"{profile.country} is not in the listed countries: funding only if the topic conditions provide for it "
            "or the granting authority considers the participation essential; otherwise participation as an "
            "associated partner (without funding) is possible.",
            [annex("not_listed", pdf_dir), annex("associated_partner", pdf_dir)])

    # 2. Restriction on entities established in China (destination text for this topic, else General Annex B).
    china = topic_quotes(record, "requirements", "established in China are not eligible")
    general = annex("china_ia" if "Innovation Action" in (record.action_type or "") and
                    "Research" not in (record.action_type or "") else "china_ria", pdf_dir)
    china_proofs = [proof(record.source_document, p, q, pdf_dir) for p, q in china
                    if "controlled by China" not in q] or [general]
    if record.action_type:
        add("china_established", "Not a legal entity established in China",
            "INDETERMINATE" if country is None else ("NOT_SATISFIED" if country == "china" else "SATISFIED"),
            "Country missing or unrecognised." if country is None else
            ("Legal entities established in China are not eligible for this topic." if country == "china"
             else f"Established in {profile.country}, not in China."), china_proofs)

    # 3. Topic exception: entities controlled by China (only where the topic conditions state it).
    control = topic_quotes(record, "requirements", "controlled by China")
    if control:
        value = profile.controlled_by_china
        add("china_control", "Not directly or indirectly controlled by China or by an entity established in China",
            "INDETERMINATE" if value is None else ("NOT_SATISFIED" if value else "SATISFIED"),
            "Control by China not declared." if value is None else
            ("Entities controlled by China are not eligible for this topic." if value
             else "Declared not controlled by China or by an entity established in China."),
            [proof(record.source_document, p, q, pdf_dir) for p, q in control])

    # 4. Entities established in Russia, Belarus or non-government controlled territories of Ukraine.
    evidence = [annex("russia", pdf_dir), annex("russia_any", pdf_dir)]
    if country is None:
        add("russia_belarus", "Not established in Russia, Belarus or non-government controlled territories of "
            "Ukraine", "INDETERMINATE", "Country missing or unrecognised.", evidence)
    elif country in ("russia", "belarus"):
        add("russia_belarus", "Not established in Russia, Belarus or non-government controlled territories of "
            "Ukraine", "NOT_SATISFIED", f"Legal entities established in {profile.country} are not eligible to "
            "participate in any capacity (exceptions only case by case).", evidence)
    elif country == "ukraine":
        add("russia_belarus", "Not established in Russia, Belarus or non-government controlled territories of "
            "Ukraine", "INDETERMINATE", "Only entities in non-government controlled territories of Ukraine are "
            "excluded; the profile does not say where in Ukraine the entity is established.", evidence)
    else:
        add("russia_belarus", "Not established in Russia, Belarus or non-government controlled territories of "
            "Ukraine", "SATISFIED", f"Established in {profile.country}.", evidence)

    # 5. Consortium composition (General Annex B; the topic conditions state no other composition).
    composition = [annex("consortium", pdf_dir)]
    partners = profile.consortium_countries
    if not partners or not any(c.strip() for c in partners):
        add("consortium", "Consortium of at least three independent legal entities from different countries",
            "INDETERMINATE", "Countries of the consortium's independent beneficiaries not provided.", composition)
    else:
        keys = [_key(c) for c in partners if c.strip()]
        ms, ac = {k for k in keys if k in member_states}, {k for k in keys if k in associated}
        unknown = [c for c in partners if c.strip() and _key(c) not in member_states | associated]
        if ms and len(ms | ac) >= 3:
            add("consortium", "Consortium of at least three independent legal entities from different countries",
                "SATISFIED", f"{len(ms | ac)} different countries among Member States and Associated Countries, "
                f"{len(ms)} of them Member State(s); independence of the entities is as declared.", composition)
        elif unknown:
            add("consortium", "Consortium of at least three independent legal entities from different countries",
                "INDETERMINATE", "Not enough Member States/Associated Countries recognised; unrecognised: "
                f"{', '.join(unknown)} (the JRC and international European research organisations count as a "
                "Member State, see p. 13).", composition)
        else:
            add("consortium", "Consortium of at least three independent legal entities from different countries",
                "NOT_SATISFIED", f"{len(ms | ac)} different eligible country(ies), {len(ms)} Member State(s): "
                "at least three countries including one Member State are required.", composition)

    # 6. Gender equality plan (General Annex B, pp. 17-18).
    gep = [annex("gep", pdf_dir)]
    kind = profile.organisation_type
    in_ms_ac = country in member_states | associated if country else None
    if kind is None or country is None:
        add("gender_equality_plan", "Gender equality plan (public bodies, research organisations, higher "
            "education establishments)", "INDETERMINATE", "Organisation type or country missing or unrecognised.", gep)
    elif not in_ms_ac:
        add("gender_equality_plan", "Gender equality plan (public bodies, research organisations, higher "
            "education establishments)", "NOT_APPLICABLE", "Not applicable: the requirement concerns legal entities "
            "from Member States and Associated Countries.", gep)
    elif kind in GEP_EXEMPT:
        add("gender_equality_plan", "Gender equality plan (public bodies, research organisations, higher "
            "education establishments)", "NOT_APPLICABLE", "Not applicable to this organisation type.",
            [*gep, annex("gep_exempt", pdf_dir)])
    elif kind in GEP_TYPES:
        value = profile.has_gender_equality_plan
        add("gender_equality_plan", "Gender equality plan (public bodies, research organisations, higher "
            "education establishments)", "INDETERMINATE" if value is None else
            ("SATISFIED" if value else "NOT_SATISFIED"),
            "Gender equality plan not declared." if value is None else
            ("Declared: a gender equality plan meeting the minimum requirements is in place." if value else
             "Required at the moment of grant signature for this organisation type."), gep)
    else:
        add("gender_equality_plan", "Gender equality plan (public bodies, research organisations, higher "
            "education establishments)", "INDETERMINATE", "This organisation type is not named by the rule; check "
            "whether it is a public body, research organisation or higher education establishment.", gep)

    # 7. Topic condition: use of Copernicus and/or Galileo/EGNOS when satellite data are used.
    satellite = topic_quotes(record, "requirements", "Copernicus")
    if satellite:
        value = profile.uses_satellite_data
        add("copernicus_galileo", "If satellite data are used: use Copernicus and/or Galileo/EGNOS",
            "INDETERMINATE" if value is not False else "NOT_APPLICABLE",
            "Use of satellite data not declared." if value is None else
            ("Not applicable: the project does not use satellite data." if value is False else
             "The project must use Copernicus and/or Galileo/EGNOS: a commitment to describe in the proposal, "
             "not verifiable here."),
            [proof(record.source_document, p, q, pdf_dir) for p, q in satellite])

    statuses = [c.status for c in criteria if c.status != "NOT_APPLICABLE"]
    na = len(criteria) - len(statuses)
    if not statuses:
        overall, summary = "INDETERMINATE", "No applicable condition could be assessed."
    elif "NOT_SATISFIED" in statuses:
        overall, summary = "NOT_SATISFIED", (f"{statuses.count('NOT_SATISFIED')} documented condition(s) are not met "
                                             "by this profile.")
    elif "INDETERMINATE" in statuses:
        overall, summary = "INDETERMINATE", (f"Incomplete assessment: {statuses.count('INDETERMINATE')} condition(s) "
                                             "could not be assessed.")
    else:
        overall, summary = "SATISFIED", ("Every applicable assessed condition is satisfied by the declared profile. "
                                         "This does not establish eligibility: see the conditions not assessed.")
    if na:
        summary += f" {na} condition(s) do not apply to this profile (NOT_APPLICABLE, not counted as satisfied)."
    not_assessed = [
        Criterion(id="eligible_activities", criterion="Proposal content corresponds to the topic description",
                  status="INDETERMINATE", justification="Assessed by the granting authority on the proposal.",
                  evidence=[annex("activities", pdf_dir)]),
        Criterion(id="restrictive_measures", criterion="Not subject to EU restrictive measures",
                  status="INDETERMINATE", justification="Not checkable from the profile.",
                  evidence=[annex("restrictive", pdf_dir)]),
        Criterion(id="capacity_exclusion", criterion="Financial and operational capacity; exclusion criteria",
                  status="INDETERMINATE", justification="Checked by the granting authority (General Annex C).",
                  evidence=[annex("capacity", pdf_dir)]),
    ]
    return EligibilityResult(topic_id=record.topic_id, overall=overall, summary=summary, criteria=criteria,
                             not_assessed=not_assessed)


# --- documents to prepare -------------------------------------------------------------------------------

def required_documents(record: CallRecord, pdf_dir: Path = DEFAULT_PDF_DIR) -> DocumentsResult:
    pdf_dir = Path(pdf_dir)
    documents: list[RequiredDocument] = []
    missing: list[str] = []

    def add(name, status, stage, requirement, evidence, **extra):
        if not all(p.verified for p in evidence):
            status = "UNDETERMINED"
            extra["condition"] = "The supporting text could not be verified on the cited PDF page."
        documents.append(RequiredDocument(name=name, status=status, stage=stage, requirement=requirement,
                                          evidence=evidence, **extra))

    def topic(field):
        return [proof(record.source_document, p, q, pdf_dir) for p, q in topic_quotes(record, field)]

    add("Application form, Part A", "MANDATORY", "submission",
        "Administrative information about the applicant organisations, budget summary and call-specific questions.",
        [annex("part_a", pdf_dir), annex("complete", pdf_dir)], format="Filled in directly online in the Funding "
        "& Tenders Portal submission system.")

    # Part B page limit: topic exception, else the General Annex A rule for the topic's funding model.
    action = record.action_type or ""
    ria_or_ia = action in ("Research and Innovation Actions", "Innovation Actions")
    if record.page_limit:
        limit, limit_proof, note = record.page_limit, topic("page_limit"), "Page limit set by the topic conditions."
    elif record.lump_sum is True and ria_or_ia:
        limit, limit_proof = 45, [annex("limit_lump", pdf_dir), *topic("lump_sum")]
        note = "Lump sum topic: 45-page limit for Research and Innovation / Innovation actions."
    elif record.lump_sum is False and ria_or_ia:
        limit, limit_proof = 40, [annex("limit_general", pdf_dir), *topic("lump_sum")]
        note = "No lump sum in the topic's legal and financial set-up: general 40-page limit for a full application."
    else:
        limit, limit_proof, note = None, [], None
        missing.append("Part B page limit: the topic's funding model or type of action was not found.")
    # shortcut: assumes a single-stage call (true for the catalog topics); two-stage first stages have 10 pages.
    add("Application form, Part B (technical description)", "MANDATORY", "submission",
        "Technical description of the project, structured as instructed in the submission form.",
        [annex("part_b", pdf_dir), annex("forms", pdf_dir), *limit_proof], page_limit=limit,
        format="Portal form (not the information templates on the topic page), assembled and uploaded as PDF.",
        condition=note)

    add("Plan for the exploitation and dissemination of results, including communication activities", "MANDATORY",
        "submission", "Required in the application unless the topic conditions provide otherwise.",
        [annex("exploitation", pdf_dir)])

    if record.lump_sum is True:
        add("Detailed budget table", "MANDATORY", "submission",
            "Estimated budget of the lump sum proposal, used to justify and/or fix the lump sum amount.",
            [annex("budget_table", pdf_dir), *topic("lump_sum"), annex("budget_table_exception", pdf_dir)],
            condition="Exceptionally, the lump sum decision may state that it is not required.")
    elif record.lump_sum is None:
        missing.append("Whether a detailed budget table is needed: the topic's funding model was not found.")

    add("Mandatory annexes and supporting documents", "UNDETERMINED", "submission",
        "The documents do not list them for this topic: they are shown in the submission system.",
        [annex("annexes", pdf_dir), annex("complete", pdf_dir)],
        format="PDF files (or other formats allowed by the system).")
    missing.append("The list of mandatory annexes and supporting documents (shown only in the submission system).")

    add("Participant Register registration (PIC)", "MANDATORY", "submission",
        "Beneficiaries and affiliated entities register before submitting; a validated PIC is needed only before "
        "grant signature.", [annex("pic", pdf_dir)])

    if topic_quotes(record, "requirements", "Joint Research Centre"):
        add("Possible contribution of the JRC (in the proposal)", "OPTIONAL", "submission",
            "The topic allows the JRC to participate; applicants may describe its possible contribution.",
            [*[proof(record.source_document, p, q, pdf_dir)
               for p, q in topic_quotes(record, "requirements", "Joint Research Centre")], annex("jrc", pdf_dir)],
            condition="The JRC does not take part in preparing or submitting the proposal.")

    add("Gender equality plan", "CONDITIONAL", "grant_preparation",
        "Must be in place at grant signature; a self-declaration is requested in the Participant Register.",
        [annex("gep", pdf_dir), annex("gep_declaration", pdf_dir)],
        condition="Public bodies, research organisations and higher education establishments from Member States "
                  "or Associated Countries.")
    add("Documents showing legal status and origin", "MANDATORY", "grant_preparation",
        "Uploaded for the validation of each beneficiary and affiliated entity.", [annex("legal_docs", pdf_dir)])
    add("Declaration of honour", "MANDATORY", "grant_preparation",
        "Signed by each participant before the grant is signed.", [annex("honour", pdf_dir)])
    add("Further documents (legal entity validation, financial capacity, bank account)", "CONDITIONAL",
        "grant_preparation", "Only if the granting authority asks for them.", [annex("later_docs", pdf_dir)])
    return DocumentsResult(topic_id=record.topic_id, documents=documents, missing=missing)


def countries(pdf_dir: Path = DEFAULT_PDF_DIR) -> dict:
    """Country lists eligible for funding (for the profile form), each with its verified source."""
    return {name: {"countries": names, "evidence": p.model_dump()} for name, (p, names) in
            country_lists(Path(pdf_dir)).items()}
