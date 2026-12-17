"""Pure, deterministic metric functions (no model, no network)."""

import re
from datetime import date


def recall_at_k(ranked: list[str], relevant: list[set[str]], k: int, match: str = "all") -> float:
    """Share of evidence items whose chunks appear in the top k ("any": 1.0 if one does).

    `relevant` holds one set of acceptable chunk IDs per evidence item (overlapping
    chunks may both contain the same evidence). Undefined without evidence: callers
    exclude unanswerable questions instead of scoring them 0 or 1.
    """
    if not relevant:
        raise ValueError("Recall is undefined for a question without relevant chunks.")
    top = set(ranked[:k])
    found = [bool(group & top) for group in relevant]
    return float(any(found)) if match == "any" else sum(found) / len(found)


def reciprocal_rank(ranked: list[str], relevant: list[set[str]]) -> float:
    """1 / rank of the first retrieved chunk that contains any evidence; 0 if none."""
    if not relevant:
        raise ValueError("Reciprocal rank is undefined for a question without relevant chunks.")
    wanted = set().union(*relevant)
    return next((1 / rank for rank, cid in enumerate(ranked, start=1) if cid in wanted), 0.0)


def precision_at_k(ranked: list[str], relevant: list[set[str]], k: int) -> float:
    """Share of the top k chunks that contain any evidence (k is the denominator even if fewer were returned).

    With one or two relevant chunks per question the maximum is often 0.2-0.4, not 1.
    """
    if not relevant:
        raise ValueError("Precision is undefined for a question without relevant chunks.")
    wanted = set().union(*relevant)
    return sum(1 for cid in ranked[:k] if cid in wanted) / k


def percentile(values: list[float], q: float) -> float | None:
    """Nearest-rank percentile (q in 0-100) of the observed values."""
    if not values:
        return None
    ordered = sorted(values)
    rank = max(1, -(-len(ordered) * q // 100))  # ceil(n * q / 100)
    return ordered[int(rank) - 1]


def mean(values: list[float]) -> float | None:
    return round(sum(values) / len(values), 4) if values else None


# --- answer checks: string rules, deliberately strict and explainable ---------------------

def _clean(text: str) -> str:
    text = re.sub("[‐-―−]", "-", text)  # Unicode dashes -> "-"
    return re.sub(r"\s*-\s*", "-", re.sub(r"\s+", " ", text))


def value_present(value: str, answer: str) -> bool:
    """Expected value in the answer: ISO dates accept common spellings, numbers trailing zeros."""
    answer = _clean(answer)
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        d = date.fromisoformat(value)
        spellings = {value, d.strftime("%d %b %Y"), d.strftime("%d %B %Y"), f"{d.day} {d:%b %Y}",
                     f"{d.day} {d:%B %Y}", f"{d:%B} {d.day}, {d.year}", f"{d:%b} {d.day}, {d.year}",
                     d.strftime("%d/%m/%Y")}
        return any(s.lower() in answer.lower() for s in spellings)
    if re.fullmatch(r"\d+(?:\.\d+)?", value):
        return re.search(rf"(?<![\d.]){re.escape(value)}(?:\.0+)?(?![\d])", answer) is not None
    return _clean(value).lower() in answer.lower()


def cited_pages(answer: str) -> set[int]:
    """Page numbers cited as 'p. 12', 'p.12, 190', 'page 12', 'pages 31 and 190', 'source_pages: 31'."""
    pages = set()
    # (?<![A-Za-z]) instead of \b so that "source_pages" (underscore) is also recognised.
    pattern = r"(?<![A-Za-z])(?:pp?\.|pages?)\s*:?\s*((?:\d+(?:\s*(?:,|and|&|-)\s*)?)+)"
    for match in re.finditer(pattern, answer, re.IGNORECASE):
        pages.update(int(n) for n in re.findall(r"\d+", match.group(1)))
    return pages


REFUSAL = re.compile(
    r"\b(?:not (?:available|found|provided|included|specified|listed|mentioned|stated|present|contain)"
    r"|no (?:information|data|record|mention|details|figure|specific)"
    r"|does(?: not|n't) (?:contain|provide|include|specify|list|mention|state|give)"
    r"|(?:cannot|can't|could not|couldn[’']t|unable to) (?:be )?(?:find|found|locate|determine|answer|confirm|provide)"
    r"|unknown|not in the catalog)",
    re.IGNORECASE,
)


def is_refusal(answer: str) -> bool:
    """Heuristic: the answer says the information is missing. Needs human confirmation."""
    return REFUSAL.search(answer) is not None
