import json
import re
from contextlib import closing
from datetime import date
from pathlib import Path

import pytest
from pydantic import ValidationError

from grantpilot import catalog, cli
from grantpilot.catalog import CallRecord, Evidence
from grantpilot.catalog.extract import BUDGET

CLUSTER5 = Path("data/raw/cluster5.pdf")


def record(topic_id="HORIZON-T-2026-01-D1-01", **values) -> CallRecord:
    """Minimal record whose evidence is generated for each value given."""
    evidence = [Evidence(field=f, page=3, quote=str(v)) for f, v in values.items()]
    requirements = values.pop("requirements", [])
    evidence = [e for e in evidence if e.field != "requirements"]
    evidence += [Evidence(field="requirements", page=4, quote=r) for r in requirements]
    return CallRecord(
        topic_id=topic_id, source_document="wp.pdf", requirements=requirements,
        source_pages=sorted({e.page for e in evidence}), evidence_quotes=evidence, **values,
    )


@pytest.fixture
def db(tmp_path):
    connection = catalog.open_catalog(tmp_path / "nested" / "catalog.db")
    yield connection
    connection.close()


def test_missing_values_stay_null_or_empty():
    empty = record()
    assert empty.title is None and empty.deadline is None and empty.indicative_budget is None
    assert empty.requirements == [] and empty.source_pages == [] and empty.source_url is None


def test_value_without_evidence_is_rejected():
    with pytest.raises(ValidationError, match="values without evidence"):
        CallRecord(topic_id="T", source_document="wp.pdf", title="Unsupported title")
    with pytest.raises(ValidationError, match="requirement"):
        CallRecord(topic_id="T", source_document="wp.pdf", requirements=["Unsupported rule"])
    with pytest.raises(ValidationError, match="source_pages"):
        CallRecord(
            topic_id="T", source_document="wp.pdf", title="X", source_pages=[1, 9],
            evidence_quotes=[Evidence(field="title", page=1, quote="X")],
        )


def test_import_is_idempotent_and_updates_in_place(db):
    catalog.save_call(db, record(title="Old title"))
    catalog.save_call(db, record(title="New title"))
    assert db.execute("SELECT count(*) FROM calls").fetchone()[0] == 1
    assert catalog.get_call(db, "HORIZON-T-2026-01-D1-01").title == "New title"


def test_round_trip_keeps_evidence_dates_and_lists(db):
    saved = record(title="Smart buildings", deadline="2026-09-15", indicative_budget=15.75,
                   requirements=["TRL 4-5 by the end of the project."])
    catalog.save_call(db, saved)
    loaded = catalog.get_call(db, saved.topic_id)
    assert loaded == saved
    assert loaded.deadline == date(2026, 9, 15)
    assert catalog.get_call(db, "UNKNOWN") is None


def test_search_filters(db):
    catalog.save_call(db, record("A", title="Smart buildings", domain="Energy use",
                                 action_type="Innovation Actions", deadline="2026-09-15"))
    catalog.save_call(db, record("B", title="AI for grids", domain="Energy supply",
                                 action_type="Research and Innovation Actions", deadline="2027-03-31"))
    catalog.save_call(db, record("C", title="No deadline in source"))
    ids = lambda filters: [r.topic_id for r in catalog.search_calls(db, filters)]
    assert ids(None) == ["A", "B", "C"]  # dated first, missing deadlines last
    assert ids({"keyword": "smart"}) == ["A"]
    assert ids({"domain": "supply"}) == ["B"]
    assert ids({"action_type": "research"}) == ["B"]
    assert ids({"deadline_to": "2026-12-31"}) == ["A"]
    assert ids({"deadline_from": date(2027, 1, 1)}) == ["B"]
    with pytest.raises(ValidationError):
        catalog.search_calls(db, {"budget_min": 1})


def test_requirements_keep_page_and_quote(db):
    catalog.save_call(db, record(requirements=["Rule one.", "Rule two."]))
    found = catalog.get_call_requirements(db, "HORIZON-T-2026-01-D1-01")
    assert [(e.page, e.quote) for e in found] == [(4, "Rule one."), (4, "Rule two.")]
    with pytest.raises(ValueError, match="Unknown topic"):
        catalog.get_call_requirements(db, "UNKNOWN")


def test_compare_side_by_side_with_missing_values(db):
    catalog.save_call(db, record("A", title="First", indicative_budget=20.0))
    catalog.save_call(db, record("B", title="Second"))
    compared = catalog.compare_calls(db, ["A", "B"])
    assert compared["title"] == {"A": "First", "B": "Second"}
    assert compared["indicative_budget"] == {"A": 20.0, "B": None}
    assert "evidence_quotes" not in compared
    with pytest.raises(ValueError, match="at least two"):
        catalog.compare_calls(db, ["A", "A"])
    with pytest.raises(ValueError, match="Unknown topic"):
        catalog.compare_calls(db, ["A", "UNKNOWN"])


def test_extract_cites_found_values_and_leaves_the_rest_null(tmp_path, make_pdf):
    topic = "HORIZON-CL5-2099-01-D9-99"
    path = make_pdf(tmp_path / "wp.pdf", [
        f"Contents\n{topic}: Synthetic topic title ........ 2",  # table of contents: not a section
        f"{topic}: Synthetic topic title\nCall: SYNTHETIC CALL\nNo conditions table here.",
    ])
    extracted = catalog.extract_topic(path, topic)
    assert extracted.title == "Synthetic topic title"
    assert extracted.evidence_quotes == [
        Evidence(field="title", page=2, quote=f"{topic}: Synthetic topic title"),
    ]
    assert extracted.source_pages == [2]
    assert extracted.call_id is None and extracted.deadline is None and extracted.requirements == []
    with pytest.raises(ValueError, match="No detailed section"):
        catalog.extract_topic(path, "HORIZON-CL5-2099-01-D9-00")


USE = "Efficient, sustainable and inclusive energy use"
SUPPLY = "Sustainable, secure and competitive energy supply"
# topic: (call_id, action type, opening, deadline, budget, domain, domain page, detail page,
#         destination-restriction page, source pages) -- read by hand in cluster5.pdf.
EXPECTED = {
    "HORIZON-CL5-2026-09-D4-01": ("HORIZON-CL5-2026-09", "Research and Innovation Actions", "2026-05-05",
                                  "2026-09-15", 15.75, USE, 190, 191, 190, [31, 32, 190, 191]),
    "HORIZON-CL5-2026-09-D4-03": ("HORIZON-CL5-2026-09", "Innovation Actions", "2026-05-05",
                                  "2026-09-15", 15.75, USE, 190, 195, 190, [31, 32, 190, 195]),
    "HORIZON-CL5-2027-02-D3-24": ("HORIZON-CL5-2027-02", "Innovation Actions", "2026-12-03",
                                  "2027-03-31", 20.00, SUPPLY, 108, 172, 109, [38, 39, 40, 108, 109, 172]),
    "HORIZON-CL5-2027-05-D4-06": ("HORIZON-CL5-2027-05", "Innovation Actions", "2027-05-05",
                                  "2027-09-15", 15.75, USE, 190, 201, 190, [44, 45, 190, 201, 202]),  # p.202: lump sum row continued
}
real_pdf = pytest.mark.skipif(not CLUSTER5.exists(), reason="data/raw/cluster5.pdf is git-ignored; copy it locally")


@real_pdf
@pytest.mark.parametrize("topic_id", EXPECTED)
def test_real_cluster5_topics_match_manually_verified_values(topic_id):
    call_id, action, opening, deadline, budget, domain, domain_page, detail, restriction, pages = EXPECTED[topic_id]
    r = catalog.extract_topic(CLUSTER5, topic_id)  # also asserts every quote is on its page
    cited = {e.field: e for e in r.evidence_quotes if e.field != "requirements"}
    assert (r.call_id, r.action_type, r.programme) == (call_id, action, "Horizon Europe")
    assert (r.opening_date.isoformat(), r.deadline.isoformat()) == (opening, deadline)
    assert r.source_pages == pages and r.source_url is None

    # Domain: the exact destination heading, not a paragraph line.
    assert r.domain == domain
    assert (cited["domain"].page, cited["domain"].quote) == (domain_page, f"{domain} This Destination")

    # Budget: whole-topic total in EUR million, cited from the topic's own conditions table.
    assert r.indicative_budget == budget
    assert (cited["indicative_budget"].page, cited["indicative_budget"].quote) == (
        detail, f"The total indicative budget for the topic is EUR {budget:.2f} million.",
    )

    # Requirements: only this topic's table and its destination intro, nothing from neighbours.
    required = [e for e in r.evidence_quotes if e.field == "requirements"]
    assert [e.page for e in required] == [detail, detail, restriction]
    assert required[0].quote.startswith("The conditions are described in General Annex B.")
    assert required[1].quote.startswith("Activities are expected to achieve TRL")
    assert required[2].quote.startswith("Legal entities established in China are not eligible")
    assert [e.quote for e in required] == r.requirements

    # Funding model from the "Legal and financial set-up" row: D3-24 has no lump sum sentence.
    assert r.lump_sum is (topic_id != "HORIZON-CL5-2027-02-D3-24")
    assert r.page_limit is None  # no topic exception: the General Annex A limits apply


@real_pdf
def test_topic_page_limit_exception_is_extracted_with_its_sentence():
    r = catalog.extract_topic(CLUSTER5, "HORIZON-CL5-2026-10-D2-03")
    (cited,) = [e for e in r.evidence_quotes if e.field == "page_limit"]
    assert r.page_limit == 60 and cited.page == 91
    assert cited.quote == "Due to the complexity of the topic, the page limit for proposals is increased to 60 pages."


def test_budget_needs_explicit_topic_total_wording():
    assert re.search(BUDGET, "The total indicative budget for the topic is EUR 20.00 million.").group(1) == "20.00"
    # Per-project contributions or unknown units are not a topic budget.
    assert not re.search(BUDGET, "an EU contribution of around EUR 5.25 million would allow")
    assert not re.search(BUDGET, "The total indicative budget for the topic is 20.00.")


@real_pdf
def test_real_cli_shows_the_four_topics_and_rejects_unknown(capsys, tmp_path):
    db = ["--db", str(tmp_path / "catalog.db")]  # temporary: the real catalog is untouched
    assert cli.main(["catalog", "import", "--pdf", str(CLUSTER5), *db]) == 0
    assert "4 topics imported" in capsys.readouterr().out
    for topic_id in EXPECTED:
        assert cli.main(["catalog", "show", topic_id, *db]) == 0
        shown = json.loads(capsys.readouterr().out)
        assert shown["topic_id"] == topic_id and shown["evidence_quotes"]
    assert cli.main(["catalog", "show", "HORIZON-CL5-2099-99-D9-99", *db]) == 1
    captured = capsys.readouterr()
    assert not captured.out
    assert captured.err.strip() == "Error (ValueError): Unknown topic in catalog: HORIZON-CL5-2099-99-D9-99"


def test_cli_catalog_commands_without_qdrant(monkeypatch, capsys, tmp_path):
    def unexpected(*args):
        raise AssertionError("catalog commands must not use Qdrant")
    monkeypatch.setattr(cli, "connect", unexpected)
    monkeypatch.setattr(cli.catalog, "extract_topic", lambda pdf, topic_id: record(
        topic_id, title=f"Title {topic_id[-1]}", requirements=["Eligible if X."],
    ))
    db = ["--db", str(tmp_path / "catalog.db")]
    for _ in range(2):
        assert cli.main(["catalog", "import", "--topic", "T-1", "--topic", "T-2", *db]) == 0
    assert "2 topics imported" in capsys.readouterr().out
    assert cli.main(["catalog", "list", *db]) == 0
    assert capsys.readouterr().out.count('"topic_id"') == 2
    assert cli.main(["catalog", "search", "title 1", *db]) == 0
    assert '"T-1"' in (out := capsys.readouterr().out) and '"T-2"' not in out
    assert cli.main(["catalog", "show", "T-2", *db]) == 0
    assert '"evidence_quotes"' in capsys.readouterr().out
    assert cli.main(["catalog", "compare", "T-1", "T-2", *db]) == 0
    assert '"Title 2"' in capsys.readouterr().out
    assert cli.main(["catalog", "show", "UNKNOWN", *db]) == 1
    assert "Unknown topic" in capsys.readouterr().err


# topic: (expected contribution per project in EUR million, its page, number of projects, overview row page)
PER_PROJECT = {
    "HORIZON-CL5-2026-09-D4-01": (5.25, 191, 3, 32),
    "HORIZON-CL5-2026-09-D4-03": (5.25, 195, 3, 32),
    "HORIZON-CL5-2027-02-D3-24": (10.00, 172, 2, 40),
    "HORIZON-CL5-2027-05-D4-06": (5.25, 201, 3, 45),
}


@real_pdf
@pytest.mark.parametrize("topic_id", PER_PROJECT)
def test_real_per_project_contribution_and_number_of_projects(topic_id):
    contribution, contribution_page, projects, row_page = PER_PROJECT[topic_id]
    r = catalog.extract_topic(CLUSTER5, topic_id)
    cited = {e.field: e for e in r.evidence_quotes}
    assert r.expected_contribution_per_project == contribution
    assert cited["expected_contribution_per_project"].page == contribution_page
    assert f"around EUR {contribution:.2f} million" in cited["expected_contribution_per_project"].quote
    assert r.indicative_number_of_projects == projects
    row = cited["indicative_number_of_projects"]
    assert row.page == row_page and row.quote.startswith(f"{topic_id}:") and row.quote.endswith(f" | {projects}")


def test_old_catalog_schema_is_migrated_in_place(tmp_path):
    import sqlite3
    path = tmp_path / "old.db"
    with closing(sqlite3.connect(path)) as old:  # schema before the two per-project columns
        old.execute("CREATE TABLE calls (topic_id TEXT PRIMARY KEY, call_id TEXT, title TEXT, programme TEXT, "
                    "domain TEXT, action_type TEXT, opening_date TEXT, deadline TEXT, indicative_budget REAL, "
                    "requirements TEXT NOT NULL, source_document TEXT NOT NULL, source_url TEXT, "
                    "source_pages TEXT NOT NULL, evidence_quotes TEXT NOT NULL)")
        old.execute("INSERT INTO calls (topic_id, requirements, source_document, source_pages, evidence_quotes) "
                    "VALUES ('T', '[]', 'wp.pdf', '[]', '[]')")
        old.commit()
    with closing(catalog.open_catalog(path)) as db:
        legacy = catalog.get_call(db, "T")
        assert legacy.expected_contribution_per_project is None and legacy.indicative_number_of_projects is None
        catalog.save_call(db, record("U", title="New"))
        assert catalog.get_call(db, "U").title == "New"
