import json
from types import SimpleNamespace

import pytest
from langchain_core.documents import Document
from langchain_core.exceptions import OutputParserException
from langchain_core.runnables import RunnableLambda
from pydantic import ValidationError

from grantpilot.config import Settings
from grantpilot.index import SearchHit
from grantpilot.rag import (
    MISSING_EVIDENCE,
    PARAPHRASE_NOTICE,
    PARTIAL_EVIDENCE,
    QUOTATION_REJECTED,
    UNVERIFIABLE_ANSWER,
    EvidenceAnswer,
    EvidenceQuote,
    answer_question,
    render_answer,
)


def hits():
    return [SearchHit(Document(
        page_content="Only research institutions may apply. Companies are excluded.",
        metadata={"source": "calls/real.pdf", "filename": "real.pdf", "page": 7},
    ), 0.8)]


def response(quote="Only research institutions may apply.", source_id=1, missing=False):
    return EvidenceAnswer(evidence=[EvidenceQuote(source_id=source_id, quote=quote)], missing_evidence=missing)


def test_citation_comes_from_metadata_and_exact_quote():
    rendered = render_answer(response(), hits())
    assert '["calls/real.pdf", p. 7]' in rendered
    assert "Only research institutions may apply." in rendered


@pytest.mark.parametrize("answer", [
    response(source_id=2),
    EvidenceAnswer(evidence=[
        EvidenceQuote(source_id=1, quote="Only research institutions may apply."),
        EvidenceQuote(source_id=99, quote="Invented evidence"),
    ], missing_evidence=False),
])
def test_invalid_citation_rejects_entire_response(answer):
    with pytest.raises(ValueError, match="Unverified citation"):
        render_answer(answer, hits())


@pytest.mark.parametrize("quote", [
    "Companies may apply.", "Only research institutions ... may apply.", "   ",
])
def test_invalid_quote_discards_associated_claim_and_shows_only_original_passage(quote):
    draft = EvidenceAnswer(evidence=[EvidenceQuote(
        source_id=1, quote=quote, paraphrase="Unsupported eligibility claim",
    )], missing_evidence=False)
    result = render_answer(draft, hits())
    assert QUOTATION_REJECTED in result
    assert json.dumps(hits()[0].document.page_content) in result
    assert '["calls/real.pdf", p. 7]' in result
    assert "Unsupported eligibility claim" not in result
    assert PARAPHRASE_NOTICE not in result
    if quote.strip():
        assert json.dumps(quote) not in result


@pytest.mark.parametrize("page", [None, 0, "7", True])
def test_invalid_page_metadata_is_rejected(page):
    evidence = hits()
    evidence[0].document.metadata["page"] = page
    with pytest.raises(ValueError, match="metadata"):
        render_answer(response(), evidence)


def test_model_cannot_supply_its_own_filename_or_page():
    with pytest.raises(ValidationError):
        EvidenceQuote(source_id=1, quote="text", filename="fake.pdf", page=1)


def test_missing_and_partial_evidence():
    assert render_answer(EvidenceAnswer(evidence=[], missing_evidence=False), hits()) == MISSING_EVIDENCE
    assert PARTIAL_EVIDENCE in render_answer(response(missing=True), hits())
    assert answer_question("Who may apply?", [], Settings()) == MISSING_EVIDENCE


def test_groq_key_only_required_when_generation_is_needed():
    with pytest.raises(ValueError, match="GROQ_API_KEY"):
        answer_question("Who may apply?", hits(), Settings())


def test_actual_langchain_prompt_and_structured_chain_without_network():
    class StubModel:
        def with_structured_output(self, schema, *, method):
            assert schema is EvidenceAnswer
            assert method == "function_calling"

            def invoke(prompt):
                messages = prompt.to_messages()
                assert "Who may apply?" in messages[1].content
                assert '"source_id": 1' in messages[1].content
                assert "Companies are excluded." in messages[1].content
                return response()
            return RunnableLambda(invoke)

    result = answer_question("Who may apply?", hits(), Settings(), model=StubModel())
    assert 'p. 7' in result


def model_returning(answer):
    return SimpleNamespace(with_structured_output=lambda *args, **kwargs: RunnableLambda(lambda prompt: answer))


def test_horizon_pdf_line_wrap_regression_returns_original_source_quote():
    # Reproduces the actual Groq response and the retrieved PDF page 2 passage.
    source = (
        "Horizon Europe funds research and innovation (R&I), especially through work programmes, which set\n"
        " out funding opportunities for R&I activities1."
    )
    proposed = (
        "Horizon Europe funds research and innovation (R&I), especially through work programmes, which set "
        "out funding opportunities for R&I activities"
    )
    retrieved = [SearchHit(Document(page_content=source, metadata={
        "filename": "general_intro.pdf", "source": "general_intro.pdf", "page": 2,
    }), 0.8)]
    assert proposed not in source  # The previous literal check fails on this real layout.
    result = answer_question("What is the purpose of Horizon Europe work programmes?", retrieved,
                             Settings(), model=model_returning(response(quote=proposed)))
    # Keep the original line break/indentation, rather than printing the model's quote.
    assert json.dumps(source[:-2], ensure_ascii=False) in result
    assert '["general_intro.pdf", p. 2]' in result
    assert UNVERIFIABLE_ANSWER not in result


@pytest.mark.parametrize("separator", ["\n", "\r\n    ", "\t", "\u00a0", "\n\n"])
def test_layout_whitespace_is_resolved_back_to_exact_source(separator):
    retrieved = hits()
    source = f"Only research{separator}institutions may apply."
    retrieved[0].document.page_content = source
    result = render_answer(response(), retrieved)
    assert json.dumps(source, ensure_ascii=False) in result
    assert retrieved[0].document.page_content == source


def test_paraphrase_is_separate_from_exact_passage_and_citation():
    draft = EvidenceAnswer(evidence=[EvidenceQuote(
        source_id=1, paraphrase="Research bodies can apply; companies cannot.",
    )], missing_evidence=False)
    result = render_answer(draft, hits())
    assert "Reformulation : Research bodies can apply; companies cannot. [1]" in result
    assert json.dumps(hits()[0].document.page_content) in result
    assert '["calls/real.pdf", p. 7]' in result
    assert PARAPHRASE_NOTICE in result


def test_quote_must_match_the_referenced_chunk_not_another_retrieved_chunk():
    retrieved = [SearchHit(Document(page_content="Unrelated text.", metadata={
        "source": "other.pdf", "filename": "other.pdf", "page": 2,
    }), 0.9), *hits()]
    rejected = render_answer(response(), retrieved)
    assert QUOTATION_REJECTED in rejected
    assert '"Unrelated text." [1] ["other.pdf", p. 2]' in rejected
    assert "Only research institutions may apply." not in rejected
    result = render_answer(response(source_id=2), retrieved)
    assert '[2] ["calls/real.pdf", p. 7]' in result


@pytest.mark.parametrize("draft", [
    response(source_id=99),
    EvidenceAnswer(evidence=[EvidenceQuote(source_id=1)], missing_evidence=False),
    EvidenceAnswer(evidence=[EvidenceQuote(source_id=1, paraphrase="   ")], missing_evidence=False),
    EvidenceAnswer(evidence=[
        EvidenceQuote(source_id=1, quote="Only research institutions may apply."),
        EvidenceQuote(source_id=99, paraphrase="Unsupported eligibility claim"),
    ], missing_evidence=False),
    None,
    {"evidence": "Unsupported eligibility claim"},
])
def test_invalid_drafts_abstain_without_exposing_claims(draft):
    result = answer_question("Who may apply?", hits(), Settings(), model=model_returning(draft))
    assert result == UNVERIFIABLE_ANSWER
    assert "Unsupported eligibility claim" not in result
    assert "Companies may apply." not in result
    assert '["calls/real.pdf", p. 7]' not in result


def test_structured_output_failure_abstains_without_echoing_model_content():
    def fail(prompt):
        raise OutputParserException("Unsupported eligibility claim")
    model = SimpleNamespace(with_structured_output=lambda *args, **kwargs: RunnableLambda(fail))
    assert answer_question("Who may apply?", hits(), Settings(), model=model) == UNVERIFIABLE_ANSWER


def test_irrelevant_retrieval_abstains_even_when_hits_exist():
    model = model_returning(EvidenceAnswer(evidence=[], missing_evidence=True))
    result = answer_question("What is the recipe for a chocolate cake?", hits(), Settings(), model=model)
    assert result == MISSING_EVIDENCE


def test_horizon_footnote_omission_is_rejected_without_fabricating_a_quote():
    source = "Horizon Europe funds research and innovation activities1."
    fabricated = "Horizon Europe funds research and innovation activities."
    retrieved = [SearchHit(Document(page_content=source, metadata={
        "source": "general_intro.pdf", "filename": "general_intro.pdf", "page": 2,
    }), 0.8)]
    draft = EvidenceAnswer(evidence=[EvidenceQuote(
        source_id=1, quote=fabricated, paraphrase="Unsupported generated interpretation",
    )], missing_evidence=False)
    result = answer_question("What is funded?", retrieved, Settings(), model=model_returning(draft))
    assert QUOTATION_REJECTED in result
    assert json.dumps(source) in result
    assert json.dumps(fabricated) not in result
    assert "Unsupported generated interpretation" not in result
    assert '["general_intro.pdf", p. 2]' in result
