"""Catalog records where every extracted value must cite a verbatim PDF quote."""

from datetime import date

from pydantic import BaseModel, ConfigDict, Field, model_validator

# Values that come from the PDF and therefore need their own evidence quote.
CITED_FIELDS = (
    "call_id", "title", "programme", "domain", "action_type",
    "opening_date", "deadline", "indicative_budget", "expected_contribution_per_project",
    "indicative_number_of_projects", "lump_sum", "page_limit", "source_url",
)


class Evidence(BaseModel):
    model_config = ConfigDict(frozen=True)

    field: str
    page: int = Field(ge=1, description="Physical PDF page, starting at 1.")
    quote: str = Field(min_length=1, description="Verbatim text, whitespace-normalized.")


class CallRecord(BaseModel):
    topic_id: str = Field(min_length=1)
    call_id: str | None = None
    title: str | None = None
    programme: str | None = None
    domain: str | None = None
    action_type: str | None = None
    opening_date: date | None = None
    deadline: date | None = None
    indicative_budget: float | None = Field(
        default=None,
        description="Total indicative budget for the whole topic, in EUR million (not per project).",
    )
    expected_contribution_per_project: float | None = Field(
        default=None, description="Indicative EU contribution per project ('around'), in EUR million.",
    )
    indicative_number_of_projects: int | None = Field(
        default=None, ge=1, description="Indicative number of projects expected to be funded (call overview).",
    )
    lump_sum: bool | None = Field(
        default=None, description="Lump sum funding per the topic's 'Legal and financial set-up' row; null if no row.",
    )
    page_limit: int | None = Field(
        default=None, ge=1, description="Proposal page limit set by the topic conditions (null: general rule applies).",
    )
    requirements: list[str] = []
    source_document: str = Field(min_length=1)
    source_url: str | None = None
    source_pages: list[int] = []
    evidence_quotes: list[Evidence] = []

    @model_validator(mode="after")
    def _every_value_has_evidence(self):
        cited = {e.field for e in self.evidence_quotes}
        missing = [f for f in CITED_FIELDS if getattr(self, f) is not None and f not in cited]
        quoted = {e.quote for e in self.evidence_quotes if e.field == "requirements"}
        missing += [f"requirement: {r[:60]}" for r in self.requirements if r not in quoted]
        if missing:
            raise ValueError(f"{self.topic_id}: values without evidence: {missing}")
        if self.source_pages != sorted({e.page for e in self.evidence_quotes}):
            raise ValueError(f"{self.topic_id}: source_pages must list exactly the evidence pages.")
        return self


class CallFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    keyword: str | None = None
    programme: str | None = None
    domain: str | None = None
    action_type: str | None = None
    deadline_from: date | None = None
    deadline_to: date | None = None
