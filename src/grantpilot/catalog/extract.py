"""Extract one topic from a Horizon Europe work programme PDF, citing every value.

Layout used (verified on the 2026-2027 Cluster 5 work programme):
- detailed section: "<topic_id>: <title>" then a "Specific conditions" table;
- call overview: "<call_id> Overview of this call", "Opening:", "Deadline(s):",
  then a table row starting with "<topic_id>:";
- destination intro: "<destination>" heading followed by "This Destination ...".
Anything not found stays null; nothing is derived from the topic identifier.
"""

import re
from datetime import date, datetime
from pathlib import Path

import pymupdf

from grantpilot.catalog.models import CallRecord, Evidence

DATE = r"\d{1,2} [A-Z][a-z]{2} \d{4}"
REQUIREMENT_LABELS = ("Eligibility conditions", "Technology Readiness Level")
# Only this wording fixes both meaning (whole topic, not per project) and unit; otherwise null.
BUDGET = r"total indicative budget for the topic is EUR (\d+(?:\.\d+)?) million"
CONTRIBUTION = r"contribution of around EUR (\d+(?:\.\d+)?) million"
LUMP_SUM = r"Eligible costs will take the form of a lump sum"
PAGE_LIMIT = r"[^.]*\bpage limit\b[^.]*?\b(\d+) pages[^.]*\."  # a topic exception to the general page limits
ROW_SEPARATOR = " | "  # table-row evidence: each cell is verbatim on the page, cells joined by this marker


def _norm(text: str | None) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _float(text: str) -> float | None:
    try:
        return float(text)
    except ValueError:
        return None


def _date(text: str) -> date:
    return datetime.strptime(text, "%d %b %Y").date()


def _matches(pattern: str, texts: list[str], start: tuple[int, int], end: tuple[int, int]):
    """Matches between two (page_index, offset) positions, as (page_index, offset, match)."""
    for page in range(start[0], end[0] + 1):
        lo = start[1] if page == start[0] else 0
        hi = end[1] if page == end[0] else len(texts[page])
        for match in re.finditer(pattern, texts[page][lo:hi]):
            yield page, lo + match.start(), match


def _last(pattern: str, texts: list[str], start: tuple[int, int], end: tuple[int, int]):
    found = None
    for found in _matches(pattern, texts, start, end):
        pass
    return found


def _table_rows(pdf, page_index: int, below: float) -> list[tuple[str, str, int]]:
    """(label, value, page_index) rows of the first conditions table under `below`.

    A table continued on the next page has rows with an empty label; they keep
    the previous label and cite their own page.
    """
    tables = [t for t in pdf[page_index].find_tables().tables if t.bbox[1] >= below]
    if not tables:
        return []
    rows = [(_norm(label), _norm(value), page_index) for label, value, *_ in tables[0].extract()]
    if tables[0] is tables[-1] and page_index + 1 < len(pdf):
        following = pdf[page_index + 1].find_tables().tables
        if following:
            for label, value, *_ in following[0].extract():
                if _norm(label):
                    break
                rows.append(("", _norm(value), page_index + 1))
    labelled, current = [], ""
    for label, value, page in rows:
        current = label or current
        if value:
            labelled.append((current, value, page))
    return labelled


def extract_topic(path: Path, topic_id: str) -> CallRecord:
    path = Path(path)
    with pymupdf.open(path) as pdf:
        if pdf.needs_pass:
            raise ValueError(f"Encrypted PDF requires a password: {path.name}")
        raw = [page.get_text("text") for page in pdf]
        texts = [_norm(text) for text in raw]
        values: dict = {"requirements": []}
        evidence: list[Evidence] = []

        def cite(field: str, page_index: int, quote: str) -> None:
            evidence.append(Evidence(field=field, page=page_index + 1, quote=_norm(quote)))

        # 1. Detailed section: the header line directly followed by its "Call:" line.
        header = re.compile(re.escape(topic_id) + r": ((?:(?!HORIZON-).){5,400}?) Call: ")
        detail = next(((i, m) for i, t in enumerate(texts) if (m := header.search(t))), None)
        if detail is None:
            raise ValueError(f"No detailed section for {topic_id} in {path.name}")
        d, match = detail
        values["title"] = match.group(1)
        cite("title", d, f"{topic_id}: {match.group(1)}")
        if programme := re.search(r"(Horizon Europe) - Work Programme \d{4}-\d{4}", texts[d]):
            values["programme"] = programme.group(1)
            cite("programme", d, programme.group(0))

        top = pdf[d].search_for(topic_id)
        legal_rows = []
        for label, value, page in _table_rows(pdf, d, top[0].y0 if top else 0):
            if limit := re.search(PAGE_LIMIT, value):
                values.setdefault("page_limit", int(limit.group(1)))
                cite("page_limit", page, limit.group(0))
            if label.startswith("Legal and financial set-up"):
                legal_rows.append((page, value))
            if label == "Type of Action" and "action_type" not in values:
                values["action_type"] = value
                cite("action_type", page, value)
            elif label == "Indicative budget" and (budget := re.search(BUDGET, value)):
                values["indicative_budget"] = float(budget.group(1))
                cite("indicative_budget", page, value)
            elif label == "Expected EU contribution per project" and (share := re.search(CONTRIBUTION, value)):
                values["expected_contribution_per_project"] = float(share.group(1))
                cite("expected_contribution_per_project", page, value)
            elif label in REQUIREMENT_LABELS:
                values["requirements"].append(value)
                cite("requirements", page, value)

        # Lump sum only when the set-up row says so; a row without that sentence means actual-cost grants.
        if legal_rows:
            lump = next(((p, m) for p, v in legal_rows if (m := re.search(LUMP_SUM, v))), None)
            values["lump_sum"] = lump is not None
            cite("lump_sum", *((lump[0], lump[1].group(0)) if lump else legal_rows[0]))

        # 2. Destination intro before the detailed section, and its participation limits.
        heading = None
        for i in range(d, -1, -1):
            text = raw[i][: raw[i].find(topic_id)] if i == d else raw[i]
            # A heading line has no closing punctuation, unlike a paragraph's last line.
            found = list(re.finditer(r"^[ \t]*(\S[^\n]*[^\s.:;,])[ \t]*\n\s*This Destination", text, re.MULTILINE))
            if found:
                heading = (i, found[-1].group(1).strip())
                break
        if heading:
            h, values["domain"] = heading
            cite("domain", h, f"{values['domain']} This Destination")
            start = (h, texts[h].find(f"{values['domain']} This Destination"))
            topic_at = (d, texts[d].find(topic_id))
            stop = next(_matches(r"Proposals are invited against the following topic", texts, start, topic_at), None)
            for page, _, sentence in _matches(r"[^.]*\bnot eligible\b[^.]*\.", texts, start, stop or topic_at):
                values["requirements"].append(_norm(sentence.group(0)))
                cite("requirements", page, sentence.group(0))

        # 3. Call overview row: the table row "<topic_id>: ..." with the call figures.
        for o in range(d):
            row = next((
                [_norm(cell) for cell in r] for table in pdf[o].find_tables().tables for r in table.extract()
                if _norm(r[0]).startswith(f"{topic_id}:") and len(r) >= 5
            ), None) if topic_id in texts[o] else None
            if row is None:
                continue
            # Columns: topic | type of action | budget | expected contribution | indicative number of projects.
            if re.fullmatch(r"\d+", row[4]) and values.get("indicative_budget") == _float(row[2]):
                values["indicative_number_of_projects"] = int(row[4])
                cite("indicative_number_of_projects", o, ROW_SEPARATOR.join(row[:5]))
            row_at = (o, texts[o].find(topic_id))
            call = _last(r"(HORIZON-[A-Z0-9]+-\d{4}-\d{2}) Overview of this call", texts, (0, 0), row_at)
            if call is None or not topic_id.startswith(call[2].group(1) + "-"):
                break  # no unambiguous call header: leave call fields null
            values["call_id"] = call[2].group(1)
            cite("call_id", call[0], call[2].group(0))
            after_call = (call[0], call[1])
            if opening := _last(rf"Opening: ({DATE})", texts, after_call, row_at):
                values["opening_date"] = _date(opening[2].group(1))
                cite("opening_date", opening[0], opening[2].group(0))
            if deadline := _last(rf"Deadline\(s\): ((?:{DATE}(?: \([^)]*\))?(?:, )?)+)", texts, after_call, row_at):
                dates = re.findall(DATE, deadline[2].group(1))
                cite("deadline", deadline[0], deadline[2].group(0))
                # shortcut: multi-stage calls keep deadline null (quote kept); add stages if needed.
                if len(dates) == 1:
                    values["deadline"] = _date(dates[0])
            break

        for item in evidence:
            parts = item.quote.split(ROW_SEPARATOR)
            if any(part not in texts[item.page - 1] for part in parts):
                raise ValueError(f"{topic_id}: quote not found on PDF page {item.page}: {item.quote[:60]}")
        return CallRecord(
            topic_id=topic_id, source_document=path.name,
            source_pages=sorted({e.page for e in evidence}), evidence_quotes=evidence, **values,
        )
