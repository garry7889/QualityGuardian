"""US26/J3 through the same API as the dashboard. All external traffic is stubbed."""

import asyncio
import json

import httpx
import pytest

from backend.tests.integration.test_r1_api import BATCHES, launch, publish
from backend.tests.integration.test_r2_api import (
    CASE,
    REPLY,
    export,
    outbound,
    qa_reply,
    real_case,
)
from backend.tests.integration.test_r2_api import client as r2_client
from scripts.check_us26 import exercise, samples

client = r2_client
pytestmark = pytest.mark.asyncio
ANSWER = {"all_points_correct": True, "conflict": False}
PAIR = {"claim_id": "period", "chunk_id": "B", "supported": True}


def assessment(row, **kwargs):
    return {
        "case_id": row["case_id"],
        "attempt_id": row["attempt_id"],
        "revision": 0,
        "evidence_ref": "J3-01",
        **kwargs,
    }


async def test_j3_replay(client):
    path, stats = await exercise(client)
    assert stats["total"] == stats["completed"] == 50
    assert stats["coverage"] == 1 and not stats["excluded"]
    assert stats["citation_accuracy"]["empty"] == 47
    summary = (await client.get(path)).json()
    batch = (await client.get(BATCHES + "/" + summary["run_id"])).json()
    assert batch["title"].startswith("R2 · ")
    rows = {r["case_id"]: r["business"] for r in summary["cases"]}
    assert rows["U01"]["first_ms"] == 850 and rows["U01"]["pairs"] == 2
    assert rows["U03"]["invalid"] == 1
    assert [k for k, row in rows.items() if row["correct"] is False] == [
        "U37",
        "U38",
        "U39",
        "U40",
        "U50",
    ]


async def test_quantiles_and_incomplete_stream(client):
    cases, fixtures, _ = samples()
    end = {"kind": "end", "elapsed_ms": 2000}
    body = {"kind": "body", "text": "首字"}
    events = [[dict(body, elapsed_ms=i), end] for i in range(20, 0, -1)]
    events += [
        [body, dict(body, elapsed_ms=85), end],  # missing first timestamp
        [dict(body, elapsed_ms=20, text=" \t\n"), end],
        [dict(body, elapsed_ms=1)],  # never ended
    ]
    for f, stream in zip(fixtures, events):
        f["stream_events"] = stream
    n = len(events)
    path = await launch(client, await publish(client, cases[:n]), responses=fixtures[:n])
    result = (await client.get(path)).json()
    stats = result["business_metrics"]
    assert stats["first_response_ms"] == {"valid": 20, "missing": 2, "p50": 10, "p95": 19}
    assert stats["exclusion_reasons"] == {"stream_incomplete": 1}
    assert stats["answer_accuracy"]["pending"] == 22
    assert stats["answer_accuracy"]["value"] is None and stats["coverage"] == 22 / 23
    assert result["cases"][-1]["business"] is None


async def test_stream_order_and_valid_zero(client):
    version = await publish(client, [CASE])
    end = {"kind": "end", "elapsed_ms": 2000}
    body = {"kind": "body", "elapsed_ms": 0, "text": "首字"}
    for events in (
        [end, body],
        [dict(body, elapsed_ms=-1), end],
        [dict(body, elapsed_ms=2001), end],
    ):
        response = await client.post(
            "/runs",
            json={"dataset_version_id": version, "responses": [dict(REPLY, stream_events=events)]},
        )
        assert response.status_code == 422
    path = await launch(client, version, responses=[dict(REPLY, stream_events=[body, end, end])])
    stats = (await client.get(path)).json()["business_metrics"]
    assert stats["first_response_ms"] == {"valid": 1, "missing": 0, "p50": 0, "p95": 0}


@pytest.mark.parametrize("first,end,total", [(850, 900, 100), (850, 900, 875), (850, None, 100)])
async def test_reject_events_after_total_latency(client, first, end, total):
    version = await publish(client, [CASE])
    events = [
        {"kind": "body", "text": "首字", "elapsed_ms": first},
        {"kind": "end", "elapsed_ms": end},
    ]
    fixture = dict(REPLY, stream_events=events, latency_ms=total)
    result = await client.post(
        "/runs", json={"dataset_version_id": version, "responses": [fixture]}
    )
    assert result.status_code == 422
    runs = (await client.get("/runs")).json()["items"]
    assert all(run["dataset_version_id"] != version for run in runs)


@pytest.mark.parametrize("first,end,total", [(850, 900, 1000), (0, 0, 0), (None, 900, 1000)])
async def test_consistent_stream_and_total_are_independent(client, first, end, total):
    version = await publish(client, [CASE])
    events = [
        {"kind": "body", "text": "首字", "elapsed_ms": first},
        {"kind": "end", "elapsed_ms": end},
    ]
    fixture = dict(REPLY, stream_events=events, latency_ms=total)
    path = await launch(client, version, responses=[fixture])
    stats = (await client.get(path)).json()["business_metrics"]
    assert stats["first_response_ms"] == {
        "valid": int(first is not None),
        "missing": int(first is None),
        "p50": first,
        "p95": first,
    }
    assert stats["latency_ms"] == {"valid": 1, "missing": 0, "p50": total, "p95": total}


async def test_missing_record_empty_and_unmapped_are_distinct(client):
    cases, fixtures, _ = samples()
    fixtures[0].pop("citations")
    fixtures[1].update(citations=[], answer=" ")
    path = await launch(client, await publish(client, cases[:3]), responses=fixtures[:3])
    result = (await client.get(path)).json()
    stats = result["business_metrics"]
    assert stats["answer_accuracy"] == {
        "numerator": 0,
        "denominator": 3,
        "valid": 1,
        "pending": 2,
        "value": None,
    }
    assert stats["refusal_accuracy"]["denominator"] == 0
    assert stats["refusal_accuracy"]["value"] is None
    citation = stats["citation_accuracy"]
    assert citation["missing_record"] == citation["unmapped"] == 1
    assert citation["empty"] == citation["missing_citations"] == 1
    assert citation["valid"] == 0 and citation["value"] is None
    batch = (await client.get(BATCHES + "/" + result["run_id"])).json()
    assert batch["business_metrics"] == stats and batch["cases"][0]["response"]["citations"] == []
    assert "citations" not in (await client.get(path + "/cases/U01")).json()["response"]


async def test_pair_validation_revision_history_and_atomicity(client):
    cases, fixtures, _ = samples()
    fixtures[0]["citations"] = ["B", "B", "unknown"]
    path = await launch(client, await publish(client, cases[:2]), responses=fixtures[:2])
    first, second = (await client.get(path)).json()["cases"]
    url = path + "/business-reviews"
    pairs = [
        PAIR,
        PAIR,
        dict(PAIR, claim_id="class", supported=False),
        dict(PAIR, chunk_id="unknown"),
    ]
    review = assessment(first, answer=ANSWER, pairs=pairs)
    for invalid in (
        dict(review, pairs=[PAIR]),
        dict(review, pairs=pairs + [dict(PAIR, supported=False)]),
        dict(review, refusal={"explicit_insufficiency": True, "fabricated": False}),
        dict(review, evidence_ref=" "),
        dict(review, answer=dict(ANSWER, conflict="false")),
        assessment(first),
        dict(review, pairs=[*pairs, dict(PAIR, chunk_id="C")]),
    ):
        assert (await client.post(url, json=[invalid])).status_code == 422
    assert (await client.post(url, json=[review, review])).status_code == 422
    assert (
        await client.post(
            url, json=[review, assessment(second, attempt_id=first["attempt_id"], answer=ANSWER)]
        )
    ).status_code == 409
    detail = path + "/cases/U01"
    assert not (await client.get(detail)).json()["business_reviews"]
    results = await asyncio.gather(*(client.post(url, json=[review]) for _ in range(2)))
    assert sorted(r.status_code for r in results) == [201, 409]
    stats = (await client.get(path)).json()["business_metrics"]
    metric = stats["citation_accuracy"]
    assert metric["invalid"] == 1 and metric["value"] == 1 / 3 and metric["unmapped"] == 1
    assert stats["answer_accuracy"]["pending"] == 1 and stats["answer_accuracy"]["value"] is None
    assert (
        await client.post(url, json=[assessment(first, revision=1, answer=ANSWER)])
    ).status_code == 422
    edit = dict(review, revision=1, evidence_ref="J3-02", answer=dict(ANSWER, conflict=True))
    assert (
        await client.post(url, json=[edit, assessment(second, answer=ANSWER)])
    ).status_code == 201
    row = (await client.get(detail)).json()
    assert [r["revision"] for r in row["business_reviews"]] == [1, 2]
    assert row["business_reviews"][0]["answer"] == ANSWER
    assert row["business"]["revision"] == 2 and row["business"]["correct"] is False
    assert (await client.get(path + "?recompute=true")).json()["business_metrics"][
        "answer_accuracy"
    ]["value"] == 0.5


async def test_revision_preserves_each_claim_on_the_same_chunk(client):
    path = await launch(client, await publish(client, [CASE]))
    url = path + "/business-reviews"
    detail = path + "/cases/Q1"
    row = (await client.get(detail)).json()
    batch = BATCHES + "/" + row["run_id"]
    wrong = dict(PAIR, claim_id="class", supported=False)
    first = assessment(row, pairs=[PAIR, wrong])
    assert (await client.post(url, json=[first])).status_code == 201

    async def check_views(revision, hits):
        for endpoint in (path, path + "?recompute=true", batch):
            result = (await client.get(endpoint)).raise_for_status().json()
            metric = result["business_metrics"]["citation_accuracy"]
            assert result["cases"][0]["business"]["revision"] == revision
            assert (metric["numerator"], metric["denominator"], metric["value"]) == (
                hits,
                2,
                hits / 2,
            )

    await check_views(1, 1)
    before = (await client.get(detail)).json()["business_reviews"]
    edit = dict(first, revision=1, evidence_ref="J3-correction")
    for pairs in ([PAIR], [PAIR, PAIR], [PAIR, dict(wrong, claim_id="other")]):
        rejected = await client.post(url, json=[dict(edit, pairs=pairs)])
        assert (
            rejected.status_code == 422
            and rejected.json()["detail"] == "incomplete_business_revision"
        )
    assert (await client.get(detail)).json()["business_reviews"] == before
    await check_views(1, 1)

    complete = dict(edit, pairs=[wrong, dict(PAIR, supported=False)])
    assert (await client.post(url, json=[complete])).status_code == 201
    await check_views(2, 0)
    history = (await client.get(detail)).json()["business_reviews"]
    assert history[:1] == before and len(history) == 2
    assert history[1]["evidence_ref"] == "J3-correction"
    assert [p["supported"] for p in history[1]["pairs"]] == [False, False]


async def test_refusal_requires_reason_no_fabrication_and_expected_decision(client):
    cases, fixtures, _ = samples()
    fixtures[42].update(status="answered", answer="这台设备售价 800 元。")
    path = await launch(client, await publish(client, cases[40:43]), responses=fixtures[40:43])
    first, second, third = (await client.get(path)).json()["cases"]
    check = {"explicit_insufficiency": False, "fabricated": False}
    url = path + "/business-reviews"
    assert (await client.post(url, json=[assessment(third, refusal=check)])).status_code == 422
    assert (
        await client.post(
            url,
            json=[
                assessment(first, refusal=check),
                assessment(
                    second, refusal=dict(check, explicit_insufficiency=True, fabricated=True)
                ),
            ],
        )
    ).status_code == 201
    stats = (await client.get(path)).json()["business_metrics"]
    assert stats["refusal_accuracy"]["value"] == 0 and stats["refusal_accuracy"]["valid"] == 3
    assert stats["false_refusal_rate"]["value"] is None


async def test_timeout_and_skipped_are_excluded_then_retry_counts_once(client, monkeypatch):
    monkeypatch.setenv("QA_RETRIES", "0")
    other = dict(CASE, case_id="Q2", scenario="coreference", history=["问题"])
    version = await publish(client, [CASE, other])
    path = await launch(client, version, mock_timeouts={"Q1": 1})
    result = (await client.get(path)).json()
    stats = result["business_metrics"]
    assert stats["completed"] == 0 and stats["coverage"] == 0
    assert stats["first_response_ms"]["missing"] == 0
    assert stats["excluded"] == {"failed": 1, "skipped": 1}
    assert stats["exclusion_reasons"] == {"timeout": 1, "multi_turn_unsupported": 1}
    old = assessment(result["cases"][0], answer=ANSWER)
    url = path + "/business-reviews"
    assert (await client.post(url, json=[old])).status_code == 409
    assert (await client.post(path + "/retry", json={"operation_id": "retry"})).status_code == 202
    assert (await client.post(url, json=[old])).status_code == 409
    row = (await client.get(path + "/cases/Q1")).json()
    assert len(row["attempts"]) == 2
    check = assessment(row, answer=dict(ANSWER, all_points_correct=False))
    assert (await client.post(url, json=[check])).status_code == 201
    final = (await client.get(path)).json()["business_metrics"]
    assert final["completed"] == 1 and final["answer_accuracy"]["denominator"] == 1
    assert final["answer_accuracy"]["value"] == 0 and final["first_response_ms"]["missing"] == 1


@pytest.mark.parametrize("kind", ["unsupported", "unknown", "cross_kb", "stale_version"])
async def test_citation_boundary_with_identical_mock_and_qa_inputs(client, monkeypatch, kind):
    chunks = export()
    case = real_case(chunks)
    candidate = case["reference_chunk_ids"][0]
    other_kb = next(
        r["chunk_id"] for r in chunks["rows"] if r["kb_id"] != chunks["rows"][0]["kb_id"]
    )
    cited = {"unknown": "unknown", "cross_kb": other_kb}.get(kind, candidate)
    index = "old" if kind == "stale_version" else case["index_version"]
    version = await publish(client, [case], chunks)
    fixture = dict(
        REPLY,
        index_version=index,
        ranked_chunk_ids=[candidate],
        citations=[cited],
        answer="每 60 天维护一次。",
        generation_context=None,
        latency_ms=850,
    )
    receipt = qa_reply(
        candidate,
        decision="ANSWER",
        answer=fixture["answer"],
        index_version=index,
        ranking_stage=fixture["ranking_stage"],
        cited_chunk_ids=[cited],
        citations=[{"chunk_id": cited}],
    )
    outbound(monkeypatch, lambda request: httpx.Response(200, json=receipt))
    for adapter in ("mock", "qa"):
        config = {"responses": [fixture]} if adapter == "mock" else {}
        path = await launch(client, version, adapter=adapter, **config)
        row = (await client.get(path + "/cases/Q1")).json()
        check = assessment(row, pairs=[dict(PAIR, chunk_id=cited, supported=False)])
        post = await client.post(path + "/business-reviews", json=[check])
        error = None
        if kind == "stale_version":
            error = "index_version_mismatch"
        elif adapter == "qa" and kind in ("unknown", "cross_kb"):
            error = "unknown_or_stale_chunk"
        assert row["error"] == error
        assert post.status_code == (409 if error else 201)
        stats = (await client.get(path)).json()["business_metrics"]
        assert stats["total"] == 1 and stats["completed"] == int(not error)
        assert stats["coverage"] == int(not error)
        assert stats["exclusion_reasons"] == ({error: 1} if error else {})
        metric = stats["citation_accuracy"]
        assert metric["numerator"] == 0 and metric["denominator"] == int(not error)
        assert metric["invalid"] == int(not error and kind in ("unknown", "cross_kb"))
        assert metric["value"] == (None if error else 0)
        for endpoint in (path + "?recompute=true", BATCHES + "/" + row["run_id"]):
            assert (await client.get(endpoint)).json()["business_metrics"] == stats


@pytest.mark.parametrize("recover", [False, True])
async def test_sync_latency_never_becomes_first_character(client, monkeypatch, recover):
    chunks = export()
    case = real_case(chunks)
    key = case["reference_chunk_ids"][0]
    version = await publish(client, [case], chunks)
    receipt = qa_reply(
        key,
        decision="ANSWER",
        answer="合成条款",
        cited_chunk_ids=[key],
        citations=[{"chunk_id": key}],
        first_ms=11,
    )
    sent = []

    def handle(request):
        sent.append(json.loads(request.content))
        if recover:
            raise httpx.ReadTimeout("uncertain")
        return httpx.Response(200, json=receipt)

    outbound(monkeypatch, handle)
    path = await launch(client, version, adapter="qa")
    detail = path + "/cases/Q1"
    if recover:
        pending = (await client.get(path)).json()
        assert pending["business_metrics"]["excluded"] == {"pending_check": 1}
        body = {
            "request_id": pending["cases"][0]["request_id"],
            "decision": "processed",
            "evidence_ref": "verified",
            "receipt": receipt,
        }
        assert (await client.post(detail + "/resolve", json=body)).status_code == 200
    row = (await client.get(detail)).json()
    assert row["business"]["first_ms"] is None
    check = assessment(row, pairs=[dict(PAIR, chunk_id=key)])
    assert (await client.post(path + "/business-reviews", json=[check])).status_code == 201
    stats = (await client.get(path)).json()["business_metrics"]
    assert stats["first_response_ms"] == {"valid": 0, "missing": 1, "p50": None, "p95": None}
    assert stats["latency_ms"] == {"valid": 1, "missing": 0, "p50": 850, "p95": 850}
    assert stats["citation_accuracy"]["value"] == 1 and stats["answer_accuracy"]["pending"] == 1
    assert sent == [{"question": case["question"], "kb": "it", "top_k": 3}]
