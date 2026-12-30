"""A retest gets its own run. Never mutate a source attempt or a saved report."""

import json
from collections import defaultdict

from fastapi import HTTPException
from pydantic import Field
from tortoise.exceptions import IntegrityError
from tortoise.transactions import in_transaction

from backend.adapters import mock
from backend.datasets.service import Input
from backend.evaluation.judge.client import digest
from backend.runner import batches, execution, service
from backend.storage.models import Attempt, Case, Experiment, Run, RunCase, new_id

from .comparison import Metric, Scenario, changes, compare
from .evidence import candidate_limit, label


class Pair(Input):
    baseline_run_id: mock.Identifier
    experiment_run_id: mock.Identifier


class Retest(Pair):
    operation_id: mock.Identifier
    experiment_id: mock.Identifier | None = None
    metric: Metric = "all"
    case_ids: list[mock.CaseID] | None = Field(default=None, min_length=1)
    responses: list[mock.Fixture] | None = None


async def saved_report(experiment_id: str) -> dict:
    entry = await Experiment.get_or_none(id=experiment_id)
    if not entry:
        raise HTTPException(404, "unknown_experiment")
    return entry.report


async def build_report(pair: Pair, factor=None, scenario: Scenario = "all") -> dict:
    if pair.baseline_run_id == pair.experiment_run_id:
        raise HTTPException(422, "distinct_runs_required")
    left = await batches.get_batch(pair.baseline_run_id)
    right = await batches.get_batch(pair.experiment_run_id)
    return {"experiment_id": new_id(), **compare(left, right, factor, scenario)}


async def freeze(report: dict):
    await Experiment.create(
        id=report["experiment_id"],
        baseline_id=report["baseline"]["run_id"],
        experiment_id=report["experiment"]["run_id"],
        report=report,
    )


def fixture_set(body: Retest, cfg: dict, selected: set) -> dict:
    if cfg["adapter"] == "qa":
        if body.responses is not None:
            raise HTTPException(422, "invalid_qa_parameters")
        return {}
    if body.responses is None:
        frozen = cfg.get("default_fixtures", cfg.get("fixtures")) or []
        return {f["case_id"]: mock.Fixture.model_validate(f) for f in frozen if f["case_id"] in selected}
    fixtures = {f.case_id: f for f in body.responses}
    if len(fixtures) != len(body.responses) or len({f.request_id for f in body.responses}) != len(
        fixtures
    ):
        raise HTTPException(422, "duplicate_fixture_or_request")
    if fixtures.keys() - selected:
        raise HTTPException(422, "unknown_fixture_case")
    return fixtures


def repeat(previous: Run, signature: str):
    if previous.config.get("retest", {}).get("signature") != signature:
        raise HTTPException(409, "operation_id_conflict")
    return previous, None


def select_cases(cases: list[Case], eligible: set[str], requested: list[str] | None) -> set[str]:
    # Check both namespaces across the whole published dataset before filtering
    # by regression status. A non-regressing raw ID can also shadow a label.
    matches = defaultdict(set)
    allowed = set()
    for case in cases:
        key = case.case_id
        public = label(key)
        matches[key].add(key)
        matches[public].add(key)
        if public in eligible:
            allowed.add(key)

    selected = set()
    for identifier in requested or []:
        candidates = matches[identifier]
        if len(candidates) > 1:
            raise HTTPException(409, "ambiguous_case_id")
        if not candidates or not candidates <= allowed:
            raise HTTPException(409, "only_common_regressions")
        selected.update(candidates)
    if not allowed:
        raise HTTPException(409, "only_common_regressions")
    return allowed if requested is None else selected


async def start_retest(body: Retest):
    request = body.model_dump(exclude_unset=True)
    if body.case_ids:
        request["case_ids"] = sorted(set(body.case_ids))
    signature = digest(json.dumps(request, sort_keys=True))
    previous = await Run.get_or_none(operation_id=body.operation_id)
    if previous:
        return repeat(previous, signature)
    report = await saved_report(body.experiment_id) if body.experiment_id else await build_report(body)
    if (
        report["baseline"]["run_id"] != body.baseline_run_id
        or report["experiment"]["run_id"] != body.experiment_run_id
    ):
        raise HTTPException(409, "experiment_pair_mismatch")
    source = await service.get_run(body.experiment_run_id)
    cases = await Case.filter(dataset_id=source.dataset_id).order_by("row_number")
    drops = changes(report, body.metric)
    eligible = {d["case_id"] for d in drops}
    selected = select_cases(cases, eligible, body.case_ids)
    old = source.config
    fixtures = fixture_set(body, old, selected)
    live = execution.policy(old["adapter"], "judge_config" in old)
    if "policy" not in old or any(
        live.get(k) != old.get(k) for k in ("qa_endpoint_hash", "judge_config")
    ):
        raise HTTPException(409, "configuration_changed")
    link = {
        "signature": signature,
        "experiment_id": report["experiment_id"],
        "metric": body.metric,
        "baseline_run_id": body.baseline_run_id,
        "experiment_run_id": body.experiment_run_id,
    }
    # Preserve upstream candidate count but score at the same cutoff as the
    # comparison, including for clients polling the existing /runs endpoint.
    cfg = {
        **old,
        "retest": link,
        "top_k": old.get("top_k", old["k"]),
        "k": report["common_k"],
        "mock_timeouts": {},
        "fixtures": [f.model_dump(exclude_unset=True) for f in fixtures.values()],
    }
    cfg.pop("default_fixtures", None)
    try:
        async with in_transaction():
            if not body.experiment_id:
                await freeze(report)
            run = await Run.create(
                dataset_id=source.dataset_id, operation_id=body.operation_id, config=cfg
            )
            for case in cases:
                if case.case_id in selected:
                    await RunCase.create(run=run, case=case)
        return run, fixtures
    except IntegrityError:
        previous = await Run.get_or_none(operation_id=body.operation_id)
        if not previous:
            raise
        return repeat(previous, signature)


def verdict(before, after, current, *, reason: str | None = None) -> str:
    if reason or None in (before, after, current):
        return "incomparable"
    return "recovered" if current >= before else "still_regressed"


def check_receipts(
    cfg: dict, original: Attempt | None, current: Attempt | None
) -> tuple[str | None, list[str]]:
    """Compare B and R for this question only. A may intentionally use a different cap."""
    requested = cfg["requested_top_k"]
    configs = []
    cap_conflict = False
    unconfirmed = False
    for attempt in (original, current):
        if not attempt:
            return "missing_attempt", []
        response, error = service.outcome(attempt)
        if error or not response:
            return "missing_receipt", []
        limit, conflict = candidate_limit(response, requested, cfg["adapter"])
        cap_conflict |= conflict or (attempt.request or {}).get("top_k") != requested
        unconfirmed |= limit is None
        configs.append(response.get("effective_config") or {})
    conflicts = ["top_k"] if cap_conflict else []
    for key in ("rerank", "service_version"):
        before, after = (c.get(key) for c in configs)
        if before is not None and after is not None and before != after:
            conflicts.append(key)
    if conflicts:
        return "configuration_conflict", conflicts
    return ("unconfirmed_top_k" if unconfirmed else None), []


async def receipt_checks(report: dict, by_id: dict) -> dict:
    # Follow the frozen attempt, not the latest batch or its aggregate conflicts.
    # Include manually resolved receipts and fetch both rounds in bulk.
    originals = {
        t["case_id"]: t["experiment"]["attempt_id"]
        for t in report["trace"]
        if t["case_id"] in by_id and t["experiment"]
    }
    ids = set(originals.values()) | {r["attempt_id"] for r in by_id.values() if "attempt_id" in r}
    attempts = {a.id: a for a in await Attempt.filter(id__in=ids).prefetch_related("resolution")}
    return {
        key: check_receipts(
            report["experiment"]["config"],
            attempts.get(originals.get(key)),
            attempts.get(row.get("attempt_id")),
        )
        for key, row in by_id.items()
    }


async def results(link: dict, rows: list) -> dict:
    report = await saved_report(link["experiment_id"])
    by_id = {label(r["case_id"]): r for r in rows}
    checks = await receipt_checks(report, by_id)
    items = []
    for drop in changes(report, link["metric"]):
        row = by_id.get(drop["case_id"])
        if not row:
            continue
        score = row["scores"].get(drop["metric"], {})
        current = (
            score.get("value")
            if row["status"] == "succeeded" and score.get("status") == "valid"
            else None
        )
        reason, conflicts = checks[drop["case_id"]]
        if current is None and not reason:
            reason = "missing_score"
        items.append(
            {
                **drop,
                "retest": current,
                "reason": reason,
                "conflicts": conflicts,
                "verdict": verdict(drop["baseline"], drop["experiment"], current, reason=reason),
            }
        )
    return {k: v for k, v in link.items() if k != "signature"} | {"items": items}
