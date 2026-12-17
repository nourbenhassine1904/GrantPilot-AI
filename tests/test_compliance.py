"""Eligibility pre-check and documents to prepare: rules, evidence verification, API and MCP tools."""

from contextlib import closing
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from mcp import Client

from grantpilot import api, catalog, compliance, mcp_server
from grantpilot.catalog import CallRecord, Evidence
from grantpilot.compliance import EligibilityProfile as Profile

TOPIC = "HORIZON-CL5-2027-05-D4-06"
CHINA = "Legal entities established in China are not eligible to participate in both Research and Innovation " \
        "Actions (RIAs) and Innovation Actions (IAs) falling under this destination."
CONTROL = "entities established in an eligible country but which are directly or indirectly controlled by China or " \
          "by a legal entity established in China are not eligible to participate in the action."
SATELLITE = "If projects use satellite-based earth observation, positioning, navigation and/or related timing data " \
            "and services, beneficiaries must make use of Copernicus and/or Galileo/EGNOS"
JRC = "The Joint Research Centre (JRC) may participate as member of the consortium selected for funding"
LUMP = "Eligible costs will take the form of a lump sum"
COUNTRY_PAGES = {
    11: "the Member States of the European Union, including their outermost regions: France, Germany, Italy. – the "
        "Overseas Countries and Territories (OCTs) linked to the Member States: Aruba (NL). – countries associated to "
        "Horizon Europe30; Norway, Kosovo31, United Kingdom 32 . Other third countries may become associated",
    12: "the following low- and middle-income countries:33. Belarus, Kenya, Palestine34. Legal entities which are "
        "established in countries not listed above",
}


def record(topic_id=TOPIC, action="Innovation Actions", lump_sum=True, page_limit=None, requirements=(),
           control=True, satellite=True, jrc=False) -> CallRecord:
    quotes = [(190, CHINA)] + [(201, q) for q, on in ((CONTROL, control), (SATELLITE, satellite), (JRC, jrc)) if on]
    quotes += [(201, q) for q in requirements]
    evidence = [Evidence(field="requirements", page=p, quote=q) for p, q in quotes]
    values = {"action_type": action} if action else {}
    if action:
        evidence.append(Evidence(field="action_type", page=201, quote=action))
    if lump_sum is not None:
        values["lump_sum"] = lump_sum
        evidence.append(Evidence(field="lump_sum", page=202, quote=LUMP if lump_sum else "The rules are described"))
    if page_limit:
        values["page_limit"] = page_limit
        evidence.append(Evidence(field="page_limit", page=201, quote=f"the page limit is increased to {page_limit} pages."))
    return CallRecord(topic_id=topic_id, source_document="cluster5.pdf", requirements=[q for _, q in quotes],
                      source_pages=sorted({e.page for e in evidence}), evidence_quotes=evidence, **values)


@pytest.fixture
def pages(monkeypatch):
    """Fake PDF pages holding every quoted text; tests delete text to simulate a wrong citation."""
    texts: dict[tuple[str, int], str] = {}
    for page, quote in compliance.Q.values():
        texts[(compliance.ANNEXES, page)] = texts.get((compliance.ANNEXES, page), "") + " " + quote
    for page, text in COUNTRY_PAGES.items():
        texts[(compliance.ANNEXES, page)] = texts.get((compliance.ANNEXES, page), "") + " " + text
    for e in record(jrc=True, page_limit=60).evidence_quotes + record(lump_sum=False).evidence_quotes:
        texts[("cluster5.pdf", e.page)] = texts.get(("cluster5.pdf", e.page), "") + " " + e.quote
    monkeypatch.setattr(compliance, "page_text", lambda pdf_dir, doc, page: texts.get((doc, page)))
    return texts


def by_id(result):
    return {c.id: c for c in result.criteria}


FULL = Profile(country="France", organisation_type="research_organisation", has_gender_equality_plan=True,
               controlled_by_china=False, uses_satellite_data=False, consortium_countries=["France", "Italy", "Norway"])


# --- eligibility --------------------------------------------------------------------------------------

def test_profile_satisfying_every_documented_criterion(pages):
    result = compliance.check_eligibility(record(), FULL)
    # P1: "no satellite data" makes the Copernicus condition NOT_APPLICABLE, no longer SATISFIED.
    statuses = {c.id: c.status for c in result.criteria}
    assert statuses.pop("copernicus_galileo") == "NOT_APPLICABLE"
    assert set(statuses.values()) == {"SATISFIED"} and result.overall == "SATISFIED"
    assert "1 condition(s) do not apply to this profile" in result.summary
    assert "does not establish eligibility" in result.summary  # never "eligible"
    assert {c.id for c in result.not_assessed} == {"eligible_activities", "restrictive_measures", "capacity_exclusion"}
    funding = by_id(result)["funding_country"]
    assert funding.justification == "France is listed as a Member State."
    assert (funding.evidence[0].document, funding.evidence[0].page, funding.evidence[0].verified) == (
        "general_annexes.pdf", 11, True)
    assert "organisme financeur" in result.disclaimer_fr and "not an official" in result.disclaimer


def test_profile_contradicting_criteria_is_not_satisfied(pages):
    result = compliance.check_eligibility(record(), FULL.model_copy(update={
        "has_gender_equality_plan": False, "controlled_by_china": True}))
    criteria = by_id(result)
    assert criteria["gender_equality_plan"].status == "NOT_SATISFIED"
    assert criteria["china_control"].status == "NOT_SATISFIED"
    assert criteria["china_control"].evidence[0].quote == CONTROL  # the topic's own condition, not a topic page
    assert result.overall == "NOT_SATISFIED" and result.summary.startswith("2 documented condition(s)")


def test_entity_established_in_china_or_russia(pages):
    china = by_id(compliance.check_eligibility(record(), Profile(country="China")))
    assert china["china_established"].status == "NOT_SATISFIED"
    assert china["china_established"].evidence[0].quote == CHINA and china["china_established"].evidence[0].page == 190
    assert china["funding_country"].status == "INDETERMINATE"  # not listed: funding only exceptionally
    belarus = by_id(compliance.check_eligibility(record(), Profile(country="Belarus")))
    assert belarus["funding_country"].status == "SATISFIED"  # listed as low/middle income...
    assert belarus["russia_belarus"].status == "NOT_SATISFIED"  # ...but excluded from participation
    assert by_id(compliance.check_eligibility(record(), Profile(country="Ukraine")))["russia_belarus"].status == \
        "INDETERMINATE"


def test_incomplete_profile_is_indeterminate_not_eligible(pages):
    result = compliance.check_eligibility(record(), Profile())
    assert {c.status for c in result.criteria} == {"INDETERMINATE"}
    assert result.overall == "INDETERMINATE" and result.summary.startswith("Incomplete assessment")


def test_mixed_statuses_and_prudent_overall(pages):
    profile = Profile(country="Kenya", organisation_type="ngo", controlled_by_china=False,
                      consortium_countries=["Kenya", "Norway"])
    result = compliance.check_eligibility(record(), profile)
    statuses = {c.id: c.status for c in result.criteria}
    assert statuses["funding_country"] == "SATISFIED"  # listed low/middle-income country
    assert statuses["gender_equality_plan"] == "NOT_APPLICABLE"  # outside Member/Associated Countries (P1)
    assert statuses["copernicus_galileo"] == "INDETERMINATE"  # satellite use not declared
    assert statuses["consortium"] == "INDETERMINATE"  # Kenya unrecognised for composition, too few countries
    assert result.overall == "INDETERMINATE"
    too_small = compliance.check_eligibility(record(), FULL.model_copy(update={"consortium_countries": ["France",
                                                                                                         "Norway"]}))
    assert by_id(too_small)["consortium"].status == "NOT_SATISFIED" and too_small.overall == "NOT_SATISFIED"


def test_country_lists_come_from_the_pdf_text(pages):
    lists = compliance.country_lists(Path("x"))
    assert lists["Associated Country"][1] == ["Norway", "Kosovo", "United Kingdom"]  # footnote digits removed
    assert lists["Overseas Country or Territory"][1] == ["Aruba"]
    assert lists["low- or middle-income country"][1] == ["Belarus", "Kenya", "Palestine"]


def test_criteria_without_documentary_basis_are_not_invented(pages):
    bare = record(control=False, satellite=False, action=None)
    ids = {c.id for c in compliance.check_eligibility(bare, FULL).criteria}
    assert "china_control" not in ids and "copernicus_galileo" not in ids  # not in this topic's conditions
    assert "china_established" not in ids  # the rule depends on the type of action, which is unknown


def test_citation_absent_from_its_page_makes_the_criterion_indeterminate(pages):
    page, quote = compliance.Q["gep"]
    pages[(compliance.ANNEXES, page)] = pages[(compliance.ANNEXES, page)].replace(quote, "")
    gep = by_id(compliance.check_eligibility(record(), FULL))["gender_equality_plan"]
    assert gep.status == "INDETERMINATE" and "could not be verified" in gep.justification
    assert gep.evidence[0].verified is False


def test_missing_pdfs_assess_nothing(monkeypatch):
    monkeypatch.setattr(compliance, "page_text", lambda *args: None)
    result = compliance.check_eligibility(record(), FULL)
    assert {c.status for c in result.criteria} == {"INDETERMINATE"} and result.overall == "INDETERMINATE"


def test_profile_validation():
    with pytest.raises(ValueError):
        Profile(organisation_type="company")
    with pytest.raises(ValueError):
        Profile(salary=3)  # unknown fields are rejected, not ignored


# --- documents to prepare -------------------------------------------------------------------------------

def docs(result):
    return {d.name: d for d in result.documents}


def test_mandatory_documents_with_verified_sources(pages):
    result = docs(compliance.required_documents(record()))
    part_a = result["Application form, Part A"]
    assert part_a.status == "MANDATORY" and part_a.stage == "submission"
    assert all(p.verified for d in result.values() for p in d.evidence)
    assert result["Declaration of honour"].stage == "grant_preparation"


def test_conditional_and_optional_documents(pages):
    result = docs(compliance.required_documents(record(jrc=True)))
    assert result["Gender equality plan"].status == "CONDITIONAL" and "Public bodies" in result["Gender equality plan"].condition
    assert result["Possible contribution of the JRC (in the proposal)"].status == "OPTIONAL"
    assert "Possible contribution of the JRC (in the proposal)" not in docs(compliance.required_documents(record()))
    budget = result["Detailed budget table"]  # only for lump sum topics
    assert budget.status == "MANDATORY" and "Exceptionally" in budget.condition
    assert "Detailed budget table" not in docs(compliance.required_documents(record(lump_sum=False)))


@pytest.mark.parametrize(("lump_sum", "page_limit", "expected", "source_page"), [
    (True, None, 45, 202),   # General Annex A lump sum rule + the topic's lump sum sentence
    (False, None, 40, 202),  # general rule + the topic's set-up row without lump sum
    (True, 60, 60, 201),     # the topic's own exception wins
])
def test_part_b_page_limit_is_cited(pages, lump_sum, page_limit, expected, source_page):
    part_b = docs(compliance.required_documents(record(lump_sum=lump_sum, page_limit=page_limit)))[
        "Application form, Part B (technical description)"]
    assert part_b.page_limit == expected
    assert any(p.document == "cluster5.pdf" and p.page == source_page for p in part_b.evidence)


def test_document_without_a_stated_page_limit(pages):
    result = compliance.required_documents(record(lump_sum=None))
    part_b = docs(result)["Application form, Part B (technical description)"]
    assert part_b.page_limit is None and part_b.status == "MANDATORY"
    assert any("Part B page limit" in m for m in result.missing)
    assert docs(result)["Mandatory annexes and supporting documents"].status == "UNDETERMINED"


def test_topic_without_enough_documentary_information(monkeypatch):
    monkeypatch.setattr(compliance, "page_text", lambda *args: None)  # sources unavailable
    result = compliance.required_documents(record(action=None, lump_sum=None))
    assert {d.status for d in result.documents} == {"UNDETERMINED"}
    assert len(result.missing) >= 3


# --- API and MCP --------------------------------------------------------------------------------------

@pytest.fixture
def db_path(tmp_path):
    path = tmp_path / "catalog.db"
    with closing(catalog.open_catalog(path)) as db:
        catalog.save_call(db, record(jrc=True))
    return path


def test_api_endpoints(pages, db_path):
    client = TestClient(api.create_app(db_path, agent_runner=lambda q: None))
    body = client.post(f"/calls/{TOPIC}/eligibility", json=FULL.model_dump()).json()
    assert body["overall"] == "SATISFIED" and len(body["criteria"]) == 7 and body["disclaimer_fr"]
    assert client.post(f"/calls/{TOPIC}/eligibility", json={}).json()["overall"] == "INDETERMINATE"
    assert client.post(f"/calls/{TOPIC}/eligibility", json={"organisation_type": "company"}).status_code == 422
    assert client.post("/calls/HORIZON-X/eligibility", json={}).status_code == 404
    documents = client.get(f"/calls/{TOPIC}/documents").json()
    assert documents["documents"][1]["page_limit"] == 45
    assert client.get("/calls/HORIZON-CL5-2027-05/documents").status_code == 404
    assert client.get("/eligibility/countries").json()["Member State"]["countries"] == ["France", "Germany", "Italy"]


def test_mcp_tools_return_structured_results_without_loading_search(pages, db_path):
    import asyncio

    searches = []

    async def scenario():
        server = mcp_server.create_server(db_path, document_search=lambda q, k: searches.append(q) or [])
        async with Client(server) as client:
            eligibility = await client.call_tool("check_eligibility", {"topic_id": TOPIC, "country": "China"})
            documents = await client.call_tool("list_required_documents", {"topic_id": TOPIC})
            unknown = await client.call_tool("list_required_documents", {"topic_id": "HORIZON-CL5-2027-05"})
            invalid = await client.call_tool("check_eligibility", {"topic_id": TOPIC, "organisation_type": "x"})
            return eligibility, documents, unknown, invalid

    eligibility, documents, unknown, invalid = asyncio.run(scenario())
    assert eligibility.structured_content["overall"] == "NOT_SATISFIED"
    assert {c["id"] for c in eligibility.structured_content["criteria"]} >= {"china_established", "china_control"}
    assert documents.structured_content["documents"][0]["name"] == "Application form, Part A"
    assert unknown.is_error and "Unknown topic in catalog" in unknown.content[0].text
    assert invalid.is_error
    assert searches == []  # no MiniLM / BM25 work for these tools


# --- real documents (skipped when the git-ignored PDFs or catalog are absent) ------------------------------

REAL = Path("data/raw/general_annexes.pdf").is_file() and api.DEFAULT_DB.is_file()


@pytest.mark.skipif(not REAL, reason="needs data/raw PDFs and data/processed/catalog.db")
def test_real_documents_and_catalog():
    assert all(compliance.annex(k, compliance.DEFAULT_PDF_DIR).verified for k in compliance.Q)
    lists = compliance.country_lists(compliance.DEFAULT_PDF_DIR)
    assert [len(lists[k][1]) for k in ("Member State", "Associated Country")] == [27, 22]
    with closing(catalog.open_catalog(api.DEFAULT_DB)) as db:
        d4_06 = catalog.get_call(db, TOPIC)
        result = compliance.check_eligibility(d4_06, FULL)
        assert result.overall == "SATISFIED" and all(p.verified for c in result.criteria for p in c.evidence)
        limits = {t: docs(compliance.required_documents(catalog.get_call(db, t)))[
            "Application form, Part B (technical description)"].page_limit for t in (
            "HORIZON-CL5-2026-09-D4-01", "HORIZON-CL5-2026-09-D4-03", "HORIZON-CL5-2027-02-D3-24", TOPIC)}
        assert limits == {"HORIZON-CL5-2026-09-D4-01": 45, "HORIZON-CL5-2026-09-D4-03": 45,
                          "HORIZON-CL5-2027-02-D3-24": 40, TOPIC: 45}



# --- P1 stabilisation: NOT_APPLICABLE is never counted as satisfied -------------------------------------------

def test_unrecognised_country_and_blank_consortium_are_unknown(pages):
    profile = Profile(country="Frnace", organisation_type="higher_education", consortium_countries=[" "])
    result = compliance.check_eligibility(record(), profile)
    assert result.overall == "INDETERMINATE"
    for key in ("funding_country", "china_established", "russia_belarus", "gender_equality_plan", "consortium"):
        assert by_id(result)[key].status == "INDETERMINATE"


def test_not_applicable_rules_are_reported_as_such(pages):
    sme = by_id(compliance.check_eligibility(record(), FULL.model_copy(update={"organisation_type": "private_for_profit"})))
    assert sme["gender_equality_plan"].status == "NOT_APPLICABLE"  # GEP rule exempts private for-profit entities
    assert sme["gender_equality_plan"].evidence[-1].page == 18
    russia = by_id(compliance.check_eligibility(record(), Profile(country="Russia", organisation_type="ngo")))
    assert russia["gender_equality_plan"].status == "NOT_APPLICABLE"  # elp-01: was shown as SATISFIED


def test_overall_ignores_not_applicable_but_never_upgrades_unknowns(pages):
    # Only NOT_APPLICABLE + INDETERMINATE: the overall must stay INDETERMINATE, never SATISFIED.
    result = compliance.check_eligibility(record(), Profile(country="Russia", organisation_type="ngo",
                                                            uses_satellite_data=False))
    assert result.overall == "NOT_SATISFIED"  # Russia exclusion still decides
    unknown = compliance.check_eligibility(record(), Profile(uses_satellite_data=False))
    assert by_id(unknown)["copernicus_galileo"].status == "NOT_APPLICABLE"
    assert unknown.overall == "INDETERMINATE" and "do not apply" in unknown.summary


def test_unverified_evidence_turns_not_applicable_into_indeterminate(pages):
    for page, quote in [compliance.Q["gep"], compliance.Q["gep_exempt"]]:
        pages[(compliance.ANNEXES, page)] = pages[(compliance.ANNEXES, page)].replace(quote, "")
    sme = by_id(compliance.check_eligibility(record(), FULL.model_copy(update={"organisation_type": "private_for_profit"})))
    assert sme["gender_equality_plan"].status == "INDETERMINATE"
