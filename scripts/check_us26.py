"""Reproduce US26 on an isolated SQLite database. No live QA or paid judge."""

import asyncio
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx

from backend.adapters import mock
from backend.storage.migrate import migrate


def samples():
    """Deliberately repeat synthetic examples to check denominators, not online quality."""
    case, chunks = mock.example_inputs()
    fixture = mock.default_response().model_dump(exclude_unset=True)
    rows, responses, labels = [], [], {}
    for i in range(1, 51):
        key = f"U{i:02d}"
        row = dict(case, case_id=key)
        response = dict(fixture, case_id=key, request_id=f"mock-{key}", citations=[])
        label = {"evidence_ref": f"example-{key}"}
        if i <= 40:
            response.update(
                answer=case["ground_truth"],
                ranked_chunk_ids=["A", "B"],
                generation_context=[c["text"] for c in chunks["children"][:2]],
            )
            if i <= 3:
                ids = ["A", "A", "B"] if i == 1 else ["A", "B"] if i == 2 else ["invalid"]
                response["citations"] = ids
                label["pairs"] = [
                    {
                        "claim_id": "period" if c == "B" else "class",
                        "chunk_id": c,
                        "supported": c != "invalid",
                    }
                    for c in ids
                ]
            if i == 1:
                response["latency_ms"] = 2000
                response["stream_events"] = [
                    {"kind": "handshake", "elapsed_ms": 20},
                    {"kind": "heartbeat", "elapsed_ms": 150, "text": "ping"},
                    {"kind": "body", "elapsed_ms": 300, "text": " "},
                    {"kind": "body", "elapsed_ms": 850, "text": response["answer"]},
                    {"kind": "end", "elapsed_ms": 2000},
                ]
            if i <= 38:
                if i == 37:
                    response["answer"] = "每 90 天维护一次。"
                if i == 38:
                    response["answer"] += "但也可能是乙类。"
                label["answer"] = {"all_points_correct": i != 37, "conflict": i == 38}
            else:
                response.update(status="refused", answer="材料不足。")
        else:
            row.update(
                scenario="refusal",
                question="采购价格是多少？",
                ground_truth="资料不足。",
                reference_chunk_ids=[],
            )
            response.update(
                status="refused",
                answer="材料未列出采购价格。",
                ranked_chunk_ids=[],
                generation_context=[],
            )
            if i == 50:
                response["answer"] += "估计是 800 元。"
            label["refusal"] = {"explicit_insufficiency": True, "fabricated": i == 50}
        rows.append(row)
        responses.append(response)
        if "answer" in label or "refusal" in label:
            labels[key] = label
    return rows, responses, labels


async def exercise(client: httpx.AsyncClient) -> tuple[str, dict]:
    rows, responses, labels = samples()
    imported = (await client.post("/datasets/import", json=rows)).raise_for_status().json()
    assert imported["valid"] == 50 and not imported["errors"]
    path = f"/datasets/{imported['draft_id']}/publish"
    published = (
        (await client.post(path, json={"confirm_multi_hop": True})).raise_for_status().json()
    )
    data = {"dataset_version_id": published["dataset_version_id"], "responses": responses}
    run = (await client.post("/runs", json=data)).raise_for_status().json()["run_id"]
    path = f"/runs/{run}"
    async with asyncio.timeout(30):
        while True:
            before = (await client.get(path)).raise_for_status().json()
            if before["status"] == "completed":
                break
            await asyncio.sleep(0.1)
    assert before["succeeded"] == 50
    reviews = [
        {
            "case_id": r["case_id"],
            "attempt_id": r["attempt_id"],
            "revision": 0,
            **labels[r["case_id"]],
        }
        for r in before["cases"]
        if r["case_id"] in labels
    ]
    submitted = await client.post(path + "/business-reviews", json=reviews)
    assert submitted.raise_for_status().json()["recorded"] == 48
    after = (await client.get(path)).raise_for_status().json()
    assert before["metrics"] == after["metrics"]
    stats = after["business_metrics"]
    for endpoint in (path + "?recompute=true", f"/api/v1/evaluation/batches/{run}"):
        assert (await client.get(endpoint)).raise_for_status().json()["business_metrics"] == stats
    assert stats["first_response_ms"] == {"valid": 1, "missing": 49, "p50": 850, "p95": 850}
    assert stats["latency_ms"] == {"valid": 1, "missing": 49, "p50": 2000, "p95": 2000}
    for name, hits, total in (
        ("answer_accuracy", 36, 40),
        ("citation_accuracy", 4, 5),
        ("refusal_accuracy", 9, 10),
        ("false_refusal_rate", 2, 40),
    ):
        metric = stats[name]
        assert (metric["numerator"], metric["denominator"], metric["valid"]) == (hits, total, total)
        assert metric["value"] == hits / total
    assert stats["citation_accuracy"]["invalid"] == 1
    assert stats["citation_accuracy"]["missing_citations"] == 35
    return path, stats


async def main():
    os.environ["PYTHON_DOTENV_DISABLED"] = "1"
    with TemporaryDirectory(prefix="us26-") as directory:
        url = f"sqlite://{Path(directory).as_posix()}/us26.sqlite3"
        os.environ["DATABASE_URL"] = url
        from backend.main import create_app

        await migrate(url)
        app = create_app(url)
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as client,
        ):
            _, stats = await exercise(client)
            print(json.dumps(stats, indent=2))
            print("PASS US26 synthetic replay | no live service")


if __name__ == "__main__":
    asyncio.run(main())
