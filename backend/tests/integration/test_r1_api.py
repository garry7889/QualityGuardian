"""No network. R1_TEST_MYSQL_URL selects a disposable MySQL database explicitly."""

import os
from contextlib import asynccontextmanager
from uuid import uuid4

import httpx
import pytest
import pytest_asyncio

from backend.adapters import mock
from backend.main import create_app
from backend.runner.service import StartRun, start
from backend.storage.migrate import migrate
from backend.storage.models import Run

pytestmark = pytest.mark.asyncio
BATCHES = "/api/v1/evaluation/batches"


@asynccontextmanager
async def session(url):
    app = create_app(url)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client,
    ):
        yield client


@pytest.fixture
def url(tmp_path):
    return os.environ.get("R1_TEST_MYSQL_URL") or f"sqlite://{tmp_path.as_posix()}/r1.sqlite3"


@pytest_asyncio.fixture
async def client(url):
    await migrate(url)
    async with session(url) as c:
        yield c


async def publish(c, cases, chunks=None):
    body = cases if chunks is None else {"cases": cases, "chunks": chunks}
    draft = (await c.post("/datasets/import", json=body)).json()
    assert not draft["errors"], draft
    result = await c.post(f"/datasets/{draft['draft_id']}/publish", json={"confirm_multi_hop": True})
    assert result.status_code == 200
    return result.json()["dataset_version_id"]


async def launch(c, version, **config):
    r = await c.post("/runs", json={"dataset_version_id": version, **config})
    assert r.status_code == 202, r.text
    return "/runs/" + r.json()["run_id"]


async def test_q1_persisted_after_restart(url, monkeypatch):
    await migrate(url)
    await migrate(url)
    async with session(url) as c:
        case, _ = mock.example_inputs()
        version = await publish(c, [case])
        token = uuid4().hex
        path = await launch(c, version, operation_id=token)
        assert await launch(c, version, operation_id=token) == path
        conflict = await c.post(
            "/runs",
            json={
                "dataset_version_id": version,
                "operation_id": token,
                "k": 2,
            },
        )
        assert conflict.status_code == 409
        first = (await c.get(path)).json()
        assert first["processed"] == first["succeeded"] == 1
        assert first["metrics"]["recall"]["mean"] == 0.5
        assert first["metrics"]["precision"]["mean"] == 1 / 3
        for name in ("faithfulness", "relevancy"):
            assert first["metrics"][name]["not_run"] == 1
            assert first["metrics"][name]["mean"] is None
    monkeypatch.setattr(mock, "EXAMPLES", None)
    async with session(url) as c:
        assert (await c.get(path + "?recompute=true")).json() == first
        row = (await c.get(path + "/cases/Q1")).json()
        assert row["request_id"] == "mock-001" and row["attempt_id"] == first["cases"][0]["attempt_id"]
        assert row["request"] == {"question": case["question"], "kb": "it", "top_k": 3}
        assert row["hits"] == ["B"] and row["missed"] == ["A"]
        assert row["evidence"]["A"]["line"] == 3 and row["response"]["citations"] == ["B"]
        assert row["scores"]["faithfulness"]["status"] == "not_run"


async def test_reject_invalid_until_explicit_exclusion(client):
    q, _ = mock.example_inputs()
    rows = [
        q,
        {},
        dict(q, case_id="bad", reference_chunk_ids=["P1", "B"]),
        dict(q, case_id="dup"),
        dict(q, case_id="dup"),
        dict(q, case_id="empty", reference_chunk_ids=[]),
        dict(q, case_id="v", index_version="other"),
        dict(q, case_id="blank", question=" "),
        dict(q, case_id="u", scenario="unknown"),
        dict(q, case_id="partial", reference_chunk_ids=["A"]),
    ]
    report = (await client.post("/datasets/import", json=rows)).json()
    assert report["valid"] == 1 and [e["row"] for e in report["errors"]] == list(range(2, 11))
    draft = report["draft_id"]
    assert (await client.post("/runs", json={"dataset_version_id": draft})).status_code == 409
    path = f"/datasets/{draft}/publish"
    assert (await client.post(path, json={})).status_code == 409
    assert (await client.post(path, json={"exclude_invalid": True})).status_code == 409
    r = await client.post(path, json={"exclude_invalid": True, "confirm_multi_hop": True})
    assert r.json()["excluded_rows"] == list(range(2, 11))
    assert (await client.get(await launch(client, draft))).json()["total"] == 1


async def test_mix_and_no_score_fallback(client):
    q, chunks = mock.example_inputs()
    chunks["children"].append({"id": "a", "text": "different"})
    cases = [q, dict(q, case_id="q1", scenario="refusal", reference_chunk_ids=[])]
    response = mock.default_response().model_dump()
    refusal = dict(response, case_id="q1", request_id="req2", status="refused", ranked_chunk_ids=[])
    version = await publish(client, cases, chunks)
    path = await launch(client, version, responses=[response, refusal])
    result = (await client.get(path)).json()
    assert result["refused"] == 1
    for metric in ("recall", "precision"):
        assert result["metrics"][metric]["valid"] == 1
        assert result["metrics"][metric]["not_applicable"] == 1
    assert result["metrics"]["precision"]["mean"] == 1 / 3
    assert (await client.get(path + "/cases/Q1")).json()["case_id"] == "Q1"
    row = (await client.get(path + "/cases/q1")).json()
    assert row["case_id"] == "q1" and "A" not in row["evidence"]
    for metric in ("recall", "precision"):
        assert row["scores"][metric]["status"] == "not_applicable"
        assert row["scores"][metric]["value"] is None
    # The actual answer must not change the annotated no-evidence intent.
    answered = dict(refusal, status="answered", ranked_chunk_ids=None)
    second = await launch(client, version, responses=[response, answered])
    summary = (await client.get(second)).json()
    assert summary["refused"] == 0 and summary["metrics"] == result["metrics"]


async def test_error_and_missing_are_not_zero(client):
    q, _ = mock.example_inputs()
    cases = [dict(q, case_id=f"Q{i}") for i in range(1, 6)]
    cases.append(dict(q, case_id="Q6", scenario="coreference", history=["Q", "A"]))
    cases.append(dict(q, case_id="Q7"))
    version = await publish(client, cases)
    base = mock.default_response().model_dump()
    replies = [dict(base, case_id=f"Q{i}", request_id=f"r{i}") for i in range(1, 6)]
    replies[1]["ranked_chunk_ids"] = []
    replies[2].pop("ranked_chunk_ids")
    replies[3]["index_version"] = "other"
    replies[4]["ranked_chunk_ids"] = ["X"]
    path = await launch(client, version, responses=replies)
    result = (await client.get(path)).json()
    assert result["processed"] == 7 and result["failed"] == 2 and result["skipped"] == 1
    recall = result["metrics"]["recall"]
    assert recall == {
        "mean": 0.5 / 3,
        "valid": 3,
        "zero": 2,
        "failed": 2,
        "missing": 1,
        "not_applicable": 1,
        "not_run": 0,
    }
    assert result["cases"][3]["error"] == "index_version_mismatch"
    assert result["cases"][5]["error"] == "multi_turn_unsupported"
    for metric in ("faithfulness", "relevancy"):
        assert result["metrics"][metric]["not_run"] == 7
        assert result["metrics"][metric]["failed"] == 0
    assert (await client.get(path + "?recompute=true")).json() == result
    assert (await client.get(path + "/cases/absent")).status_code == 404


async def test_case_sensitive_chunk_storage(client):
    q, chunks = mock.example_inputs()
    chunks["children"].append({"id": "a", "text": "different"})
    version = await publish(client, [dict(q, reference_chunk_ids=["A", "a", "A"])], chunks)
    path = await launch(client, version)
    row = (await client.get(path + "/cases/Q1")).json()
    assert row["reference_chunk_ids"] == ["A", "a"]
    assert row["evidence"]["a"]["text"] != row["evidence"]["A"]["text"]
    assert row["missed"] == ["A", "a"]


async def test_empty_batch_and_unknown_ids(client):
    assert (await client.post("/datasets/import", json=[])).status_code == 422
    assert (
        await client.post("/datasets/import", content=b"{", headers={"Content-Type": "application/json"})
    ).status_code == 422
    assert (await client.get("/runs/unknown")).status_code == 404
    assert (await client.post("/runs", json={"dataset_version_id": "unknown"})).status_code == 404
    draft = (await client.post("/datasets/import", json=[{}])).json()["draft_id"]
    r = await client.post(f"/datasets/{draft}/publish", json={"exclude_invalid": True})
    assert r.status_code == 409


async def test_ambiguous_response_is_rejected(client):
    case, _ = mock.example_inputs()
    version = await publish(client, [case])
    fixture = mock.default_response().model_dump()
    for replies in (
        [fixture, fixture],
        [dict(fixture, case_id="other")],
        [dict(fixture, authorization="sensitive-data")],
    ):
        r = await client.post("/runs", json={"dataset_version_id": version, "responses": replies})
        assert r.status_code == 422 and "sensitive-data" not in r.text


@pytest.mark.parametrize("stage", ["post_rerank", "pre_rerank"])
async def test_run_freezes_ranking_stage(client, stage):
    q, _ = mock.example_inputs()
    version = await publish(client, [q, dict(q, case_id="Q2")])
    first = dict(mock.default_response().model_dump(), ranking_stage=stage)
    other = "pre_rerank" if stage == "post_rerank" else "post_rerank"
    second = dict(first, case_id="Q2", request_id="r2", ranking_stage=other, ranked_chunk_ids=["A", "B"])
    config = {} if stage == "post_rerank" else {"ranking_stage": stage}
    operation = uuid4().hex
    path = await launch(client, version, operation_id=operation, responses=[first, second], **config)
    mixed = (await client.get(path)).json()
    assert mixed["ranking_stage"] == stage
    assert mixed["cases"][1]["error"] == "ranking_stage_mismatch"
    for metric, mean in (("recall", 0.5), ("precision", 1 / 3)):
        assert mixed["metrics"][metric]["valid"] == 1
        assert mixed["metrics"][metric]["mean"] == mean
    detail = (await client.get(path + "/cases/Q2")).json()
    assert detail["response"]["ranking_stage"] == other
    assert detail["scores"]["recall"]["value"] is None and "hits" not in detail
    batch = (await client.get(f"{BATCHES}/{mixed['run_id']}")).json()
    assert batch["metrics"] == mixed["metrics"]
    assert batch["cases"][1]["response"]["status"] == "error"
    assert batch["cases"][1]["response"]["ranked_chunk_ids"] is None
    assert batch["cases"][1]["expected"]["recall"] is None
    assert (await client.get(path + "?recompute=true")).json() == mixed
    retry = await client.post(
        "/runs",
        json={
            "dataset_version_id": version,
            "operation_id": operation,
            "ranking_stage": other,
            "responses": [first, second],
        },
    )
    assert retry.status_code == 409

    second["ranking_stage"] = stage
    path = await launch(client, version, responses=[first, second], **config)
    same = (await client.get(path)).json()
    assert same["metrics"]["recall"]["valid"] == 2
    assert same["metrics"]["recall"]["mean"] == 0.75
    assert same["metrics"]["precision"]["mean"] == 0.5
    assert (await client.get(path + "?recompute=true")).json() == same


async def test_refusal_intent_requires_explicit_empty_references(client):
    q, _ = mock.example_inputs()
    missing = {key: value for key, value in q.items() if key != "reference_chunk_ids"}
    rows = [
        q,
        dict(q, case_id="Q3", scenario="refusal", reference_chunk_ids=["A"]),
        dict(q, case_id="Q4", scenario="single_hop", reference_chunk_ids=[]),
        dict(missing, case_id="Q5", scenario="refusal"),
        dict(missing, case_id="Q6"),
    ]
    report = (await client.post("/datasets/import", json=rows)).json()
    assert report["valid"] == 1
    assert [(e["row"], e["case_id"], e["errors"]) for e in report["errors"]] == [
        (2, "Q3", ["refusal_with_references"]),
        (3, "Q4", ["empty_references"]),
        (4, "Q5", ["reference_chunk_ids:missing"]),
        (5, "Q6", ["reference_chunk_ids:missing"]),
    ]
    path = f"/datasets/{report['draft_id']}/publish"
    approval = {"confirm_multi_hop": True}
    blocked = await client.post(path, json=approval)
    assert blocked.status_code == 409 and blocked.json()["detail"] == "confirm_exclusion_required"
    published = (await client.post(path, json={**approval, "exclude_invalid": True})).json()
    assert published["count"] == 1 and published["excluded_rows"] == [2, 3, 4, 5]


async def test_missing_fixture_is_not_a_judge_failure(client):
    q, _ = mock.example_inputs()
    path = await launch(client, await publish(client, [q]), responses=[])
    result = (await client.get(path)).json()
    row = (await client.get(path + "/cases/Q1")).json()
    assert result["failed"] == 1 and row["status"] == "failed" and row["error"] == "missing_fixture"
    assert result["judge_status"] == "not_run"
    for metric in ("recall", "precision"):
        assert result["metrics"][metric]["valid"] == 0 and result["metrics"][metric]["mean"] is None
    for metric in ("faithfulness", "relevancy"):
        assert row["scores"][metric] == {"status": "not_run", "value": None, "reason": "judge_disabled"}
        assert result["metrics"][metric]["not_run"] == 1
        assert result["metrics"][metric]["failed"] == 0
    assert (await client.get(path + "?recompute=true")).json() == result


async def test_dot_segments_cannot_be_published(client):
    q, _ = mock.example_inputs()
    rows = [dict(q, case_id=value) for value in (".", "..", "Q.1", "q.1")]
    report = (await client.post("/datasets/import", json=rows)).json()
    assert report["valid"] == 2
    assert [e["case_id"] for e in report["errors"]] == [".", ".."]
    assert all(e["errors"] == ["case_id:dot_segment"] for e in report["errors"])
    path = f"/datasets/{report['draft_id']}/publish"
    assert (await client.post(path, json={"confirm_multi_hop": True})).status_code == 409


async def test_http_dashboard_lists_and_opens_persisted_q1(url, monkeypatch):
    monkeypatch.delenv("FRONTEND_ORIGIN", raising=False)
    await migrate(url)
    async with session(url) as c:
        q, chunks = mock.example_inputs()
        version = await publish(c, [q])
        path = await launch(c, version)
        summary = (await c.get(path)).json()
        run_id = summary["run_id"]
        detail = (await c.get(path + "/cases/Q1")).json()
    monkeypatch.setattr(mock, "EXAMPLES", None)
    async with session(url) as c:
        for origin in ("http://127.0.0.1:5173", "http://localhost:5173"):
            listing = await c.get(BATCHES, headers={"Origin": origin})
            assert listing.headers["access-control-allow-origin"] == origin
        meta = next(m for m in listing.json()["items"] if m["batch_id"] == run_id)
        assert meta["dataset_version"] == version and meta["case_count"] == 1
        assert meta["index_version"] == q["index_version"] and meta["ranking_stage"] == "post_rerank"
        assert meta["title"] and meta["created_at"] and meta["k"] == 3
        assert "cases" not in meta and "fixtures" not in meta
        batch = (await c.get(f"{BATCHES}/{run_id}")).json()
        assert {key: batch[key] for key in meta} == meta
        assert batch["metrics"] == summary["metrics"]
        (bundle,) = batch["cases"]
        assert bundle["case"]["case_id"] == bundle["response"]["case_id"] == "Q1"
        assert bundle["case"]["reference_chunk_ids"] == ["A", "B"]
        assert bundle["response"] == detail["response"]
        assert bundle["scores"] == detail["scores"]
        assert bundle["expected"] == {
            "case_id": "Q1",
            "k": 3,
            "recall": 0.5,
            "precision": 1 / 3,
            "faithfulness": None,
            "relevancy": None,
            "judge_status": "not_run",
        }
        assert batch["source_file"] == chunks["source"]
        assert batch["source_text"] == chunks["source_text"]
        evidence = {x["id"]: x["text"] for x in batch["chunks"]["children"]}
        for key in ("A", "B"):
            assert evidence[key] == detail["evidence"][key]["text"]
            assert evidence[key] in batch["source_text"]
        assert (await c.get(f"{BATCHES}/unknown")).status_code == 404


async def test_dashboard_excludes_pending_and_has_no_invented_source(client):
    q, chunks = mock.example_inputs()
    del chunks["source_text"]
    chunks["source"] = "custom-manual.md"
    version = await publish(client, [q], chunks)
    pending, _ = await start(StartRun(dataset_version_id=version))
    listing = (await client.get(BATCHES)).json()["items"]
    assert all(m["batch_id"] != pending.id for m in listing)
    assert (await client.get(f"{BATCHES}/{pending.id}")).status_code == 409
    path = await launch(client, version, responses=[])
    batch = (await client.get(f"{BATCHES}/{path.split('/')[-1]}")).json()
    assert batch["source_file"] == "custom-manual.md" and batch["source_text"] is None
    row = batch["cases"][0]
    assert row["error"] == "missing_fixture" and row["response"]["status"] == "error"
    assert row["expected"]["judge_status"] == "not_run" and row["expected"]["recall"] is None


async def test_legacy_snapshot_does_not_mix_pre_rerank_into_q1(client):
    q, _ = mock.example_inputs()
    version = await publish(client, [q])
    response = dict(mock.default_response().model_dump(), ranking_stage="pre_rerank")
    path = await launch(client, version, ranking_stage="pre_rerank", responses=[response])
    run = await Run.get(id=path.split("/")[-1])
    # Simulate the first R1 release: a scored response with no frozen stage.
    del run.config["ranking_stage"]
    await run.save(update_fields=["config"])
    summary = (await client.get(path)).json()
    assert summary["failed"] == 1 and summary["metrics"]["recall"]["valid"] == 0
    assert (await client.get(path + "?recompute=true")).json() == summary
    detail = (await client.get(path + "/cases/Q1")).json()
    assert detail["error"] == "ranking_stage_mismatch" and "hits" not in detail


async def test_runs_list_matches_summary_and_drills_down_to_evidence(client):
    q, chunks = mock.example_inputs()
    version = await publish(client, [q])
    pending, _ = await start(StartRun(dataset_version_id=version))
    path = await launch(client, version, responses=[mock.default_response().model_dump()])
    summary = (await client.get(path)).json()
    runs = (await client.get("/runs")).json()["items"]
    by_id = {r["run_id"]: r for r in runs}
    assert by_id[pending.id]["status"] == "running"
    assert by_id[pending.id]["pending"] == 1 and by_id[pending.id]["processed"] == 0
    meta = by_id[summary["run_id"]]
    for key in (
        "dataset_version_id",
        "index_version",
        "ranking_stage",
        "k",
        "total",
        "status",
        "processed",
    ):
        assert meta[key] == summary[key]
    assert meta["status"] == "completed" and meta["created_at"]
    assert {"cases", "fixtures", "responses", "ground_truth"}.isdisjoint(meta)
    case_id = summary["cases"][0]["case_id"]
    detail = (await client.get(f"/runs/{meta['run_id']}/cases/{case_id}")).json()
    for key in ("A", "B"):
        evidence = detail["evidence"][key]
        assert evidence["id"] == key and evidence["source"] == chunks["source"]
        assert evidence["text"] == chunks["source_text"].splitlines()[evidence["line"] - 1]


@pytest.mark.parametrize("context", [{}, {"generation_context": None}, {"generation_context": []}])
async def test_missing_context_only_affects_faithfulness(client, context):
    q, _ = mock.example_inputs()
    version = await publish(client, [q])
    response = mock.default_response().model_dump(exclude={"generation_context"})
    path = await launch(client, version, responses=[{**response, **context}])
    summary = (await client.get(path)).json()
    scores = summary["cases"][0]["scores"]
    assert scores["faithfulness"] == {"status": "not_run", "value": None, "reason": "context_missing"}
    assert scores["relevancy"] == {"status": "not_run", "value": None, "reason": "judge_disabled"}
    assert summary["metrics"]["recall"]["mean"] == 0.5 and summary["succeeded"] == 1
    assert (await client.get(path + "/cases/Q1")).json()["scores"] == scores
    batch = (await client.get(f"{BATCHES}/{summary['run_id']}")).json()
    assert batch["cases"][0]["scores"] == scores
    assert (await client.get(path + "?recompute=true")).json() == summary
