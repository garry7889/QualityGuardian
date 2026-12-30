"""Run the R1–R3 HTTP suites on a disposable loopback server with synthetic upstreams."""

import asyncio
import json
import os
import socket
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
import pytest
import uvicorn

from backend.storage.migrate import migrate
from backend.storage.models import Score

FRONTEND = Path(__file__).resolve().parents[1]
HOST, PORT = "127.0.0.1", 18011  # All three suites check this exact origin.


async def seed(client, patch):
    from backend.tests.integration.test_r1_api import launch, publish
    from backend.tests.integration.test_r2_api import (
        CASE,
        FACTS,
        OUTPUTS,
        REPLY,
        export,
        model,
        outbound,
        qa_reply,
        real_case,
    )

    # One worker consumes the scripted judge replies in row order, including real RAGAS steps.
    cases, responses, outputs = [], [], []

    def add(key, scenario, ranking, steps, **reply):
        case = dict(CASE, case_id=key, scenario=scenario)
        if scenario in ("direct", "single_hop"):
            case["reference_chunk_ids"] = ["B"]
        if scenario == "refusal":
            case.update(question="额定功率？", ground_truth="资料不足", reference_chunk_ids=[])
        cases.append(case)
        responses.append(dict(REPLY, case_id=key, request_id=key, ranked_chunk_ids=ranking, **reply))
        outputs.extend(steps)

    full = {"value": 1, "reason": "完整回应"}
    half = dict(OUTPUTS[1], facts=[dict(FACTS[0], context_index=1), FACTS[1]])
    add(
        "M1",
        "multi_hop",
        ["B", "C"],
        [OUTPUTS[0], half, *OUTPUTS[2:]],
        generation_context=["乙类设备每 30 天维护一次。", "甲类设备每\n  90\t天维护一次。"],
        answer="每 90 天维护一次，免检。",
    )
    add(
        "Z0",
        "direct",
        [],
        [{"value": 0, "reason": "偏题"}, {"facts": FACTS[:1], "reason": "有据"}, *OUTPUTS[2:]],
    )
    add("T1", "direct", ["A", "B"], [full, OUTPUTS[1], 502])
    add("N1", "single_hop", None, [full, {"facts": [], "reason": "无事实"}, {"statements": []}])
    add("J1", "direct", ["A", "B"], [full, 502, *OUTPUTS[2:]])
    add("R1", "refusal", [], [full], generation_context=None, status="refused", answer="资料不足")
    add(
        "R0",
        "refusal",
        [],
        [{"value": 0, "reason": "编造功率"}],
        generation_context=None,
        answer="100 W",
    )
    cases.append(dict(CASE, case_id="X1", scenario="direct"))  # No fixture: execution failure
    cases.append(dict(CASE, case_id="C1", scenario="coreference", history=["上一轮"]))
    with pytest.MonkeyPatch.context() as judge:
        calls = model(judge, outputs)
        dataset = await publish(client, cases)
        board = await launch(client, dataset, judge=True, k=2, responses=responses)
        assert len(calls) == len(outputs)

    chunks = export()
    template = real_case(chunks)
    questions = [dict(template, case_id=q, question=q) for q in ("WAIT", "KEEP")]
    questions.append(dict(template, case_id="SKIP", scenario="coreference", history=["上一轮"]))
    sent = Counter()

    def answer(request):
        assert str(request.url) == "https://qa.invalid/api/v1/qa/answer"
        question = json.loads(request.content)["question"]
        sent[question] += 1
        if question == "WAIT" and sent[question] == 1:
            raise httpx.ReadTimeout("unknown delivery")
        receipt = qa_reply(template["reference_chunk_ids"][0], decision="ANSWER", answer="合成回答")
        return httpx.Response(200, json=receipt)

    outbound(patch, answer)
    pending = await launch(client, await publish(client, questions, chunks), adapter="qa")
    return board, pending, sent


async def run(url, sock, results: Path):
    # Import the application only after disabling .env and selecting the disposable database.
    from backend.main import create_app
    from backend.tests.integration.test_r1_api import session
    from scripts.check_us26 import exercise

    await migrate(url)
    with pytest.MonkeyPatch.context() as patch:
        async with session(url) as client:
            us26, _ = await exercise(client)
            board, pending, sent = await seed(client, patch)
            detail = (await client.get(board + "/cases/M1")).json()
            ref = detail["score_refs"]["faithfulness"]

        app = create_app(url)

        @app.post("/__qa/advance-revision")
        async def advance_revision():
            # Test app only. Simulate a concurrent scorer while the page still holds v1.
            old = await Score.get(id=ref["score_id"])
            new = await Score.create(
                attempt_id=old.attempt_id,
                metric=old.metric,
                revision=2,
                status=old.status,
                value=old.value,
            )
            return {"score_id": new.id, "revision": new.revision}

        server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
        task = asyncio.create_task(server.serve(sockets=[sock]))
        try:
            async with asyncio.timeout(15):
                while not server.started:
                    if task.done():
                        await task
                        raise RuntimeError("QA server stopped during startup")
                    await asyncio.sleep(0.02)
            process = await asyncio.create_subprocess_exec(
                "node",
                "node_modules/vitest/vitest.mjs",
                "run",
                "qa/r1-http.spec.js",
                "qa/r2-http.spec.js",
                "qa/r3-http.spec.js",
                "--no-file-parallelism",
                "--reporter=verbose",
                "--reporter=json",
                f"--outputFile.json={results}",
                cwd=FRONTEND,
                env=dict(
                    os.environ,
                    VITE_DATA_SOURCE="http",
                    VITE_API_BASE_URL=f"http://{HOST}:{PORT}",
                    QA_R1_HTTP="1",
                    QA_R2_BOARD=board,
                    QA_R2_PENDING=pending,
                    QA_US26=us26,
                    QA_R3_HTTP="1",  # Each R3 test publishes its own runs.
                ),
            )
            if code := await process.wait():
                raise SystemExit(code)
            # Vitest exits successfully even if an HTTP suite was silently skipped.
            report = json.loads(results.read_text(encoding="utf-8"))
            total, passed = report["numTotalTests"], report["numPassedTests"]
            if passed != total or total < 24:
                raise RuntimeError(f"HTTP checks incomplete: {passed}/{total} passed, expected at least 24")
            assert sent == {"WAIT": 2, "KEEP": 1}, sent
        finally:
            server.should_exit = True
            await task


if __name__ == "__main__":
    with TemporaryDirectory(prefix="qg-http-") as tmp, socket.socket() as sock:
        sock.bind((HOST, PORT))  # Fail before sending requests if another service owns the port.
        url = f"sqlite://{Path(tmp).as_posix()}/qa.sqlite3"
        os.environ.update(
            PYTHON_DOTENV_DISABLED="1",
            DATABASE_URL=url,
            RUN_CONCURRENCY="1",
            QA_BASE_URL="https://qa.invalid",
            QA_API_KEY="synthetic",
            QA_IDEMPOTENT="false",
            QA_RETRIES="2",
            QA_TIMEOUT="30",
            DEEPSEEK_API_KEY="private-test-value",
            DEEPSEEK_BASE_URL="https://judge.invalid/v1",
            DEEPSEEK_MODEL="deepseek-chat",
            DEEPSEEK_TIMEOUT="25",
            JUDGE_RETRIES="0",
            JUDGE_BUDGET_CNY="50",
            JUDGE_INPUT_CNY_PER_MILLION="10",
            JUDGE_OUTPUT_CNY_PER_MILLION="30",
            JUDGE_MAX_TOKENS="2048",
            JUDGE_FAILURE_LIMIT="3",
            RAGAS_DO_NOT_TRACK="true",
        )
        asyncio.run(run(url, sock, Path(tmp) / "vitest.json"))
