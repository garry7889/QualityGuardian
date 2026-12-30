"""Public R3 paths on SQLite and the same disposable MySQL fixture as R2."""

import json
from io import BytesIO
from uuid import uuid4
from zipfile import ZipFile

import httpx
import pytest
from docx import Document

from backend.adapters import mock
from backend.adapters.knowledge import SNAPSHOT
from backend.storage.models import Experiment, Run, Score
from backend.tests.integration.test_r1_api import BATCHES, launch, publish
from backend.tests.integration.test_r2_api import (
    OUTPUTS,
    export,
    model,
    outbound,
    qa_reply,
    real_case,
)
from backend.tests.integration.test_r2_api import client as r2_client

pytestmark = pytest.mark.asyncio
CASE, CHUNKS = mock.example_inputs()
REPLY = mock.default_response().model_dump()
ROOT = "/experiments"
client = r2_client


def reply(key, ranks, **kwargs):
    return {**REPLY, "case_id": key, "request_id": uuid4().hex, "ranked_chunk_ids": ranks, **kwargs}


async def run(c, dataset, responses, **kwargs):
    path = await launch(c, dataset, responses=responses, **kwargs)
    return path.split("/")[-1]


async def bind(c, left, right, **kwargs):
    body = {"baseline_run_id": left, "experiment_run_id": right, **kwargs}
    result = await c.post(ROOT, json=body)
    assert result.status_code == 201, result.text
    return result.json()


@pytest.mark.parametrize(
    "top,k,judge,timeout,changed,other,summary",
    [
        (5, 1, False, 30, ["top_k"], ["k"], "候选数量 top-k、计分位置 k"),
        (5, 3, False, 30, ["top_k"], [], "候选数量 top-k"),
        (3, 1, False, 30, [], ["k"], "计分位置 k"),
        (None, 5, False, 30, ["top_k"], [], "候选数量 top-k"),
        (3, 3, False, 30, [], [], "未检出已知配置差异"),
        (3, 3, True, 30, [], ["judge_status"], "裁判启用状态"),
        (3, 3, False, 60, [], ["policy.timeout"], "问答超时（秒）"),
        (
            5,
            1,
            True,
            60,
            ["top_k"],
            ["judge_status", "k", "policy.timeout"],
            "候选数量 top-k、裁判启用状态、计分位置 k、问答超时（秒）",
        ),
    ],
)
async def test_configuration_summary(
    client, monkeypatch, top, k, judge, timeout, changed, other, summary
):
    dataset = await publish(client, [CASE], dict(CHUNKS, chunk_size=512))

    async def launch_round(limit, cut, enabled):
        cfg = {"top_k": limit or cut, "rerank": False}
        response = reply("Q1", ["A", "B"], effective_config=cfg)
        return await run(client, dataset, [response], top_k=limit, k=cut, judge=enabled)

    a = await launch_round(None, 3, False)
    monkeypatch.setenv("QA_TIMEOUT", str(timeout))
    if judge:
        model(monkeypatch, OUTPUTS.copy())
    b = await launch_round(top, k, judge)
    for left, right in ((a, b), (b, a)):
        report = await bind(client, left, right)
        assert report["common_k"] == min(k, 3)
        assert report["changed_factors"] == changed and report["other_changes"] == other
        assert report["change_summary"] == summary
        multi = len(changed + other) > 1
        assert report["multi_factor_warning"] is multi
        warning = "多项变化，无法单独归因。"
        assert (warning in report["warnings"]) == multi
        path = f"{ROOT}/{report['experiment_id']}/report"
        assert (await client.get(path)).json() == report
        doc = Document(BytesIO((await client.get(path + ".docx")).content))
        assert doc.paragraphs[1].text.endswith("检测到的变化  " + summary)
        assert (warning in [p.text for p in doc.paragraphs]) == multi
        assert any(f"超时 {timeout} 秒" in p.text for p in doc.paragraphs)


async def test_conflicting_candidate_limit_cannot_hide_independent_cut(client):
    dataset = await publish(client, [CASE], dict(CHUNKS, chunk_size=512))
    base = await run(client, dataset, [reply("Q1", [], effective_config={"rerank": False})])
    fixture = reply("Q1", [], effective_config={"top_k": 5, "rerank": False})
    trial = await run(client, dataset, [fixture], k=5, top_k=4)
    report = await bind(client, base, trial)
    assert report["experiment"]["config"]["conflicts"] == ["top_k"]
    assert report["multi_factor_warning"] and report["other_changes"] == ["k"]
    assert report["common_k"] == 3


async def test_legacy_summary_uses_only_saved_keys_without_rewriting(client):
    ds = await publish(client, [CASE])
    a, b = [await run(client, ds, [reply("Q1", [])], top_k=3, k=k) for k in [3, 1]]
    old = await bind(client, a, b)
    del old["change_summary"]
    old["other_changes"].append("private-test-value")
    await Experiment.filter(id=old["experiment_id"]).update(report=old)
    path = f"{ROOT}/{old['experiment_id']}/report"
    doc = Document(BytesIO((await client.get(path + ".docx")).content))
    assert doc.paragraphs[1].text.endswith("计分位置 k、其他配置")
    assert (await client.get(path)).json() == old
    assert (await bind(client, a, b))["change_summary"] == "计分位置 k"
    assert (await client.get(path)).json() == old


async def test_trends_common_cut_and_independent_judge_exclusions(client, monkeypatch):
    dataset = await publish(client, [CASE])
    model(monkeypatch, [*OUTPUTS, {"value": 0, "reason": "漏答"}])
    left = await run(client, dataset, [reply("Q1", ["B", "A"])], k=2, judge=True)
    right = await run(
        client, dataset, [reply("Q1", ["B", "C", "A"], generation_context=None)], k=3, judge=True
    )
    trends = (await client.get(ROOT + "/trends?scenario=multi_hop")).json()["items"]
    rounds = [r for r in trends if r["run_id"] in (left, right)]
    assert [r["run_id"] for r in rounds] == [left, right]
    assert rounds[0]["metrics"]["faithfulness"]["mean"] == 0.5
    assert rounds[1]["metrics"]["faithfulness"]["mean"] is None
    assert rounds[1]["metrics"]["faithfulness"]["valid"] == 0
    assert rounds[1]["metrics"]["recall"]["mean"] == 1
    assert rounds[1]["config"]["top_k"] == 3
    snapshot = (await client.get(f"{ROOT}/runs/{right}/config")).json()
    assert snapshot == rounds[1] and "private-test-value" not in str(snapshot)
    report = await bind(client, left, right, factor="top_k")
    assert report["common_k"] == 2 and report["changed_factors"] == ["top_k"]
    assert not report["multi_factor_warning"]
    r, p, f, rel = (report["metrics"][m] for m in ("recall", "precision", "faithfulness", "relevancy"))
    assert (r["baseline"], r["experiment"], r["delta"], r["count"]) == (1, 0.5, -0.5, 1)
    assert p["delta"] == -0.5 and rel["delta"] == -0.5
    assert f["count"] == 0 and f["baseline"] is f["experiment"] is f["delta"] is None
    assert f["exclusions"] == [{"case_id": "Q1", "reasons": {"experiment": "context_missing"}}]
    assert report["trace"][0]["experiment"]["attribution"] == "insufficient_evidence"
    assert r["cases"][0]["attribution"] == p["cases"][0]["attribution"] == "insufficient_evidence"
    assert report["trace"][0]["experiment"]["returned"] == 3
    empty = await bind(client, left, right, scenario="refusal")
    assert not empty["trace"] and "没有共同有效题" in empty["conclusion"]


@pytest.mark.parametrize("short_k,long_k", [(2, 3), (2, 2)])
async def test_retrieval_attribution_follows_common_cut_in_both_directions(client, short_k, long_k):
    dataset = await publish(client, [CASE], dict(CHUNKS, chunk_size=512))
    fixed = {"rerank": False}
    a = await run(client, dataset, [reply("Q1", ["A", "B"], effective_config=fixed)], k=short_k)
    b = await run(client, dataset, [reply("Q1", ["B", "C", "A"], effective_config=fixed)], k=long_k)
    original = (await client.get(f"{BATCHES}/{b}")).json()
    native = "context_lost" if long_k == 3 else "retrieval_miss"
    assert original["cases"][0]["attribution"] == native
    for left, right, drop in ((a, b, True), (b, a, False)):
        report = await bind(client, left, right, factor="top_k")
        assert report["common_k"] == 2
        for metric in ("recall", "precision"):
            row = report["metrics"][metric]["cases"][0]
            assert row["delta"] == (-0.5 if drop else 0.5)
            assert row["attribution"] == ("retrieval_miss" if drop else "context_lost")
            assert row["baseline_attribution"] == ("context_lost" if drop else "retrieval_miss")
        side = "experiment" if drop else "baseline"
        assert report["trace"][0][side]["attribution"] == native
        prefix = f"{ROOT}/{report['experiment_id']}"
        assert (await client.get(prefix + "/report")).json() == report
        drops = (await client.get(prefix + "/regressions")).json()["items"]
        assert [r["attribution"] for r in drops] == (["retrieval_miss"] * 2 if drop else [])
        word = await client.get(prefix + "/report.docx")
        doc = Document(BytesIO(word.content))
        assert doc.tables[0].cell(1, 0).text == "Recall@2"
        assert doc.tables[0].cell(1, 3).text == ("-0.500" if drop else "+0.500")
        assert any(("实验轮漏检" if drop else "基线轮漏检") in p.text for p in doc.paragraphs)
    assert (await client.get(f"{BATCHES}/{b}")).json() == original


async def test_relabel_by_source_and_case_and_warn_multiple_changes(client):
    rows = [dict(CASE, case_id=f"Q{i}", source_anchor=f"doc#p{i}") for i in range(1, 5)]
    old = await publish(client, rows, dict(CHUNKS, chunk_size=512))
    new_rows = [dict(row, index_version="v2", reference_chunk_ids=["X", "Y"]) for row in rows]
    new_rows[1]["source_anchor"] = "other"
    new_rows[2].pop("source_anchor")
    new_rows[3]["question"] = "不同的问题"
    new = await publish(
        client,
        new_rows,
        dict(
            CHUNKS,
            index_version="v2",
            chunk_size=256,
            children=[dict(c, id=k) for c, k in zip(CHUNKS["children"], "XYZ", strict=True)],
        ),
    )
    a = await run(
        client, old, [reply(row["case_id"], ["A"], effective_config={"rerank": False}) for row in rows]
    )
    b = await run(
        client,
        new,
        [
            reply(row["case_id"], ["X", "Y"], index_version="v2", effective_config={"rerank": True})
            for row in new_rows
        ],
    )
    report = await bind(client, a, b, factor="chunk_size")
    assert report["multi_factor_warning"] and report["cross_granularity"]
    assert report["changed_factors"] == ["chunk_size", "rerank"]
    assert "多项变化，无法单独归因" in "".join(report["limits"])
    assert "仅供观察，不可单凭检索升分判定改善" in "".join(report["limits"])
    rec = report["metrics"]["recall"]
    assert rec["count"] == 1 and rec["delta"] == 0.5 and rec["observation_only"]
    assert report["metrics"]["precision"]["observation_only"]
    assert not report["metrics"]["faithfulness"]["observation_only"]
    assert [e["reasons"]["alignment"] for e in rec["exclusions"]] == [
        "anchor_unaligned",
        "anchor_unaligned",
        "case_changed",
    ]
    assert report["improvements"][0]["case_id"] == "Q1"
    assert report["trace"][0]["baseline"]["anchor_ref"] == report["trace"][0]["experiment"]["anchor_ref"]
    assert not report["metrics"]["relevancy"]["observation_only"]


async def test_retest_subset_idempotency_three_verdicts_and_frozen_scores(client):
    ids = ["Q1", "Q2", "Q3", "Q4"]
    version = await publish(client, [dict(CASE, case_id=key) for key in ids])
    a = await run(client, version, [reply(k, ["A", "B"]) for k in ids], k=2)
    b = await run(
        client, version, [reply(k, ["A", "C", "B"]) for k in ids[:3]] + [reply("Q4", ["A", "B"])], k=3
    )
    report = await bind(client, a, b)
    prefix = ROOT + "/" + report["experiment_id"]
    saved = (await client.get(prefix + "/report")).json()
    assert saved == report
    drops = (await client.get(prefix + "/regressions?metric=recall")).json()["items"]
    assert [r["case_id"] for r in drops] == ids[:3]
    assert (await client.get(prefix + "/regressions?metric=faithfulness")).json()["items"] == []
    old_baseline = (await client.get("/runs/" + a)).json()
    old_run = (await client.get("/runs/" + b)).json()
    retry = await client.post(f"/runs/{b}/retry", json={"case_ids": ["Q1"], "operation_id": uuid4().hex})
    assert retry.status_code == 409 and retry.json()["detail"] == "only_final_failures"
    body = {
        "baseline_run_id": a,
        "experiment_run_id": b,
        "experiment_id": report["experiment_id"],
        "metric": "recall",
        "case_ids": ids[:3],
        "operation_id": uuid4().hex,
        "responses": [reply("Q1", ["A", "B"]), reply("Q2", ["C"]), reply("Q3", None)],
    }
    url = ROOT + "/retests"
    assert (await client.post(url, json=dict(body, case_ids=["Q4"]))).status_code == 409
    result = await client.post(url, json=body)
    assert result.status_code == 202, result.text
    run_id = result.json()["run_id"]
    assert run_id not in (a, b)
    assert (await client.post(url, json=body)).json() == result.json()
    assert (await client.post(url, json=dict(body, metric="all"))).status_code == 409
    assert (
        await client.post(
            "/runs", json={"dataset_version_id": version, "operation_id": body["operation_id"]}
        )
    ).status_code == 409
    summary = (await client.get("/runs/" + run_id)).json()
    assert summary["dataset_version_id"] == version and summary["total"] == 3 and summary["k"] == 2
    assert (
        summary["status"] == "completed"
        and summary["retest"]["experiment_id"] == report["experiment_id"]
    )
    detail = (await client.get(f"/runs/{run_id}/cases/Q1")).json()
    assert detail["request"]["top_k"] == 3
    results = (await client.get(url + "/" + run_id)).json()
    assert [r["verdict"] for r in results["items"]] == ["recovered", "still_regressed", "incomparable"]
    assert [r["retest"] for r in results["items"]] == [1, 0, None]
    assert (await client.get("/runs/" + a)).json() == old_baseline
    assert (await client.get("/runs/" + b)).json() == old_run
    assert (await client.get(prefix + "/report")).json() == saved
    # Exact #42 request, with no fixture override. Never copy a baseline answer.
    wire = {
        "baseline_run_id": a,
        "experiment_run_id": b,
        "metric": "all",
        "case_ids": ["Q1", "Q1"],
        "operation_id": uuid4().hex,
    }
    replay = await client.post(url, json=wire)
    replayed = (await client.get("/runs/" + replay.json()["run_id"])).json()
    assert replayed["total"] == 1 and replayed["cases"][0]["scores"]["recall"]["value"] == 0.5
    assert {r["metric"] for r in replayed["retest"]["items"]} == {"recall", "precision"}
    assert (await client.get("/runs/" + a)).json() == old_baseline
    assert (await client.get("/runs/" + b)).json() == old_run
    # Later revisions are visible to new views only.
    await Score.create(
        attempt_id=old_run["cases"][0]["attempt_id"],
        metric="recall",
        revision=2,
        status="failed",
        reason="obsolete",
        value=None,
    )
    assert (await client.get(prefix + "/report")).json() == saved
    assert (await client.get(url + "/" + run_id)).json() == results
    assert (await bind(client, a, b))["metrics"]["recall"]["count"] == 3


async def retest_items(client, report, responses, metric="recall"):
    body = {
        "baseline_run_id": report["baseline"]["run_id"],
        "experiment_run_id": report["experiment"]["run_id"],
        "experiment_id": report["experiment_id"],
        "metric": metric,
        "case_ids": [f["case_id"] for f in responses],
        "operation_id": uuid4().hex,
        "responses": responses,
    }
    result = await client.post(ROOT + "/retests", json=body)
    assert result.status_code == 202, result.text
    run_id = result.json()["run_id"]
    summary = (await client.get(f"/runs/{run_id}")).json()
    assert summary["status"] == "completed"
    items = summary["retest"]["items"]
    assert (await client.get(f"{ROOT}/retests/{run_id}")).json()["items"] == items
    assert (await client.get(f"/runs/{run_id}?recompute=true")).json()["retest"]["items"] == items
    return (await client.get(f"{BATCHES}/{run_id}")).json(), items


async def test_retest_cap_conflict_keeps_measured_score_and_history(client):
    dataset = await publish(client, [CASE], dict(CHUNKS, chunk_size=512))
    ranks = ["C", "A", "B"]

    def fixture(cap):
        return reply("Q1", ranks, effective_config={"top_k": cap, "rerank": False})

    a = await run(client, dataset, [fixture(3)], k=3, top_k=3)
    b = await run(client, dataset, [fixture(1)], k=3, top_k=1)
    report = await bind(client, a, b, factor="top_k")
    paths = [f"/runs/{run_id}/cases/Q1" for run_id in (a, b)]
    history = [(await client.get(path)).json() for path in paths]
    control, [same] = await retest_items(client, report, [fixture(1)])
    assert not control["config"]["conflicts"]
    assert (same["retest"], same["verdict"]) == (0, "still_regressed")
    batch, [changed] = await retest_items(client, report, [fixture(3)])
    assert batch["config"]["conflicts"] == ["top_k"]
    assert batch["cases"][0]["scores"]["recall"]["value"] == 1
    assert (changed["baseline"], changed["experiment"], changed["retest"]) == (1, 0, 1)
    assert changed["verdict"] == "incomparable"
    assert changed["conflicts"] == ["top_k"] and changed["reason"] == "configuration_conflict"
    assert [(await client.get(path)).json() for path in paths] == history
    assert (await client.get(f"{ROOT}/{report['experiment_id']}/report")).json() == report


async def test_retest_conflicts_are_per_case_and_apply_to_each_metric(client):
    keys = ["Q1", "Q2", "Q3", "Q4"]
    dataset = await publish(client, [dict(CASE, case_id=k) for k in keys])
    a = await run(client, dataset, [reply(k, ["A", "B"]) for k in keys])
    b = await run(
        client,
        dataset,
        [reply(k, ["C"], effective_config={"top_k": 3 if k == "Q4" else 2}) for k in keys],
        top_k=2,
    )
    report = await bind(client, a, b, factor="top_k")
    batch, items = await retest_items(
        client,
        report,
        [
            reply("Q1", ["A", "B"], effective_config={"top_k": 3}),
            reply("Q2", ["A", "B"]),
            reply("Q3", ["C"], effective_config={"top_k": 2}),
            reply("Q4", ["A", "B"]),
        ],
        metric="all",
    )
    assert batch["config"]["conflicts"] == ["top_k"]
    assert len(items) == 8
    for metric in ("recall", "precision"):
        rows = [row for row in items if row["metric"] == metric]
        assert [r["verdict"] for r in rows] == [
            "incomparable",
            "recovered",
            "still_regressed",
            "incomparable",
        ]
        assert [r["conflicts"] for r in rows] == [["top_k"], [], [], ["top_k"]]


async def test_export_safe_projection_and_word_table(client):
    leak = "sk-private-test-token"
    raw = "Authorization: Bearer " + leak + " ssh user@private-host /raw-log"
    rows = [
        dict(CASE, case_id=k, question=raw, source_anchor=raw, index_version=leak) for k in ("Q1", leak)
    ]
    version = await publish(client, rows, dict(CHUNKS, index_version=leak, source=raw))

    def sample(key, ranks):
        return reply(
            key,
            ranks,
            index_version=leak,
            ranking_stage=leak,
            answer=raw,
            generation_context=[raw],
            effective_config={"service_version": leak},
        )

    a = await run(client, version, [sample("Q1", ["A", "B"]), sample(leak, [])], ranking_stage=leak)
    b = await run(client, version, [sample("Q1", ["A"]), sample(leak, ["B"])], ranking_stage=leak)
    detail = (await client.get(f"/runs/{a}/cases/Q1")).json()
    note = "qa-private-review-note"
    opinion = {**detail["score_refs"]["recall"], "conclusion": "同意", "note": note}
    assert (await client.post("/reviews", json=opinion)).status_code == 201
    report = await bind(client, a, b)
    assert report["improvements"] and report["regressions"]
    assert leak not in (await client.get(ROOT + "/trends")).text
    assert leak not in (await client.get(f"{ROOT}/runs/{a}/config")).text
    url = ROOT + "/" + report["experiment_id"] + "/report.docx"
    result = await client.get(url)
    assert result.status_code == 200 and "wordprocessingml" in result.headers["content-type"]
    assert result.headers["content-disposition"].endswith('.docx"')
    with ZipFile(BytesIO(result.content)) as archive:
        data = b"".join(archive.read(name) for name in archive.namelist())
        for token in (leak, note, "Authorization", "Bearer", "ssh user", "private-host", "raw-log"):
            assert token.encode() not in data and token not in json.dumps(report)
    doc = Document(BytesIO(result.content))
    text = "\n".join(p.text for p in doc.paragraphs)
    assert all(s in text for s in (a, b, version, report["conclusion"], "漏检", "裁判未运行", "离线"))
    assert all(limit in text for limit in report["limits"])
    assert [c.text for c in doc.tables[0].rows[1].cells] == [
        "Recall@3",
        "0.500",
        "0.500",
        "0.000",
        "2",
        "0",
    ]
    assert [c.text for c in doc.tables[0].rows[3].cells] == ["Faithfulness", "—", "—", "—", "0", "2"]


@pytest.mark.parametrize(
    "experiment_cap,retest_config,expected,reason,conflicts",
    [
        (2, None, "incomparable", "configuration_conflict", ["top_k"]),
        (4, {"top_k": 2}, "incomparable", "configuration_conflict", ["top_k"]),
        (4, None, "incomparable", "unconfirmed_top_k", []),
        (4, {"top_k": 4, "rerank": True}, "incomparable", "configuration_conflict", ["rerank"]),
        (
            4,
            {"top_k": 4, "service_version": "new"},
            "incomparable",
            "configuration_conflict",
            ["service_version"],
        ),
        (4, {"top_k": 4, "rerank": False, "service_version": "internal"}, "recovered", None, []),
    ],
)
async def test_live_protocol_snapshot_and_retest(
    client, monkeypatch, tmp_path, experiment_cap, retest_config, expected, reason, conflicts
):
    source = export()
    snapshot = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    path = tmp_path / "reviewed.json"
    path.write_text(json.dumps(dict(snapshot, chunk_size=256, index_version="frozen")), encoding="utf-8")
    monkeypatch.setenv("KNOWLEDGE_SNAPSHOT_FILE", str(path))
    case = real_case(source)
    version = await publish(client, [case], source)
    seen = []

    def handle(request):
        payload = json.loads(request.content)
        assert payload == {"question": case["question"], "top_k": 4, "kb": "it"}
        seen.append(request.headers["X-Request-ID"])
        receipt = qa_reply(case["reference_chunk_ids"][0])
        if len(seen) == 2:
            receipt.update(
                index_version="frozen",
                retrieved_chunk_ids=[],
                effective_config={
                    "top_k": experiment_cap,
                    "rerank": False,
                    "service_version": "internal",
                },
            )
        if len(seen) == 3:
            receipt.update(effective_config=retest_config)
        return httpx.Response(200, json=receipt)

    outbound(monkeypatch, handle)
    a, b = [await run(client, version, None, adapter="qa", top_k=4) for _ in range(2)]
    batch = (await client.get(BATCHES + "/" + a)).json()
    assert batch["config"]["top_k"] is batch["config"]["rerank"] is None
    assert batch["config"]["chunk_size"] == 256
    assert batch["cases"][0]["attribution"] == "insufficient_evidence"
    report = await bind(client, a, b)
    cfg = report["experiment"]["config"]
    assert cfg["top_k"] == experiment_cap and cfg["rerank"] is False
    assert cfg["conflicts"] == (["top_k"] if experiment_cap != 4 else [])
    assert "离线嵌入" in "".join(report["limits"])
    body = {
        "baseline_run_id": a,
        "experiment_run_id": b,
        "metric": "recall",
        "operation_id": uuid4().hex,
    }
    assert (await client.post(ROOT + "/retests", json=dict(body, responses=[]))).status_code == 422
    linked = (await client.post(ROOT + "/retests", json=body)).json()
    result = (await client.get(ROOT + "/retests/" + linked["run_id"])).json()
    [row] = result["items"]
    assert len(set(seen)) == 3 and row["retest"] == row["baseline"] == 0.5
    assert (row["verdict"], row["reason"], row["conflicts"]) == (expected, reason, conflicts)
    assert "internal" not in str(result)


@pytest.mark.parametrize("cap,verdict", [(3, "recovered"), (4, "incomparable")])
async def test_retest_uses_verified_receipt_after_pending_check(client, monkeypatch, cap, verdict):
    source = export()
    case = real_case(source)
    key = case["reference_chunk_ids"][0]
    dataset = await publish(client, [case], source)
    calls = []

    def handle(request):
        calls.append(request.headers["X-Request-ID"])
        if len(calls) == 3:
            raise httpx.ReadTimeout("pending")
        receipt = qa_reply(key, effective_config={"top_k": 3})
        if len(calls) == 2:
            receipt["retrieved_chunk_ids"] = []
        return httpx.Response(200, json=receipt)

    outbound(monkeypatch, handle)
    a, b = [await run(client, dataset, None, adapter="qa") for _ in range(2)]
    body = {
        "baseline_run_id": a,
        "experiment_run_id": b,
        "metric": "recall",
        "operation_id": uuid4().hex,
    }
    created = await client.post(ROOT + "/retests", json=body)
    path = "/runs/" + created.json()["run_id"]
    pending = (await client.get(path)).json()
    [item] = pending["retest"]["items"]
    assert pending["pending_check"] == 1 and item["verdict"] == "incomparable"
    assert item["retest"] is None and item["reason"] == "missing_receipt"
    resolution = {
        "request_id": calls[-1],
        "decision": "processed",
        "evidence_ref": "receipt-1",
        "receipt": qa_reply(key, effective_config={"top_k": cap}),
    }
    assert (await client.post(path + "/cases/Q1/resolve", json=resolution)).status_code == 200
    [resolved] = (await client.get(path)).json()["retest"]["items"]
    assert len(calls) == 3 and resolved["retest"] == 0.5
    assert resolved["verdict"] == verdict
    assert resolved["conflicts"] == (["top_k"] if cap != 3 else [])


async def test_rerank_uses_confirmed_common_stage_and_consistent_receipts(client, monkeypatch):
    chunks = export()
    case = real_case(chunks)
    key = case["reference_chunk_ids"][0]
    version = await publish(client, [case, dict(case, case_id="Q2", question="另一个问题")], chunks)
    state = {"stage": "final", "rerank": True, "mixed": False}

    def handle(request):
        query = json.loads(request.content)
        assert set(query) == {"question", "kb", "top_k"}
        rerank = state["rerank"] or (state["mixed"] and query["question"] == "另一个问题")
        return httpx.Response(
            200,
            json=qa_reply(
                key,
                ranking_stage=state["stage"],
                index_version="frozen",
                effective_config={"top_k": 3, "rerank": rerank, "service_version": "v1"},
            ),
        )

    outbound(monkeypatch, handle)

    async def launch_final():
        return await run(client, version, None, adapter="qa", ranking_stage="final")

    a = await launch_final()
    state["rerank"] = False
    b = await launch_final()
    report = await bind(client, a, b, factor="rerank")
    assert not report["multi_factor_warning"] and report["changed_factors"] == ["rerank"]
    state["mixed"] = True
    mixed = await launch_final()
    cfg = (await client.get(f"{ROOT}/runs/{mixed}/config")).json()["config"]
    assert cfg["rerank"] is None and cfg["conflicts"] == ["rerank"]
    state["stage"] = None
    absent = await launch_final()
    assert (await client.get("/runs/" + absent)).json()["failed"] == 2


async def test_unknown_and_mismatched_pairs_and_pending_run(client):
    from backend.runner.service import StartRun, start

    dataset = await publish(client, [CASE])
    pending, _ = await start(StartRun(dataset_version_id=dataset))
    a = await run(client, dataset, [reply("Q1", ["A", "B"])])
    b = await run(client, dataset, [reply("Q1", [])])
    pair = {"baseline_run_id": a, "experiment_run_id": b}
    for other, status in [(a, 422), ("missing", 404), (pending.id, 409)]:
        response = await client.post(ROOT, json=dict(pair, experiment_run_id=other))
        assert response.status_code == status
    rejected = await client.post(ROOT, json=dict(pair, rerank=True))
    assert rejected.status_code == 422
    report = await bind(client, a, b)
    bad = dict(
        pair, experiment_id=report["experiment_id"], experiment_run_id=a, operation_id=uuid4().hex
    )
    assert (await client.post(ROOT + "/retests", json=bad)).status_code == 409
    assert (await client.get(f"{ROOT}/retests/{a}")).status_code == 404
    assert (await client.get(f"{ROOT}/missing/report.docx")).status_code == 404


@pytest.mark.parametrize(
    "setting, new_value, field",
    [
        ("QA_TIMEOUT", "60", "timeout"),
        ("RUN_CONCURRENCY", "1", "concurrency"),
        ("QA_RETRIES", "0", "retries"),
        ("QA_IDEMPOTENT", "true", "idempotent"),
    ],
)
async def test_rerank_and_policy_changes_warn_in_json_and_word(
    client, monkeypatch, setting, new_value, field
):
    dataset = await publish(client, [CASE], dict(CHUNKS, chunk_size=512))

    async def with_rerank(enabled):
        fixture = reply("Q1", ["B"], effective_config={"rerank": enabled})
        return await run(client, dataset, [fixture], top_k=3, k=3)

    base = await with_rerank(False)
    only = await bind(client, base, await with_rerank(True), factor="rerank")
    assert only["changed_factors"] == ["rerank"]
    assert not only["multi_factor_warning"] and not only["other_changes"] and not only["warnings"]

    monkeypatch.setenv(setting, new_value)
    mixed = await bind(client, base, await with_rerank(True), factor="rerank")
    assert mixed["other_changes"] == [f"policy.{field}"]
    assert mixed["multi_factor_warning"]
    assert "多项变化，无法单独归因。" in mixed["warnings"]
    word = await client.get(f"{ROOT}/{mixed['experiment_id']}/report.docx")
    text = "\n".join(p.text for p in Document(BytesIO(word.content)).paragraphs)
    assert "多项变化，无法单独归因。" in text and mixed["conclusion"] in text
    if field == "timeout":
        assert "问答超时（秒） 30 → 60" in text
        assert "问答超时（秒） 30 → 60" in "".join(mixed["warnings"])


@pytest.mark.parametrize(
    "top_k, k, ranks, returned, recall, precision",
    [
        (1, 3, ["C", "A", "B"], ["C"], 0, 0),
        (1, 3, [], [], 0, 0),
        (2, 3, ["A"], ["A"], 0.5, 1 / 3),
        (2, 3, ["A", "B"], ["A", "B"], 1, 2 / 3),
        (2, 3, ["B", "B", "A"], ["B", "B"], 0.5, 1 / 3),
        (3, 1, ["C", "A", "B"], ["C", "A", "B"], 0, 0),
    ],
)
async def test_mock_top_k_bounds_replay_before_scoring(
    client, top_k, k, ranks, returned, recall, precision
):
    dataset = await publish(client, [CASE])
    a = await run(client, dataset, [reply("Q1", ["A", "B"])], k=3)
    b = await run(client, dataset, [reply("Q1", ranks)], top_k=top_k, k=k)
    detail = (await client.get(f"/runs/{b}/cases/Q1")).json()
    assert detail["response"]["ranked_chunk_ids"] == returned
    assert detail["request"]["top_k"] == top_k and detail["k"] == k
    for suffix in ("", "?recompute=true"):
        summary = (await client.get(f"/runs/{b}{suffix}")).json()
        assert summary["metrics"]["recall"]["mean"] == recall
        assert summary["metrics"]["precision"]["mean"] == precision
    batch = (await client.get(f"{BATCHES}/{b}")).json()
    assert batch["config"]["top_k"] == top_k and not batch["config"]["conflicts"]
    assert batch["cases"][0]["response"]["ranked_chunk_ids"] == returned
    report = await bind(client, a, b)
    assert report["trace"][0]["experiment"]["returned"] == len(returned)
    assert report["metrics"]["recall"]["experiment"] == recall


async def test_mock_top_k_receipt_conflicts_and_frozen_history(client, monkeypatch):
    dataset = await publish(client, [CASE])
    ranks = ["C", "A", "B"]
    # Reproduce a pre-fix run with a stored ranking longer than the request.
    with monkeypatch.context() as old:
        old.setattr(mock, "reply", lambda query, fixture: fixture.model_dump(exclude_unset=True))
        previous = await run(client, dataset, [reply("Q1", ranks)], top_k=1, k=3)
    declared = reply("Q1", ranks, effective_config={"top_k": 2})
    current = await run(client, dataset, [declared], top_k=3, k=3)
    report = await bind(client, previous, current)
    for side, requested, limit in (("baseline", 1, 1), ("experiment", 3, 2)):
        cfg = report[side]["config"]
        assert (cfg["requested_top_k"], cfg["top_k"]) == (requested, limit)
        assert cfg["conflicts"] == ["top_k"]
    assert "无法核实单因素变化" in "".join(report["warnings"])
    recall = report["metrics"]["recall"]
    assert (recall["baseline"], recall["experiment"]) == (1, 0.5)
    assert report["trace"][0]["baseline"]["returned"] == 3
    assert report["trace"][0]["experiment"]["returned"] == 2


async def test_cross_version_single_hop_alias_in_both_directions(client):
    async def version(scenario, **changes):
        row = dict(CASE, source_anchor="doc#p1", scenario=scenario, reference_chunk_ids=["B"])
        dataset = await publish(client, [{**row, **changes}])
        return await run(client, dataset, [reply("Q1", ["B"])])

    old = await version("single_hop")
    new = await version("direct")
    for a, b in ((old, new), (new, old)):
        report = await bind(client, a, b, scenario="direct")
        metric = report["metrics"]["recall"]
        assert (metric["count"], metric["baseline"], metric["experiment"], metric["delta"]) == (
            1,
            1,
            1,
            0,
        )
        assert not metric["exclusions"]
    assert (await client.get(f"/runs/{old}/cases/Q1")).json()["scenario"] == "single_hop"
    batch = (await client.get(f"{BATCHES}/{old}")).json()
    assert batch["cases"][0]["scenario"] == "direct"
    assert batch["cases"][0]["case"]["scenario"] == "direct"
    for changed in (
        await version("direct", question="另一个问题"),
        await version("multi_hop", reference_chunk_ids=["A", "B"]),
    ):
        report = await bind(client, old, changed)
        assert report["metrics"]["recall"]["exclusions"] == [
            {"case_id": "Q1", "reasons": {"alignment": "case_changed"}}
        ]


async def test_retest_case_ids_resolve_once_or_reject_the_whole_request(client):
    original, collision = "custom-case", "ref-50d68acfacae4cce"
    keys = [original, collision, "Q2", "other"]
    version = await publish(client, [dict(CASE, case_id=key) for key in keys])
    a = await run(client, version, [reply(key, ["A", "B"]) for key in keys])
    b = await run(client, version, [reply(key, ["C"]) for key in keys])
    report = await bind(client, a, b)
    aliases = [row["case_id"] for row in report["metrics"]["recall"]["cases"]]
    assert aliases[0] == collision and aliases[1] != collision

    async def select(ids, operation):
        return await client.post(
            ROOT + "/retests",
            json={
                "baseline_run_id": a,
                "experiment_run_id": b,
                "metric": "recall",
                "case_ids": ids,
                "operation_id": operation,
            },
        )

    for ids in ([collision], ["Q2", collision]):
        operation = uuid4().hex
        rejected = await select(ids, operation)
        assert rejected.status_code == 409 and rejected.json()["detail"] == "ambiguous_case_id"
        assert not await Run.filter(operation_id=operation).exists()

    for ids, expected in [
        ([original], [original]),
        ([aliases[1]], [collision]),
        ([aliases[3]], ["other"]),
        (["Q2", "other", aliases[3], "Q2"], ["Q2", "other"]),
        (None, keys),
    ]:
        accepted = await select(ids, uuid4().hex)
        assert accepted.status_code == 202
        result = (await client.get("/runs/" + accepted.json()["run_id"])).json()
        assert [row["case_id"] for row in result["cases"]] == expected
        assert len(result["retest"]["items"]) == len(expected)
