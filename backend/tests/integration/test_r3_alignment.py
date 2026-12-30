"""Formal PO inputs and synthetic rankings, without calling an upstream service."""

from copy import deepcopy
from io import StringIO

import pytest

from backend.tests.integration.test_r2_api import client as r2_client
from backend.tests.integration.test_r3_api import bind, reply, run
from scripts.check_t7_1 import ANNOTATIONS, load, source_anchor, verified_import
from scripts.r3_local_chunks import SIZES, local_import, locate, write_mapping

client = r2_client
MAPS = ANNOTATIONS.parents[1] / "delivery/r3-55"


def test_original_positions_are_independent_of_chunk_ids_and_order():
    dataset = load(ANNOTATIONS)
    sources = dataset["sources"]
    case = next(row for row in dataset["cases"] if row["case_id"] == "QG-024")
    case["source_refs"].reverse()
    ref = case["source_refs"][0]
    ref["chunk_ids"] = ["different"]
    assert source_anchor(case, sources) == case["source_anchor"]
    ref["locator"] = "另一行"
    assert source_anchor(case, sources) != case["source_anchor"]
    with pytest.raises(ValueError, match="missing_or_ambiguous_evidence"):
        locate(verified_import().chunks.rows, ref, "不存在的验收条款")


async def publish_all(client, body):
    result = await client.post("/datasets/import", json=body.model_dump(exclude_unset=True))
    assert result.status_code == 200
    draft = result.json()
    assert draft["valid"] == draft["total"] == 50
    assert not draft["errors"] and not draft["requires_review"]
    result = await client.post(f"/datasets/{draft['draft_id']}/publish", json={})
    assert result.status_code == 200
    version = result.json()
    assert version["count"] == 50 and not version["excluded_rows"]
    return version["dataset_version_id"]


async def replay(client, version, body, top):
    fixtures = [
        reply(
            q["case_id"],
            q["reference_chunk_ids"],
            index_version=q["index_version"],
            citations=[],
            generation_context=None,
            answer="合成回放",
            effective_config={"top_k": top, "rerank": False},
        )
        for q in body.cases
        if q["scenario"] != "coreference"
    ]
    return await run(client, version, fixtures, top_k=top, k=3)


def check_union(report, count, union=50, grain=False):
    assert report["cross_granularity"] is grain
    assert len(report["trace"]) == union
    expected = {r["case_id"] for r in report["trace"]}
    for name, metric in report["metrics"].items():
        retrieval = name in ("recall", "precision")
        assert metric["observation_only"] is (grain and retrieval)
        assert metric["count"] == len(metric["cases"]) == (count if retrieval else 0)
        assert metric["count"] + len(metric["exclusions"]) == union
        assert {r["case_id"] for r in metric["cases"] + metric["exclusions"]} == expected
        if not retrieval:
            assert metric["baseline"] is metric["experiment"] is metric["delta"] is None


@pytest.mark.asyncio
async def test_formal_republication_and_strict_one_case_exclusion(client):
    body = verified_import()
    assert all(q["source_anchor"] for q in body.cases)
    assert all(not q["reference_chunk_ids"] for q in body.cases if q["scenario"] == "refusal")
    first, second = [await publish_all(client, body) for _ in range(2)]
    assert first != second
    a = await replay(client, first, body, 3)
    for version in (first, second):
        b = await replay(client, version, body, 5)
        report = await bind(client, a, b, factor="top_k")
        assert report["requires_anchor"] is (first != version)
        assert report["baseline"]["config"]["chunk_size"] is None
        assert report["changed_factors"] == ["top_k"] and not report["multi_factor_warning"]
        check_union(report, 32)
        for metric in ("recall", "precision"):
            excluded = report["metrics"][metric]["exclusions"]
            reasons = [item["reasons"] for item in excluded]
            for reason, n in [("multi_turn_unsupported", 8), ("expected_no_evidence", 10)]:
                assert reasons.count({"baseline": reason, "experiment": reason}) == n
    check_union(await bind(client, a, b, scenario="multi_hop"), 12, union=12)
    for replacement in (None, body.cases[1]["source_anchor"]):
        altered = deepcopy(body)
        if replacement is None:
            del altered.cases[0]["source_anchor"]
        else:
            altered.cases[0]["source_anchor"] = replacement
        version = await publish_all(client, altered)
        result = await bind(client, a, await replay(client, version, altered, 5))
        check_union(result, 31)
        for metric in result["metrics"].values():
            unaligned = [
                x["case_id"]
                for x in metric["exclusions"]
                if x["reasons"].get("alignment") == "anchor_unaligned"
            ]
            assert unaligned == ["QG-001"]


@pytest.mark.asyncio
async def test_local_granularity_relabels_all_evidence_before_comparison(client):
    archive = verified_import()
    runs, seen = [], set(archive.chunks.locations())
    for size in SIZES:
        body, mapping = local_import(archive, size)
        stream = StringIO()
        write_mapping(stream, mapping)
        assert stream.getvalue() == (MAPS / f"map-{size}.csv").read_text(encoding="utf-8")
        assert sum(bool(row[1]) for row in mapping) == 61
        children = {c.id: c.text for c in body.chunks.children}
        assert not seen.intersection(children)
        seen.update(children)
        assert max(map(len, children.values())) == size
        # The reviewed cases include joins across two windows and shared overlaps.
        counts = {q["case_id"]: len(q["reference_chunk_ids"]) for q in body.cases}
        reviewed = ["QG-011", "QG-014", "QG-024", "QG-030", "QG-031"]
        assert [counts[q] for q in reviewed] == {160: [2, 2, 3, 3, 3], 96: [1, 2, 3, 4, 3]}[size]
        for row, original in zip(body.cases, archive.cases, strict=True):
            assert row["source_anchor"] == original["source_anchor"]
            assert set(row["reference_chunk_ids"]) <= children.keys()
        version = await publish_all(client, body)
        runs.append(await replay(client, version, body, 3))
    report = await bind(client, *runs, factor="chunk_size")
    check_union(report, 32, grain=True)
    assert report["requires_anchor"] and report["changed_factors"] == ["chunk_size"]
    assert [report[k]["config"]["chunk_size"] for k in ("baseline", "experiment")] == list(SIZES)
    assert report["baseline"]["index_version"] != report["experiment"]["index_version"]
    assert "跨粒度检索值仅供观察" in "".join(report["limits"])
