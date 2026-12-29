"""Offline R2 contract. Use real RAGAS, replacing only outbound HTTP."""

import asyncio
import json
import os
from datetime import datetime
from uuid import uuid4

import httpx
import pytest
import pytest_asyncio

from backend.adapters import mock
from backend.adapters.knowledge import SNAPSHOT
from backend.storage.migrate import migrate
from backend.storage.models import JudgeBudget, Score
from backend.tests.integration.test_r1_api import BATCHES, launch, publish, session

pytestmark = pytest.mark.asyncio
CASE, _ = mock.example_inputs()
REPLY = mock.default_response().model_dump()
FACTS = [
    {"id": 1, "statement": "90天", "supported": True, "context_index": 0, "quote": "每 90 天维护一次"},
    {"id": 2, "statement": "免检", "supported": False, "context_index": None, "quote": None},
]
OUTPUTS = [
    {"value": 0.5, "reason": "遗漏类别"},
    {"facts": FACTS, "reason": "仅首条有据"},
    {"statements": ["甲类设备每 90 天维护一次。"]},
    {"statements": [{"statement": "甲类设备每 90 天维护一次。", "reason": "上下文明确", "verdict": 1}]},
]


@pytest_asyncio.fixture
async def client(tmp_path, monkeypatch):
    url = os.environ.get("R1_TEST_MYSQL_URL") or f"sqlite://{tmp_path.as_posix()}/r2.sqlite3"
    for name, value in {
        "DEEPSEEK_API_KEY": "private-test-value",
        "DEEPSEEK_BASE_URL": "https://judge.invalid/v1",
        "DEEPSEEK_MODEL": "deepseek-chat",
        "DEEPSEEK_TIMEOUT": "25",
        "JUDGE_BUDGET_CNY": "50",
        "JUDGE_INPUT_CNY_PER_MILLION": "10",
        "JUDGE_OUTPUT_CNY_PER_MILLION": "30",
        "JUDGE_MAX_TOKENS": "2048",
        "JUDGE_RETRIES": "0",
        "JUDGE_FAILURE_LIMIT": "3",
        "QA_RETRIES": "2",
        "QA_TIMEOUT": "30",
        "QA_IDEMPOTENT": "false",
        "RUN_CONCURRENCY": "3",
        "QA_BASE_URL": "https://qa.invalid",
        "QA_API_KEY": "qa-test-value",
        "KNOWLEDGE_BASE_URL": "https://kb.invalid",
        "KNOWLEDGE_IT_API_KEY": "kb-test-value",
    }.items():
        monkeypatch.setenv(name, value)
    await migrate(url)
    async with session(url) as c:
        yield c


def outbound(monkeypatch, handler):
    # The ASGI client is already constructed. New outbound clients cannot touch the network.
    original = httpx.AsyncClient
    monkeypatch.setattr(
        httpx, "AsyncClient", lambda **kwargs: original(transport=httpx.MockTransport(handler), **kwargs)
    )


def model(monkeypatch, outputs):
    calls = []

    def handle(request):
        assert str(request.url) == "https://judge.invalid/v1/chat/completions"
        assert request.headers["Authorization"] == "Bearer private-test-value"
        body = json.loads(request.content)
        assert body["model"] == "deepseek-chat" and body["temperature"] == 0
        output = outputs[len(calls)]
        calls.append(body["messages"])
        if isinstance(output, int):
            return httpx.Response(output, text="private-error")
        return httpx.Response(
            200,
            json={
                "model": "test-model",
                "usage": {"prompt_tokens": 100, "completion_tokens": 10},
                "choices": [{"message": {"content": json.dumps(output)}}],
            },
        )

    outbound(monkeypatch, handle)
    return calls


async def test_judge_tool_dashboard_and_reviews(client, monkeypatch):
    calls = model(monkeypatch, OUTPUTS)
    version = await publish(client, [CASE])
    path = await launch(
        client, version, judge=True, responses=[dict(REPLY, answer="甲类设备每 90 天维护一次，免检。")]
    )
    summary = (await client.get(path)).json()
    detail = (await client.get(path + "/cases/Q1")).json()
    assert len(calls) == 4, detail["judge"]
    assert json.loads(calls[0][1]["content"])["intent"] == CASE["ground_truth"]
    assert "intent" not in json.loads(calls[1][1]["content"])
    assert detail["judge"]["faithfulness"]["facts"] == FACTS
    assert detail["scores"]["faithfulness"]["value"] == 0.5
    assert detail["ragas"]["value"] == 1 and detail["ragas"]["delta"] == 0.5
    assert detail["ragas"]["input"]["contexts"] == REPLY["generation_context"]
    assert detail["judge_config"]["ragas_version"] == "0.4.3"
    assert detail["judge_config"]["model"] == "deepseek-chat"
    assert [t["messages"] for t in detail["judge_trace"]] == calls
    assert "private-test-value" not in str(detail)
    assert summary["ragas"]["paired"] == 1 and summary["ragas"]["mean_delta"] == 0.5
    assert summary["scenarios"]["multi_hop"]["metrics"] == summary["metrics"]
    assert len(summary["radar"]) == 4 and summary["radar"][2]["valid"] == 1
    batch = (await client.get(BATCHES + "/" + summary["run_id"])).json()
    for key in ("radar", "scenarios", "ragas", "metrics"):
        assert batch[key] == summary[key]
    assert batch["cases"][0]["judge"] == detail["judge"]
    assert batch["cases"][0]["expected"]["judge_status"] == "completed"
    assert (await client.get(path + "?recompute=true")).json() == summary and len(calls) == 4
    opinion = {**detail["score_refs"]["faithfulness"], "conclusion": "不同意", "note": "复核原文第3行"}
    assert (await client.post("/reviews", json=dict(opinion, revision=2))).status_code == 409
    submitted = []
    for body in (opinion, dict(opinion, conclusion="同意", note="核对后确认第二条缺少依据")):
        response = await client.post("/reviews", json=body)
        assert response.status_code == 201
        submitted.append({"review_id": response.json()["review_id"], **body})
    assert submitted[0]["review_id"] != submitted[1]["review_id"]

    async def read_reviews():
        result = await client.get("/reviews", params={"score_id": opinion["score_id"]})
        assert result.status_code == 200
        return result.json()["items"]

    reviews = await read_reviews()
    assert len(reviews) == 2
    for saved, expected in zip(reviews, submitted, strict=True):
        assert {key: saved[key] for key in expected} == expected
    first, second = (datetime.fromisoformat(row["created_at"]) for row in reviews)
    assert first <= second
    after = (await client.get(path + "/cases/Q1")).json()
    assert (
        after["reviews"] == reviews
        and after["scores"] == detail["scores"]
        and after["judge"] == detail["judge"]
        and after["ragas"] == detail["ragas"]
    )
    old = await Score.get(id=opinion["score_id"])
    await Score.create(attempt_id=old.attempt_id, metric=old.metric, revision=2, status="valid", value=1)
    assert (await client.post("/reviews", json=opinion)).status_code == 409
    assert await read_reviews() == reviews


@pytest.mark.parametrize(
    "outputs,context,reason,tool",
    [
        ([OUTPUTS[0]], None, "context_missing", "context_missing"),
        (
            [OUTPUTS[0], {"facts": [], "reason": "无事实"}, {"statements": []}],
            ["段落"],
            "no_facts",
            "no_facts",
        ),
        (
            [OUTPUTS[0], {"value": 1.2, "facts": FACTS, "reason": "失效"}, *OUTPUTS[2:]],
            REPLY["generation_context"],
            "judge_failed",
            None,
        ),
        ([OUTPUTS[0], 502, *OUTPUTS[2:]], REPLY["generation_context"], "judge_failed", None),
        ([*OUTPUTS[:2], 502], REPLY["generation_context"], None, "http_502"),
        ([*OUTPUTS[:2], {"statements": []}], REPLY["generation_context"], None, "no_facts"),
    ],
)
async def test_independent_scores_and_exclusions(client, monkeypatch, outputs, context, reason, tool):
    calls = model(monkeypatch, outputs)
    path = await launch(
        client,
        await publish(client, [CASE]),
        judge=True,
        responses=[dict(REPLY, generation_context=context)],
    )
    report = (await client.get(path)).json()
    row = report["cases"][0]
    assert len(calls) == len(outputs)
    assert report["succeeded"] == 1 and report["metrics"]["relevancy"]["valid"] == 1
    assert row["scores"]["faithfulness"]["reason"] == reason
    assert report["metrics"]["faithfulness"]["valid"] == int(reason is None)
    assert (await client.get(path + "?recompute=true")).json() == report
    if reason == "no_facts":
        assert row["scores"]["faithfulness"]["status"] == "not_applicable"
    assert row["ragas"]["reason"] == tool
    assert row["ragas"]["delta"] is None and report["ragas"]["paired"] == 0
    assert report["ragas"]["mean_delta"] is None
    if tool:
        assert row["ragas"]["value"] is None
        assert row["ragas"]["exclusion"] == tool
        if reason is None:
            assert row["ragas"]["custom"] == row["scores"]["faithfulness"]["value"] == 0.5
    assert "private-error" not in str(report)


async def test_budget_and_breaker(client, monkeypatch):
    version = await publish(client, [CASE])
    calls = model(monkeypatch, [401])
    monkeypatch.setenv("JUDGE_BUDGET_CNY", "50.01")
    assert (
        await client.post("/runs", json={"dataset_version_id": version, "judge": True})
    ).status_code == 503
    monkeypatch.setenv("JUDGE_BUDGET_CNY", "0.001")
    path = await launch(client, version, judge=True)
    row = (await client.get(path)).json()["cases"][0]
    assert row["judge"]["faithfulness"]["error"] == "budget_exhausted" and not calls
    monkeypatch.setenv("JUDGE_BUDGET_CNY", "50")
    before = (await JudgeBudget.get(id=1)).used_micro
    path = await launch(client, version, judge=True)
    row = (await client.get(path)).json()["cases"][0]
    assert row["judge"]["relevancy"]["error"] == "http_401"
    assert row["judge"]["faithfulness"]["error"] == "circuit_open" and len(calls) == 1
    assert (await JudgeBudget.get(id=1)).used_micro > before


async def test_ten_cases_retry_only_failure(client):
    cases = [dict(CASE, case_id=str(i), scenario="direct") for i in range(10)]
    replies = [dict(REPLY, case_id=str(i), request_id=f"r{i}") for i in range(10)]
    path = await launch(client, await publish(client, cases), responses=replies, mock_timeouts={"9": 3})
    report = (await client.get(path)).json()
    assert report["succeeded"] == 9 and report["failed"] == 1
    assert report["metrics"]["recall"]["valid"] == 9
    retry = {"operation_id": uuid4().hex, "case_ids": ["9"]}
    assert (await client.post(path + "/retry", json=dict(retry, case_ids=["1"]))).status_code == 409
    r = await client.post(path + "/retry", json=retry)
    assert r.status_code == 202 and r.json()["groups"] == {"9": 2}
    assert (await client.post(path + "/retry", json=retry)).json() == r.json()
    assert (await client.post(path + "/retry", json=dict(retry, case_ids=["2"]))).status_code == 409
    result = (await client.get(path)).json()
    assert result["succeeded"] == result["total"] == result["metrics"]["recall"]["valid"] == 10
    assert result["failed"] == 0 and result["scenarios"]["direct"]["total"] == 10
    detail = (await client.get(path + "/cases/9")).json()
    attempts = detail["attempts"]
    assert [a["error"] for a in attempts] == ["timeout"] * 3 + [None]
    assert len({a["request_id"] for a in attempts}) == 4
    assert len({a["operation_id"] for a in attempts}) == 2
    assert detail["attempt_id"] == attempts[-1]["attempt_id"]
    assert len((await client.get(path + "/cases/1")).json()["attempts"]) == 1


def export():
    info = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    rows = []
    for doc in info["documents"]:
        for i in range(doc["children"]):
            rows.append(
                {
                    "kb_id": doc["kb_id"],
                    "doc_id": doc["doc_id"],
                    "generation": doc["active"],
                    "chunk_id": f"{len(rows):064x}",
                    "content": f"合成条款 {i}",
                    "content_hash": "e" * 64,
                    "parent_id": "d" * 64,
                    "page": 1,
                    "heading_path": ["第二条"],
                }
            )
    assert len(rows) == 170
    return {"index_version": "frozen", "rows": rows}


def real_case(chunks):
    return dict(
        CASE, index_version="frozen", reference_chunk_ids=[r["chunk_id"] for r in chunks["rows"][:2]]
    )


async def test_import_and_independent_retrieve(client, monkeypatch):
    chunks = export()
    case = real_case(chunks)
    first = chunks["rows"][0]
    for bad in (dict(first, generation="expired"), dict(first, chunk_id="A" * 64), chunks["rows"][1]):
        invalid = dict(chunks, rows=[bad, *chunks["rows"][1:]])
        r = await client.post("/datasets/import", json={"cases": [case], "chunks": invalid})
        assert r.status_code == 422
    version = await publish(client, [case], chunks)
    calls = []

    def handle(request):
        assert request.headers["X-API-Key"] == "kb-test-value"
        assert request.url.path == "/api/v1/retrieve"
        assert json.loads(request.content) == {
            "kb_id": first["kb_id"],
            "query": "Q",
            "mode": "hybrid",
            "threshold": None,
            "top_k": 3,
        }
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(429, headers={"Retry-After": "0"})
        return httpx.Response(200, json={"results": [first]}, headers={"X-Request-ID": "raw"})

    outbound(monkeypatch, handle)
    result = await client.post(
        "/knowledge/retrieve", json={"dataset_version_id": version, "kb": "it", "query": "Q"}
    )
    assert result.status_code == 200
    assert result.json()["ranked_chunk_ids"] == [first["chunk_id"]]
    assert result.json()["upstream_statuses"] == [429, 200] and result.json()["request_id"] == "raw"


def qa_reply(chunk_id, **kwargs):
    return {
        "trace_id": uuid4().hex,
        "answer": "材料不足",
        "decision": "INSUFFICIENT",
        "latency_ms": 850,
        "retrieved_chunk_ids": [chunk_id],
        "cited_chunk_ids": [],
        "citations": [],
        **kwargs,
    }


async def test_qa_payload_retries_and_refusal(client, monkeypatch):
    chunks = export()
    case = real_case(chunks)
    cases = [dict(case, case_id=str(i), question=str(i)) for i in range(6)]
    cases.append(dict(case, case_id="6", scenario="coreference", history=["上一轮"]))
    version = await publish(client, cases, chunks)
    seen = {str(i): [] for i in range(7)}
    key = case["reference_chunk_ids"][0]

    def handle(request):
        payload = json.loads(request.content)
        assert (
            request.url.path == "/api/v1/qa/answer"
            and request.headers["Authorization"] == "Bearer qa-test-value"
        )
        q = payload["question"]
        assert payload == {"question": q, "kb": "it", "top_k": 3}
        seen[q].append(request.headers["X-Request-ID"])
        if q == "0" and len(seen[q]) == 1:
            raise httpx.ConnectTimeout("not delivered")
        if q in ("1", "2"):
            return httpx.Response(401 if q == "1" else 502, text="not-for-storage")
        if q == "3":
            return httpx.Response(200, json=qa_reply(key, index_version="old"))
        if q == "4":
            return httpx.Response(200, json=qa_reply("f" * 64))
        return httpx.Response(200, json=qa_reply(key))

    outbound(monkeypatch, handle)
    path = await launch(client, version, adapter="qa")
    report = (await client.get(path)).json()
    assert (
        report["succeeded"] == report["refused"] == 2
        and report["failed"] == 4
        and report["skipped"] == 1
    )
    assert [len(a) for a in seen.values()] == [2, 1, 1, 1, 1, 1, 0]
    assert [r["error"] for r in report["cases"][1:5]] == [
        "http_401",
        "http_502",
        "index_version_mismatch",
        "unknown_or_stale_chunk",
    ]
    detail = (await client.get(path + "/cases/0")).json()
    assert detail["response"]["generation_context"] is None
    assert detail["scores"]["faithfulness"]["reason"] == "context_missing"
    assert detail["evidence"][key]["generation"] == chunks["rows"][0]["generation"]
    assert (
        detail["request_id"] == seen["0"][1] != seen["0"][0]
        and detail["attempts"][0]["response"] is None
    )
    assert "qa-test-value" not in str(detail)
    batch = (await client.get(BATCHES + "/" + report["run_id"])).json()
    assert len(batch["chunks"]["children"]) == 170
    assert "parent_id" not in batch["chunks"]
    for row in batch["cases"]:
        assert isinstance(row["response"]["ranking_stage"], str)
        assert isinstance(row["response"]["index_version"], str)
    assert batch["cases"][3]["response"]["index_version"] == "old"
    assert batch["cases"][4]["response"]["ranked_chunk_ids"] is None
    assert batch["cases"][4]["scores"]["recall"]["status"] == "failed"


async def test_ambiguous_read_timeout_not_replayed(client, monkeypatch):
    chunks = export()
    version = await publish(client, [real_case(chunks)], chunks)
    calls = []

    def handle(request):
        calls.append(request)
        raise httpx.ReadTimeout("unknown delivery")

    outbound(monkeypatch, handle)
    path = await launch(client, version, adapter="qa")
    report = (await client.get(path)).json()
    assert (
        len(calls) == 1
        and report["pending_check"] == report["pending"] == 1
        and report["processed"] == 0
    )
    assert (await client.post(path + "/retry", json={"operation_id": "retry"})).status_code == 409
    assert (await client.get(BATCHES + "/" + report["run_id"])).status_code == 409


async def test_resolve_receipt_while_retrying_only_failed_case(client, monkeypatch):
    chunks = export()
    case = real_case(chunks)
    key = case["reference_chunk_ids"][0]
    version = await publish(client, [case, dict(case, case_id="Q2", question="Q2")], chunks)
    calls = {case["question"]: [], "Q2": []}

    def handle(request):
        q = json.loads(request.content)["question"]
        calls[q].append(request.headers["X-Request-ID"])
        if q == case["question"]:
            raise httpx.ReadTimeout("unknown")
        if len(calls[q]) == 1:
            return httpx.Response(502)
        return httpx.Response(200, json=qa_reply(key))

    outbound(monkeypatch, handle)
    path = await launch(client, version, adapter="qa")
    original = (await client.get(path)).json()
    assert original["pending_check"] == original["failed"] == 1
    batch = BATCHES + "/" + original["run_id"]
    retry = {"operation_id": "retry-q2", "case_ids": ["Q2"]}
    assert (await client.post(path + "/retry", json=retry)).status_code == 202
    result = (await client.get(path)).json()
    assert result["succeeded"] == result["pending_check"] == 1 and not result["failed"]
    assert (await client.get(batch)).status_code == 409
    detail = path + "/cases/Q1"
    url = detail + "/resolve"
    request_id = calls[case["question"]][0]
    receipt = qa_reply(key, decision="ANSWER", answer="合成回答", case_id="Q1")
    body = {
        "request_id": request_id,
        "decision": "processed",
        "evidence_ref": "check-1",
        "receipt": receipt,
    }
    assert (await client.post(url, json=dict(body, request_id="other"))).status_code == 409
    for bad in (
        None,
        dict(receipt, case_id="Q2"),
        dict(receipt, request_id="other"),
        dict(receipt, citations=[{"chunk_id": "f" * 64}]),
    ):
        assert (await client.post(url, json=dict(body, receipt=bad))).status_code == 422
    assert (await client.get(path)).json()["pending_check"] == 1
    assert (await client.post(url, json=body)).status_code == 200
    assert (await client.post(url, json=body)).status_code == 409
    row = (await client.get(detail)).json()
    (attempt,) = row["attempts"]
    assert attempt["error"] == "pending_check" and attempt["response"] is None
    assert attempt["resolution"]["decision"] == "processed"
    assert attempt["resolution"]["evidence_ref"] == "check-1" and attempt["resolution"]["created_at"]
    assert row["response"]["trace_id"] == receipt["trace_id"]
    assert row["request_id"] == row["response"]["request_id"] == attempt["request_id"] == request_id
    assert row["error"] is None and row["scores"]["recall"]["value"] == 0.5
    final = (await client.get(path)).json()
    assert final["status"] == "completed" and final["succeeded"] == final["processed"] == 2
    assert (await client.get(path + "?recompute=true")).json() == final
    board = (await client.get(batch)).json()
    assert board["metrics"] == final["metrics"] and board["cases"][0]["response"] == dict(
        row["response"], ranking_stage="post_rerank", index_version="frozen"
    )
    assert len(calls[case["question"]]) == 1 and len(calls["Q2"]) == 2


@pytest.mark.parametrize(
    "failure", [httpx.ReadError, httpx.WriteError, httpx.RemoteProtocolError, httpx.WriteTimeout]
)
async def test_disconnect_requires_confirmation_before_retry(client, monkeypatch, failure):
    chunks = export()
    case = real_case(chunks)
    version = await publish(client, [case], chunks)
    calls = []

    def handle(request):
        calls.append(request.headers["X-Request-ID"])
        if len(calls) == 1:
            raise failure("after send")
        return httpx.Response(200, json=qa_reply(case["reference_chunk_ids"][0]))

    outbound(monkeypatch, handle)
    path = await launch(client, version, adapter="qa")
    retry = {"operation_id": "retry-1", "case_ids": ["Q1"]}
    assert (await client.post(path + "/retry", json=retry)).status_code == 409
    assert (await client.get(path)).json()["pending_check"] == len(calls) == 1
    detail = path + "/cases/Q1"
    body = {"request_id": calls[0], "decision": "not_received", "evidence_ref": "log-42"}
    for bad in (dict(body, evidence_ref=" "), dict(body, receipt=qa_reply("x"))):
        assert (await client.post(detail + "/resolve", json=bad)).status_code == 422
    assert (await client.post(detail + "/resolve", json=body)).status_code == 200
    report = (await client.get(path)).json()
    assert report["failed"] == 1 and report["pending"] == 0 and len(calls) == 1
    assert report["cases"][0]["error"] == "not_received"
    assert (await client.post(path + "/retry", json=retry)).status_code == 202
    row = (await client.get(detail)).json()
    assert row["status"] == "succeeded" and row["answer_status"] == "refused"
    assert len(set(calls)) == 2 and [a["request_id"] for a in row["attempts"]] == calls
    assert row["attempts"][0]["resolution"]["decision"] == "not_received"


@pytest.mark.parametrize("uncertain", [False, True])
async def test_delivery_timeout_limit(client, monkeypatch, uncertain):
    chunks = export()
    version = await publish(client, [real_case(chunks)], chunks)
    monkeypatch.setenv("QA_IDEMPOTENT", str(uncertain))
    calls = []

    def handle(request):
        calls.append(request.headers)
        if uncertain:
            raise httpx.ReadTimeout("lost receipt")
        raise httpx.ConnectTimeout("not sent")

    outbound(monkeypatch, handle)
    path = await launch(client, version, adapter="qa")
    result = (await client.get(path)).json()
    assert len(calls) == len({h["X-Request-ID"] for h in calls}) == 3
    if uncertain:
        assert len({h["Idempotency-Key"] for h in calls}) == 1
        assert result["pending_check"] == 1
        assert (await client.post(path + "/retry", json={"operation_id": "unsafe"})).status_code == 409
    else:
        assert result["failed"] == 1 and result["cases"][0]["error"] == "timeout"


async def test_latest_revision_controls_ragas_pairing(client, monkeypatch):
    calls = model(monkeypatch, OUTPUTS)
    path = await launch(client, await publish(client, [CASE]), judge=True, responses=[REPLY])
    report = (await client.get(path)).json()
    assert report["ragas"]["mean_delta"] == 0.5
    batch = BATCHES + "/" + report["run_id"]
    for rev, status, value, delta in [
        (2, "valid", 1, 0),
        (3, "failed", None, None),
        (4, "valid", 0, 1),
        (5, "valid", None, None),
    ]:
        await Score.create(
            attempt_id=report["cases"][0]["attempt_id"],
            metric="faithfulness",
            revision=rev,
            status=status,
            value=value,
        )
        for url in (path, batch, path + "?recompute=true"):
            result = (await client.get(url)).json()
            row = result["cases"][0]
            tool = row["ragas"]
            assert row["score_refs"]["faithfulness"]["revision"] == rev
            assert tool["value"] == 1 and tool["custom"] == value and tool["delta"] == delta
            assert result["ragas"]["paired"] == int(delta is not None)
            assert result["metrics"]["faithfulness"]["valid"] == int(delta is not None)
            assert result["ragas"]["mean_delta"] == delta
            if delta is None:
                assert tool["exclusion"] and result["ragas"]["exclusions"] == {tool["exclusion"]: 1}
            else:
                assert tool["exclusion"] is None and not result["ragas"]["exclusions"]
    assert len(calls) == 4


async def test_citation_details_checked_against_frozen_kb(client, monkeypatch):
    chunks = export()
    case = real_case(chunks)
    key = case["reference_chunk_ids"][0]
    other = next(r["chunk_id"] for r in chunks["rows"] if r["kb_id"] != chunks["rows"][0]["kb_id"])
    ids = [key, "f" * 64, other, None, []]
    cases = [dict(case, case_id=str(i), question=str(i)) for i in range(len(ids) + 1)]
    version = await publish(client, cases, chunks)

    def handle(request):
        i = int(json.loads(request.content)["question"])
        if i == len(ids):
            return httpx.Response(200, json=qa_reply(key, retrieved_chunk_ids=[]))
        return httpx.Response(
            200,
            json=qa_reply(
                key,
                decision="ANSWER",
                cited_chunk_ids=[key],
                citations=[{"id": "citation-1", "chunk_id": key}, {"chunk_id": ids[i]}],
            ),
        )

    outbound(monkeypatch, handle)
    path = await launch(client, version, adapter="qa")
    report = (await client.get(path)).json()
    assert report["succeeded"] == 2 and report["refused"] == 1
    assert report["metrics"]["recall"]["valid"] == 2
    for i in range(len(cases)):
        row = (await client.get(path + "/cases/" + str(i))).json()
        if i == 0:
            assert row["response"]["index_check"] == "manifest_ids"
        elif i == len(ids):
            assert row["response"]["index_check"] == "no_ids" and row["answer_status"] == "refused"
        else:
            assert row["error"] == ("unknown_or_stale_chunk" if i in (1, 2) else "invalid_response")
            assert (row["response"] or {}).get("index_check") != "manifest_ids"
            assert row["scores"]["recall"]["status"] == "failed"


async def test_resolve_receipt_judged_once(client, monkeypatch):
    chunks = export()
    case = real_case(chunks)
    version = await publish(client, [case], chunks)
    calls = []

    def handle(request):
        calls.append(request.headers["X-Request-ID"])
        raise httpx.ReadError("after send")

    with monkeypatch.context() as qa_patch:
        outbound(qa_patch, handle)
        path = await launch(client, version, adapter="qa", judge=True)
    detail = path + "/cases/Q1"
    receipt = qa_reply(
        case["reference_chunk_ids"][0],
        decision="ANSWER",
        answer=REPLY["answer"],
        generation_context=REPLY["generation_context"],
    )
    body = {
        "request_id": calls[0],
        "decision": "processed",
        "evidence_ref": "log-73",
        "receipt": receipt,
    }
    monkeypatch.setenv("DEEPSEEK_MODEL", "changed")
    assert (await client.post(detail + "/resolve", json=body)).status_code == 409
    monkeypatch.setenv("DEEPSEEK_MODEL", "deepseek-chat")
    judge_calls = model(monkeypatch, OUTPUTS)
    submitted = await asyncio.gather(*(client.post(detail + "/resolve", json=body) for _ in range(2)))
    assert sorted(r.status_code for r in submitted) == [200, 409]
    row = (await client.get(detail)).json()
    assert row["score_refs"]["faithfulness"]["revision"] == 2
    assert row["ragas"]["delta"] == 0.5 and len(row["attempts"]) == 1
    report = (await client.get(path)).json()
    assert (await client.get(path + "?recompute=true")).json() == report
    assert len(calls) == 1 and len(judge_calls) == 4


async def test_resolve_cached_receipt_from_same_idempotent_group(client, monkeypatch):
    chunks = export()
    case = real_case(chunks)
    version = await publish(client, [case], chunks)
    monkeypatch.setenv("QA_IDEMPOTENT", "true")
    sent = []
    receipt = qa_reply(
        case["reference_chunk_ids"][0],
        case_id="Q1",
        decision="ANSWER",
        answer=REPLY["answer"],
        generation_context=REPLY["generation_context"],
    )

    def cached(request):
        sent.append((request.headers["X-Request-ID"], request.headers["Idempotency-Key"]))
        if len(sent) == 1:
            receipt["request_id"] = sent[0][0]
            raise httpx.ReadTimeout("reply lost")
        return httpx.Response(200, json=receipt)

    with monkeypatch.context() as qa_patch:
        outbound(qa_patch, cached)
        path = await launch(client, version, adapter="qa", judge=True)
    (first, key), (current, retry_key) = sent
    assert first != current and key == retry_key
    detail = path + "/cases/Q1"
    url = detail + "/resolve"
    pending = (await client.get(detail)).json()
    assert pending["status"] == "pending_check" and pending["request_id"] == current
    body = {
        "request_id": current,
        "decision": "processed",
        "evidence_ref": "verified",
        "receipt": receipt,
    }
    # The run's frozen policy determines eligibility, even after a config change.
    monkeypatch.setenv("QA_IDEMPOTENT", "false")
    judge_calls = model(monkeypatch, OUTPUTS)
    assert (await client.post(url, json=dict(body, request_id=first))).status_code == 409
    for invalid, reason in (
        (dict(receipt, case_id="Q2"), "case_mismatch"),
        (dict(receipt, index_version="old"), "index_version_mismatch"),
        (dict(receipt, ranking_stage="pre_rerank"), "ranking_stage_mismatch"),
        (dict(receipt, citations=[{"chunk_id": "f" * 64}]), "unknown_or_stale_chunk"),
    ):
        rejected = await client.post(url, json=dict(body, receipt=invalid))
        assert rejected.status_code == 422 and rejected.json()["detail"] == reason
    assert not judge_calls
    result = await client.post(url, json=body)
    assert result.status_code == 200 and result.json()["request_id"] == current
    charged = (await JudgeBudget.get(id=1)).used_micro
    assert (await client.post(url, json=body)).status_code == 409
    assert (await JudgeBudget.get(id=1)).used_micro == charged
    row = (await client.get(detail)).json()
    assert row["status"] == "succeeded" and row["request_id"] == row["response"]["request_id"] == current
    assert row["response"]["receipt_request_id"] == first
    original, retry = row["attempts"]
    assert original["request_id"] == first and retry["request_id"] == current
    assert original["operation_id"] == retry["operation_id"] == key
    assert original["resolution"] is None and retry["resolution"]["evidence_ref"] == "verified"
    assert retry["resolution"]["response"]["request_id"] == first
    assert retry["resolution"]["response"]["trace_id"] == receipt["trace_id"]
    summary = (await client.get(path)).json()
    assert summary["status"] == "completed" and summary["succeeded"] == summary["total"] == 1
    assert (await client.get(path + "?recompute=true")).json() == summary
    board = (await client.get(BATCHES + "/" + summary["run_id"])).json()
    assert board["cases"][0]["response"]["receipt_request_id"] == first
    assert board["cases"][0]["response"]["request_id"] == current
    assert board["ragas"]["paired"] == 1 and len(judge_calls) == 4 and len(sent) == 2


async def test_reject_receipts_outside_current_group(client, monkeypatch):
    chunks = export()
    case = real_case(chunks)
    # Identical payloads and sequence numbers must not bypass run or case isolation.
    version = await publish(client, [case, dict(case, case_id="Q2")], chunks)
    monkeypatch.setenv("QA_IDEMPOTENT", "true")
    monkeypatch.setenv("QA_RETRIES", "1")

    def timeout(request):
        raise httpx.ReadTimeout("lost")

    outbound(monkeypatch, timeout)
    path = await launch(client, version, adapter="qa")
    other = await launch(client, version, adapter="qa")
    detail = path + "/cases/Q1"
    url = detail + "/resolve"

    async def assert_rejected(pending, wrong_id):
        receipt = qa_reply(case["reference_chunk_ids"][0], request_id=wrong_id)
        body = {
            "request_id": pending["request_id"],
            "decision": "processed",
            "evidence_ref": "checked",
            "receipt": receipt,
        }
        result = await client.post(url, json=body)
        assert result.status_code == 422 and result.json()["detail"] == "request_mismatch"
        assert (await client.get(detail)).json() == pending

    old = (await client.get(detail)).json()
    for foreign in (path + "/cases/Q2", other + "/cases/Q1"):
        first = (await client.get(foreign)).json()["attempts"][0]
        await assert_rejected(old, first["request_id"])
    await assert_rejected(old, uuid4().hex)

    negative = {"request_id": old["request_id"], "decision": "not_received", "evidence_ref": "checked"}
    assert (await client.post(url, json=negative)).status_code == 200
    retry = {"operation_id": "next-group", "case_ids": ["Q1"]}
    assert (await client.post(path + "/retry", json=retry)).status_code == 202
    pending = (await client.get(detail)).json()
    assert pending["status"] == "pending_check" and pending["attempts"][-1]["group_no"] == 2
    assert (await client.post(url, json=negative)).status_code == 409
    await assert_rejected(pending, old["attempts"][0]["request_id"])


async def test_non_idempotent_resolution_requires_current_request(client, monkeypatch):
    chunks = export()
    case = real_case(chunks)
    version = await publish(client, [case], chunks)
    sent = []

    def timeout(request):
        assert "Idempotency-Key" not in request.headers
        sent.append(request.headers["X-Request-ID"])
        if len(sent) == 1:
            raise httpx.ConnectTimeout("not sent")
        raise httpx.ReadTimeout("unknown delivery")

    outbound(monkeypatch, timeout)
    path = await launch(client, version, adapter="qa")
    first, current = sent
    monkeypatch.setenv("QA_IDEMPOTENT", "true")
    url = path + "/cases/Q1/resolve"
    body = {"request_id": current, "decision": "processed", "evidence_ref": "checked"}
    receipt = qa_reply(case["reference_chunk_ids"][0], request_id=first)
    assert (await client.post(url, json=dict(body, receipt=receipt))).status_code == 422
    assert (await client.get(path)).json()["pending_check"] == 1
    receipt["request_id"] = current
    assert (await client.post(url, json=dict(body, receipt=receipt))).status_code == 200
    assert (await client.get(path)).json()["succeeded"] == 1 and len(sent) == 2


async def test_judge_retry_per_question_and_concurrency(client, monkeypatch):
    monkeypatch.setenv("RUN_CONCURRENCY", "2")
    monkeypatch.setenv("JUDGE_RETRIES", "1")
    cases = [dict(CASE, case_id=str(i), question=str(i)) for i in range(5)]
    replies = [dict(REPLY, case_id=str(i), request_id=str(i), generation_context=[]) for i in range(5)]
    version = await publish(client, cases)
    active = peak = 0
    calls = []

    async def handle(request):
        nonlocal active, peak
        active += 1
        peak = max(active, peak)
        await asyncio.sleep(0.02)
        active -= 1
        question = json.loads(json.loads(request.content)["messages"][1]["content"])["question"]
        calls.append(question)
        if calls.count(question) == 1:
            raise httpx.ReadTimeout("private")
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(OUTPUTS[0])}}]})

    outbound(monkeypatch, handle)
    path = await launch(client, version, judge=True, responses=replies)
    summary = (await client.get(path)).json()
    assert peak == 2 and len(calls) == 10 and summary["metrics"]["relevancy"]["valid"] == 5
    assert summary["metrics"]["faithfulness"]["failed"] == 5


async def test_refusal_scale_and_zero(client, monkeypatch):
    monkeypatch.setenv("RUN_CONCURRENCY", "1")
    cases = [
        dict(
            CASE,
            case_id=str(i),
            scenario="refusal",
            reference_chunk_ids=[],
            ground_truth="资料未提供功率",
        )
        for i in range(2)
    ]
    replies = [
        dict(
            REPLY,
            case_id=str(i),
            request_id=str(i),
            status=status,
            answer=answer,
            generation_context=None,
        )
        for i, (status, answer) in enumerate([("refused", "未提供功率"), ("answered", "功率100W")])
    ]

    def handle(request):
        data = json.loads(json.loads(request.content)["messages"][1]["content"])
        assert data["expect_refusal"] and data["history"] == []
        output = {"value": int(data["answer"] == "未提供功率"), "reason": "核实拒答"}
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(output)}}]})

    outbound(monkeypatch, handle)
    path = await launch(client, await publish(client, cases), judge=True, responses=replies)
    summary = (await client.get(path)).json()
    assert summary["refused"] == 1 and summary["scenarios"]["refusal"]["total"] == 2
    assert summary["metrics"]["recall"]["valid"] == 0
    assert (
        summary["metrics"]["relevancy"]["mean"] == 0.5 and summary["metrics"]["relevancy"]["zero"] == 1
    )
    assert [row["scores"]["relevancy"]["value"] for row in summary["cases"]] == [1, 0]


async def test_budget_reservation_cross_runs(client, monkeypatch):
    before = (await JudgeBudget.get(id=1)).used_micro
    monkeypatch.setenv("JUDGE_BUDGET_CNY", f"{(before + 100000) / 1000000:.6f}")
    calls = []

    async def handle(request):
        calls.append(request)
        await asyncio.sleep(0.04)
        # Uncertain charge: no token usage provided. Keep the reservation.
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(OUTPUTS[0])}}]})

    outbound(monkeypatch, handle)
    cases = [dict(CASE, case_id=str(i)) for i in range(3)]
    replies = [dict(REPLY, case_id=str(i), request_id=str(i), generation_context=[]) for i in range(3)]
    version = await publish(client, cases)
    for valid in (1, 0):
        path = await launch(client, version, judge=True, responses=replies)
        assert (await client.get(path)).json()["metrics"]["relevancy"]["valid"] == valid
    assert len(calls) == 1 and (await JudgeBudget.get(id=1)).used_micro <= before + 100000


async def test_safe_read_timeout_does_not_carry_session(client, monkeypatch):
    chunks = export()
    case = real_case(chunks)
    version = await publish(client, [case, dict(case, case_id="Q2")], chunks)
    monkeypatch.setenv("QA_IDEMPOTENT", "true")
    monkeypatch.setenv("RUN_CONCURRENCY", "1")
    calls = []

    def handle(request):
        calls.append(request)
        assert "cookie" not in request.headers
        if len(calls) == 1:
            raise httpx.ReadTimeout("idempotent")
        return httpx.Response(
            200, json=qa_reply(case["reference_chunk_ids"][0]), headers={"Set-Cookie": "session=old"}
        )

    outbound(monkeypatch, handle)
    path = await launch(client, version, adapter="qa")
    assert (await client.get(path)).json()["succeeded"] == 2
    assert len({r.headers["Idempotency-Key"] for r in calls}) == 2
    assert len({r.headers["X-Request-ID"] for r in calls}) == 3


async def test_answer_to_judge_boundaries_and_dashboard(client, monkeypatch):
    """A single successful QA call with no context still gets independent Relevancy."""
    chunks = export()
    case = real_case(chunks)
    version = await publish(client, [case], chunks)
    key = case["reference_chunk_ids"][0]
    calls = []

    def handle(request):
        calls.append(request.url.host)
        payload = json.loads(request.content)
        if request.url.host == "qa.invalid":
            assert payload == {"question": case["question"], "kb": "it", "top_k": 3}
            assert request.headers["Authorization"] == "Bearer qa-test-value"
            return httpx.Response(
                200,
                json=qa_reply(
                    key,
                    decision="ANSWER",
                    answer="甲类设备。",
                    citations=[{"chunk_id": key, "page": 1}],
                    cited_chunk_ids=[key],
                ),
            )
        assert request.headers["Authorization"] == "Bearer private-test-value"
        assert request.url.host == "judge.invalid"
        fields = json.loads(payload["messages"][1]["content"])
        assert fields["intent"] == case["ground_truth"] and fields["answer"] == "甲类设备。"
        assert "contexts" not in fields
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(OUTPUTS[0])}}]})

    outbound(monkeypatch, handle)
    path = await launch(client, version, adapter="qa", judge=True)
    summary = (await client.get(path)).json()
    batch = (await client.get(BATCHES + "/" + summary["run_id"])).json()
    detail = (await client.get(path + "/cases/Q1")).json()
    row = batch["cases"][0]
    assert calls == ["qa.invalid", "judge.invalid"]
    assert row["response"]["request_id"] == detail["request_id"] == detail["response"]["request_id"]
    assert row["scores"] == detail["scores"] == summary["cases"][0]["scores"]
    assert row["response"]["citations"] == [key] and row["response"]["generation_context"] is None
    assert row["scores"]["faithfulness"] == {
        "status": "failed",
        "reason": "context_missing",
        "value": None,
    }
    assert row["scores"]["relevancy"]["value"] == 0.5
    assert row["expected"]["judge_status"] == "failed"
    assert row["ragas"]["exclusion"] == "context_missing" and row["ragas"]["value"] is None
    assert batch["metrics"] == summary["metrics"] and batch["metrics"]["faithfulness"]["valid"] == 0
    assert summary["succeeded"] == 1 and summary["failed"] == 0
    assert (await client.post(path + "/retry", json={"operation_id": "denied"})).status_code == 409


async def test_qa_ten_cases_one_timeout_and_one_refusal(client, monkeypatch):
    chunks = export()
    case = real_case(chunks)
    key = case["reference_chunk_ids"][0]
    cases = [dict(case, case_id=str(i), question=str(i)) for i in range(10)]
    version = await publish(client, cases, chunks)
    seen = {str(i): 0 for i in range(10)}
    delays = []
    original_sleep = asyncio.sleep

    async def fake_sleep(delay):
        delays.append(delay)
        await original_sleep(0)

    monkeypatch.setattr("backend.runner.execution.asyncio.sleep", fake_sleep)
    monkeypatch.setenv("QA_IDEMPOTENT", "false")

    def handle(request):
        payload = json.loads(request.content)
        q = payload["question"]
        assert set(payload) == {"question", "kb", "top_k"}
        assert payload == {"question": q, "kb": "it", "top_k": 3}
        assert "ground_truth" not in str(payload) and "reference_chunk_ids" not in str(payload)
        seen[q] += 1
        if q == "0" and seen[q] <= 3:
            raise httpx.ConnectTimeout("not delivered")
        if q == "9":
            return httpx.Response(
                200, json=qa_reply(key, decision="INSUFFICIENT", answer="材料不足")
            )
        return httpx.Response(
            200,
            json=qa_reply(
                key,
                decision="ANSWER",
                answer="甲类设备。",
                cited_chunk_ids=[key],
                citations=[{"chunk_id": key}],
            ),
        )

    outbound(monkeypatch, handle)
    path = await launch(client, version, adapter="qa")
    first = (await client.get(path)).json()
    assert first["total"] == 10
    assert first["succeeded"] == 9 and first["failed"] == 1 and first["refused"] == 1
    assert delays == [1, 2]
    assert seen["0"] == 3 and all(seen[str(i)] == 1 for i in range(1, 10))

    retry = {"operation_id": uuid4().hex, "case_ids": ["0"]}
    retried = await client.post(path + "/retry", json=retry)
    assert retried.status_code == 202 and retried.json()["groups"] == {"0": 2}
    final = (await client.get(path)).json()
    assert seen == {str(i): 4 if i == 0 else 1 for i in range(10)}
    assert final["succeeded"] == final["total"] == 10 and final["failed"] == 0
    assert final["refused"] == 1
    assert final["metrics"]["recall"]["valid"] == final["metrics"]["precision"]["valid"] == 10
    attempts = (await client.get(path + "/cases/0")).json()["attempts"]
    assert [attempt["error"] for attempt in attempts] == ["timeout"] * 3 + [None]
    assert [attempt["group_no"] for attempt in attempts] == [1, 1, 1, 2]
    assert len({attempt["request_id"] for attempt in attempts}) == 4
    assert delays == [1, 2]
