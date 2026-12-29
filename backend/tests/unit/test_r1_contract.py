import json

import httpx
import pytest
from pydantic import ValidationError

from backend.adapters.qa import QAError, Question, answer
from backend.evaluation.retrieval import evaluate_retrieval
from backend.runner.scoring import summarize


@pytest.mark.parametrize(
    "ranking, status, recall, precision",
    [
        (["B", "C", "B", "A"], "valid", 0.5, 1 / 3),
        (["B"], "valid", 0.5, 1 / 3),
        (["B", "A"], "valid", 1.0, 2 / 3),
        (["a", "b"], "valid", 0.0, 0.0),
        ([], "valid", 0.0, 0.0),
        (None, "missing", None, None),
    ],
)
def test_prefix(ranking, status, recall, precision):
    result = evaluate_retrieval(["A", "B", "A"], ranking, 3)
    assert (result.status, result.recall, result.precision) == (status, recall, precision)


def test_explicit_refusal_takes_precedence():
    assert evaluate_retrieval([], None, 3, expected_refusal=True).status == "not_applicable"
    with pytest.raises(ValueError):
        evaluate_retrieval([], [], 3)
    with pytest.raises(ValueError):
        evaluate_retrieval(["A"], [], 3, expected_refusal=True)


@pytest.mark.parametrize("k", [False, -1, 0, 1.5])
def test_invalid_k(k):
    with pytest.raises(ValueError):
        evaluate_retrieval(["A"], ["A"], k)


def test_independent_denominators():
    result = summarize(
        [
            {
                "scores": {
                    "recall": {"status": "valid", "value": 0},
                    "precision": {"status": "missing", "value": None},
                    "faithfulness": {"status": "failed", "value": None},
                    "relevancy": {"status": "valid", "value": 1},
                }
            }
        ]
    )
    assert result["recall"]["mean"] == 0
    assert result["precision"]["mean"] is None
    assert result["faithfulness"]["failed"] == 1
    assert result["relevancy"]["mean"] == 1


@pytest.mark.parametrize(
    "bad",
    [{"top_k": 0}, {"top_k": 9}, {"top_k": True}, {"ground_truth": "no"}, {"reference_chunk_ids": []}],
)
def test_qa_request_contract(bad):
    with pytest.raises(ValidationError):
        Question(question="Q", kb="it", **bad)


@pytest.mark.asyncio
@pytest.mark.parametrize("decision, status", [("ANSWER", "answered"), ("INSUFFICIENT", "refused")])
async def test_sync_adapter(decision, status):
    def handle(request):
        assert request.method == "POST"
        assert request.url.path == "/api/v1/qa/answer"
        assert json.loads(request.content) == {"question": "Q", "kb": "it", "top_k": 3}
        return httpx.Response(
            200,
            json={
                "decision": decision,
                "answer": "A",
                "trace_id": "T1",
                "retrieved_chunk_ids": ["B", "C", "B"],
                "cited_chunk_ids": ["B"],
                "citations": [{"id": "B"}],
                "latency_ms": 850,
            },
        )

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handle), base_url="http://test"
    ) as client:
        result = await answer(client, Question(question="Q", kb="it"))
    assert result["status"] == status and result["request_id"] == "T1"
    assert result["ranked_chunk_ids"] == ["B", "C", "B"]
    assert result["generation_context"] is None and result["context_status"] == "pending_context"
    assert result["latency_ms"] == 850


@pytest.mark.asyncio
@pytest.mark.parametrize("code", [401, 403, 422, 502])
async def test_sync_error(code):
    transport = httpx.MockTransport(lambda request: httpx.Response(code, text="sensitive"))
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        with pytest.raises(QAError) as error:
            await answer(client, Question(question="Q", kb="it"))
        assert str(error.value) == f"http_{code}"
