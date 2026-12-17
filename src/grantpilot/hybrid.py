"""Hybrid retrieval: BM25 keyword ranking + MiniLM vector ranking, fused by Reciprocal Rank Fusion.

Why: dense MiniLM embeddings ignore identifiers ("HORIZON-CL5-2026-09-D4-01") and cannot tell
apart near-identical boilerplate shared by many topics. A lexical ranking matches IDs and rare
terms exactly; RRF combines both rankings without calibrating their incomparable scores.

Section context: in the work programme a topic's details follow its header line
"<topic_id>: <title> Call: ...", and a call overview starts with "<call_id> Overview of this call".
Each chunk is indexed lexically with the IDs of the section it belongs to, so a chunk such as
"The total indicative budget for the topic is EUR 15.75 million." can be found from its topic ID.
The vectors (and so the RAG index) are unchanged.

Entity filter: when the question names a topic or call ID, candidates are restricted to the chunks
of that section (a topic ID also selects its call's overview, whose ID is the topic ID's prefix).
MiniLM ranks such chunks far down (e.g. 122nd), and plain RRF then discards a BM25 rank-1 hit.
This rule was designed after error analysis on the evaluation set: confirm it on held-out questions.
"""

import math
import re
from collections import Counter
from dataclasses import dataclass

from grantpilot.index import SearchHit, hit_from_payload, search

TOKEN = re.compile(r"[a-z0-9]+(?:[-.][a-z0-9]+)*")
STOPWORDS = frozenset(
    ["a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "does", "for", "from", "has", "have", "how", "in", "is", "it", "its", "of", "on", "or", "that", "the", "this", "to", "under", "was", "what", "when", "where", "which", "who", "will", "with"]
)
CALL_ID = r"HORIZON-[A-Z0-9]+-\d{4}-\d{2}(?:-Two-Stage)?"
TOPIC_HEADER = re.compile(rf"({CALL_ID}-[A-Z0-9]+-\d{{2}}): (?:(?!HORIZON-).){{5,400}}? Call:", re.I)
# Some overviews start on the next physical page, after the printed footer.
CALL_HEADER = re.compile(rf"({CALL_ID}) (?=Overview of this call|Part \d+ - Page \d+ of \d+)", re.I)
RRF_K = 60  # standard constant from Cormack et al. (2009); not tuned on the evaluation set
CANDIDATES = 50
FILTERED_CANDIDATES = 200  # wider vector pool when an entity filter keeps only one section
MENTION = re.compile(r"\bHORIZON-[A-Z0-9]+-\d{4}-\d{2}(?:-[A-Z0-9]+)*\b", re.IGNORECASE)


def mentioned_sections(question: str) -> set[str]:
    """Topic and call IDs named in the question; a topic ID also yields its call ID prefix."""
    sections = set()
    for mention in MENTION.findall(question):
        mention = mention.upper()
        sections.add(mention)
        sections.add(re.match(CALL_ID, mention, re.I).group())
    return sections


def tokenize(text: str) -> list[str]:
    """Lowercase tokens; hyphenated IDs are kept whole and also split into their parts."""
    tokens = []
    for token in TOKEN.findall(text.lower()):
        tokens.append(token)
        if "-" in token:
            tokens.extend(token.split("-"))
    return [t for t in tokens if t not in STOPWORDS]


class BM25:
    """Okapi BM25 (k1=1.5, b=0.75) over pre-tokenized documents."""

    def __init__(self, documents: list[list[str]], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.counts = [Counter(doc) for doc in documents]
        self.lengths = [len(doc) for doc in documents]
        self.average = sum(self.lengths) / len(documents) if documents else 0.0
        frequency = Counter(term for doc in self.counts for term in doc)
        n = len(documents)
        self.idf = {term: math.log((n - df + 0.5) / (df + 0.5) + 1) for term, df in frequency.items()}

    def scores(self, query: list[str]) -> list[float]:
        terms = [t for t in dict.fromkeys(query) if t in self.idf]
        out = []
        for counts, length in zip(self.counts, self.lengths, strict=True):
            norm = self.k1 * (1 - self.b + self.b * length / self.average) if self.average else self.k1
            out.append(sum(self.idf[t] * counts[t] * (self.k1 + 1) / (counts[t] + norm) for t in terms if counts[t]))
        return out


def section_ids(payloads: list[dict]) -> list[list[str]]:
    """IDs of the call/topic section each chunk belongs to, following document order."""
    order = sorted(range(len(payloads)), key=lambda i: (payloads[i]["source"], payloads[i]["page"],
                                                       payloads[i].get("start_index", 0)))
    contexts: list[list[str]] = [[] for _ in payloads]
    source, current = None, []
    for i in order:
        if payloads[i]["source"] != source:
            source, current = payloads[i]["source"], []
        text = re.sub(r"\s+", " ", payloads[i]["text"])
        headers = [(m.start(), m.group(1).upper()) for p in (CALL_HEADER, TOPIC_HEADER) for m in p.finditer(text)]
        before = current
        for _, section in sorted(headers):
            current = [section]
        # A chunk that opens a section may still end the previous one: keep both IDs.
        contexts[i] = list(dict.fromkeys(before + current))
    return contexts


@dataclass
class HybridIndex:
    payloads: list[dict]
    bm25: BM25
    contexts: list[list[str]]

    @classmethod
    def from_payloads(cls, payloads: list[dict]) -> "HybridIndex":
        contexts = section_ids(payloads)
        documents = [tokenize(" ".join(ctx) + " " + p["text"]) for p, ctx in zip(payloads, contexts, strict=True)]
        return cls(payloads, BM25(documents), contexts)

    def has_sections(self, question: str) -> bool:
        # Check explicit IDs before adding a topic's parent. A real call can have a fictitious topic.
        requested = {m.upper() for m in MENTION.findall(question)}
        return requested <= {section for context in self.contexts for section in context}

    def section_chunks(self, sections: set[str]) -> set[str]:
        # A boundary chunk may carry the previous section's boilerplate followed by
        # the next call's deadline. Only its opening header can identify the new call.
        return {p["chunk_id"] for p, ctx in zip(self.payloads, self.contexts, strict=True)
                if ctx and ctx[-1] in sections}

    @classmethod
    def from_collection(cls, client, collection: str) -> "HybridIndex":
        payloads, offset = [], None
        while True:
            points, offset = client.scroll(collection, limit=512, offset=offset, with_payload=True)
            payloads += [point.payload for point in points]
            if offset is None:
                return cls.from_payloads(payloads)

    def lexical(self, question: str, limit: int) -> list[tuple[int, float]]:
        scores = self.bm25.scores(tokenize(question))
        ranked = sorted((i for i, s in enumerate(scores) if s > 0), key=lambda i: -scores[i])
        return [(i, scores[i]) for i in ranked[:limit]]


def hybrid_search(
    client, collection: str, model, question: str, *, top_k: int = 5, index: HybridIndex | None = None,
    entity_filter: bool = True,
) -> list[SearchHit]:
    """Top-k chunks by RRF of vector and BM25 rankings. `score` is the RRF score, not a cosine;
    `metadata["vector_score"]` keeps the cosine when the chunk was in the vector candidates."""
    if top_k < 1:
        raise ValueError("Require top_k >= 1.")
    index = index or HybridIndex.from_collection(client, collection)
    allowed = set()
    if entity_filter and MENTION.search(question):
        if not index.has_sections(question):
            return []
        allowed = index.section_chunks(mentioned_sections(question))
    pool = FILTERED_CANDIDATES if allowed else CANDIDATES
    vector = search(client, collection, model, question, top_k=pool, score_threshold=-1)
    vector_ids = [h.document.metadata["chunk_id"] for h in vector]
    lexical_ids = [index.payloads[i]["chunk_id"] for i, _ in index.lexical(question, len(index.payloads))]
    if allowed:
        vector_ids = [cid for cid in vector_ids if cid in allowed]
        lexical_ids = [cid for cid in lexical_ids if cid in allowed]
    cosine = {h.document.metadata["chunk_id"]: h.score for h in vector}
    fused: dict[str, float] = {}
    payload_by_id = {p["chunk_id"]: p for p in index.payloads}
    for ranking in (vector_ids[:CANDIDATES], lexical_ids[:CANDIDATES]):
        for rank, chunk_id in enumerate(ranking, start=1):
            fused[chunk_id] = fused.get(chunk_id, 0.0) + 1 / (RRF_K + rank)
    best = sorted(fused, key=lambda cid: -fused[cid])[:top_k]
    hits = []
    for chunk_id in best:
        hit = hit_from_payload(payload_by_id[chunk_id], fused[chunk_id])
        hit.document.metadata["vector_score"] = cosine.get(chunk_id)
        hits.append(hit)
    return hits
