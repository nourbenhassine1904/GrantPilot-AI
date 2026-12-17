"""SQLite storage: one row per topic, upserted by topic_id so re-imports never duplicate."""

import json
import sqlite3
from pathlib import Path

from grantpilot.catalog.models import CallFilters, CallRecord, Evidence

LIST_FIELDS = ("requirements", "source_pages", "evidence_quotes")
COLUMNS = tuple(CallRecord.model_fields)
COMPARED_FIELDS = tuple(f for f in COLUMNS if f not in ("topic_id", "evidence_quotes"))
SCHEMA = """CREATE TABLE IF NOT EXISTS calls (
    topic_id TEXT PRIMARY KEY, call_id TEXT, title TEXT, programme TEXT, domain TEXT,
    action_type TEXT, opening_date TEXT, deadline TEXT, indicative_budget REAL,
    expected_contribution_per_project REAL, indicative_number_of_projects INTEGER,
    lump_sum INTEGER, page_limit INTEGER, requirements TEXT NOT NULL, source_document TEXT NOT NULL, source_url TEXT,
    source_pages TEXT NOT NULL, evidence_quotes TEXT NOT NULL
)"""


# Columns added after the first schema; existing databases are migrated in place (values stay NULL
# until the next `catalog import`).
ADDED_COLUMNS = {"expected_contribution_per_project": "REAL", "indicative_number_of_projects": "INTEGER",
                 "lump_sum": "INTEGER", "page_limit": "INTEGER"}


def open_catalog(path: Path) -> sqlite3.Connection:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute(SCHEMA)
    present = {row["name"] for row in connection.execute("PRAGMA table_info(calls)")}
    for column, kind in ADDED_COLUMNS.items():
        if column not in present:
            connection.execute(f"ALTER TABLE calls ADD COLUMN {column} {kind}")  # constants only
    connection.commit()
    return connection


def save_call(connection: sqlite3.Connection, record: CallRecord) -> None:
    row = record.model_dump(mode="json")
    for field in LIST_FIELDS:
        row[field] = json.dumps(row[field], ensure_ascii=False)
    updates = ", ".join(f"{c} = excluded.{c}" for c in COLUMNS if c != "topic_id")
    with connection:
        connection.execute(
            f"INSERT INTO calls ({', '.join(COLUMNS)}) VALUES ({', '.join('?' * len(COLUMNS))}) "
            f"ON CONFLICT(topic_id) DO UPDATE SET {updates}",
            [row[c] for c in COLUMNS],
        )


def _record(row: sqlite3.Row) -> CallRecord:
    data = dict(row)
    for field in LIST_FIELDS:
        data[field] = json.loads(data[field])
    return CallRecord.model_validate(data)


def search_calls(connection: sqlite3.Connection, filters: CallFilters | dict | None = None) -> list[CallRecord]:
    filters = CallFilters.model_validate(filters or {})
    # shortcut: SQLite lower() folds ASCII only; fine for these English documents.
    clauses, params = [], []
    if filters.keyword:
        clauses.append("instr(lower(topic_id || ' ' || coalesce(call_id, '') || ' ' || coalesce(title, '')"
                       " || ' ' || coalesce(domain, '') || ' ' || requirements), lower(?)) > 0")
        params.append(filters.keyword)
    for column in ("programme", "domain"):
        if value := getattr(filters, column):
            clauses.append(f"instr(lower(coalesce({column}, '')), lower(?)) > 0")
            params.append(value)
    if filters.action_type:
        # Keep abbreviated prefixes ("research"), but never match a suffix of another type.
        clauses.append("instr(lower(trim(action_type)), lower(?)) = 1")
        params.append(filters.action_type.strip())
    if filters.deadline_from:
        clauses.append("deadline >= ?")
        params.append(filters.deadline_from.isoformat())
    if filters.deadline_to:
        clauses.append("deadline <= ?")
        params.append(filters.deadline_to.isoformat())
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = connection.execute(
        f"SELECT * FROM calls {where} ORDER BY deadline IS NULL, deadline, topic_id", params,
    )
    return [_record(row) for row in rows]


def get_call(connection: sqlite3.Connection, topic_id: str) -> CallRecord | None:
    row = connection.execute("SELECT * FROM calls WHERE topic_id = ?", (topic_id,)).fetchone()
    return _record(row) if row else None


def field_pages(record: CallRecord) -> dict[str, list[int]]:
    """Field -> PDF pages of its recorded evidence quotes (never derived from source_pages)."""
    pages: dict[str, set[int]] = {}
    for evidence in record.evidence_quotes:
        pages.setdefault(evidence.field, set()).add(evidence.page)
    return {name: sorted(found) for name, found in pages.items()}


def unknown_topic_message(connection: sqlite3.Connection, topic_id: str) -> str:
    """Why a topic lookup failed; a call ID is a common confusion, so name the call's topics."""
    topics = [r.topic_id for r in search_calls(connection) if r.call_id == topic_id]
    if topics:
        return (f"{topic_id} is a call ID, not a topic ID. Topics of this call: {', '.join(topics)}. "
                f"Use search_funding_calls(keyword='{topic_id}') or get_funding_call with one of these topic IDs.")
    return f"Unknown topic in catalog: {topic_id}"


def _require(connection: sqlite3.Connection, topic_id: str) -> CallRecord:
    if (record := get_call(connection, topic_id)) is None:
        raise ValueError(f"Unknown topic in catalog: {topic_id}")
    return record


def get_call_requirements(connection: sqlite3.Connection, topic_id: str) -> list[Evidence]:
    """Requirements with the page and verbatim quote that support each one."""
    return [e for e in _require(connection, topic_id).evidence_quotes if e.field == "requirements"]


def compare_calls(connection: sqlite3.Connection, topic_ids: list[str]) -> dict[str, dict]:
    """Field -> {topic_id: value}, side by side; missing values stay None."""
    topic_ids = list(dict.fromkeys(topic_ids))
    if len(topic_ids) < 2:
        raise ValueError("Comparison requires at least two different topic IDs.")
    records = [_require(connection, t).model_dump(mode="json") for t in topic_ids]
    return {field: {r["topic_id"]: r[field] for r in records} for field in COMPARED_FIELDS}
