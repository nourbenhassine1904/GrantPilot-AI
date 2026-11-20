"""Evaluation dataset: schema, validation, and evidence -> chunk ID resolution."""

import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

DEFAULT_DATASET = Path("eval/questions.jsonl")
TYPES = ("general", "eligibility", "dates_budgets", "technical", "multi_passage", "unanswerable")
SOURCES = ("general_intro.pdf", "general_annexes.pdf", "cluster5.pdf")


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


class Relevant(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: Literal[SOURCES]
    page: int = Field(ge=1, description="Physical PDF page, starting at 1.")
    evidence: str = Field(min_length=5, description="Verbatim text of that page (whitespace-normalized).")
    chunk_ids: list[str] = Field(default_factory=list, description="Indexed chunks containing the evidence.")


class AgentExpectation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_tools: list[str] = Field(min_length=1, description="Any one of these is an adequate choice.")
    expected_values: list[str] = []
    expected_topic_ids: list[str] = []
    expect_refusal: bool = False


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^[a-z]{3}-\d{2}$")
    type: Literal[TYPES]
    question: str = Field(min_length=10)
    answerable: bool
    match: Literal["all", "any"] = Field(description="all: every evidence is needed; any: one suffices.")
    relevant: list[Relevant]
    expected_answer: list[str] = Field(min_length=1)
    criteria: str = Field(min_length=5)
    reference: Literal["verified", "none_in_corpus"]
    agent: AgentExpectation | None = None

    @model_validator(mode="after")
    def _consistent(self):
        if self.answerable != bool(self.relevant):
            raise ValueError(f"{self.id}: answerable questions need evidence, unanswerable ones none.")
        if (self.type == "unanswerable") == self.answerable:
            raise ValueError(f"{self.id}: type 'unanswerable' must match answerable=false.")
        if self.reference != ("verified" if self.answerable else "none_in_corpus"):
            raise ValueError(f"{self.id}: reference status inconsistent with answerable.")
        return self


def load_dataset(path: Path = DEFAULT_DATASET) -> list[Question]:
    lines = [line for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]
    questions = [Question.model_validate_json(line) for line in lines]
    duplicates = [qid for qid, count in Counter(q.id for q in questions).items() if count > 1]
    if duplicates:
        raise ValueError(f"Duplicate question IDs: {duplicates}")
    return questions


def save_dataset(questions: list[Question], path: Path = DEFAULT_DATASET) -> None:
    Path(path).write_text("".join(
        json.dumps(q.model_dump(mode="json", exclude_none=True), ensure_ascii=False) + "\n" for q in questions
    ), encoding="utf-8", newline="\n")


def dataset_hash(path: Path = DEFAULT_DATASET) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16]


def resolve_chunk_ids(questions: list[Question], chunks: list[dict]) -> list[str]:
    """Fill each evidence's chunk_ids from indexed payloads; return the problems found.

    `chunks` are Qdrant payloads (source, page, chunk_id, text). An evidence matches a
    chunk of the same source and page that contains it verbatim (whitespace-normalized).
    """
    by_page = defaultdict(list)
    for chunk in chunks:
        by_page[(chunk["source"], chunk["page"])].append((chunk["chunk_id"], norm(chunk["text"])))
    problems = []
    for q in questions:
        for item in q.relevant:
            item.chunk_ids = sorted(cid for cid, text in by_page[(item.source, item.page)]
                                    if norm(item.evidence) in text)
            if not item.chunk_ids:
                problems.append(f"{q.id}: evidence not inside any indexed chunk of {item.source} p.{item.page}")
    return problems
