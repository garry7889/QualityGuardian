"""No network. R1_TEST_MYSQL_URL selects a disposable MySQL database explicitly."""

import os
from contextlib import asynccontextmanager
from uuid import uuid4

import httpx
import pytest
import pytest_asyncio

from backend.adapters import mock
from backend.main import create_app
from backend.storage.migrate import migrate

pytestmark = pytest.mark.asyncio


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
    refusal = dict(response, case_id="q1", request_id="req2", status="refused", ranked_chunk_ids=None)
    version = await publish(client, cases, chunks)
    path = await launch(client, version, responses=[response, refusal])
    result = (await client.get(path)).json()
    assert result["refused"] == 1 and result["metrics"]["recall"]["valid"] == 1
    assert result["metrics"]["recall"]["not_applicable"] == 1
    assert result["metrics"]["precision"]["mean"] == 1 / 3
    row = (await client.get(path + "/cases/q1")).json()
    assert row["case_id"] == "q1" and "A" not in row["evidence"]
    assert row["scores"]["recall"]["value"] is None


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
