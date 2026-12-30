"""Compare whole selected attempts. Only the sanitized projection is persisted."""

from typing import Literal

from backend.evaluation.retrieval import evaluate_retrieval
from backend.runner.scoring import METRICS, scenario_group, summarize

from .evidence import FACTORS, POLICY_NAMES, attribution, fingerprint, label

Scenario = Literal["all", "direct", "multi_hop", "refusal", "coreference"]
Metric = Literal["all", "recall", "precision", "faithfulness", "relevancy"]
RETRIEVAL = ("recall", "precision")
GRAIN = "跨粒度检索值仅供观察，不可单凭检索升分判定改善。"
MULTIPLE = "多项变化，无法单独归因。"
CHANGE_NAMES = {
    "top_k": "候选数量 top-k",
    "chunk_size": "分块大小",
    "rerank": "重排序",
    "adapter": "问答适配器",
    "ranking_stage": "排名阶段",
    "judge_status": "裁判启用状态",
    "judge_model_ref": "裁判模型",
    "prompt_ref": "裁判提示词",
    "judge_endpoint_ref": "裁判服务地址",
    "dependency_ref": "裁判依赖版本",
    "judge_limits": "裁判运行参数",
    "endpoint_ref": "问答服务地址",
    "embedding_ref": "嵌入模型",
    "service_version_ref": "问答服务版本",
    "k": "计分位置 k",
    **{f"policy.{key}": name for key, name in POLICY_NAMES.items()},
}


def change_summary(changed: list[str], other: list[str]) -> str:
    keys = dict.fromkeys([*changed, *other])
    return "、".join(CHANGE_NAMES.get(k, "其他配置") for k in keys) or "未检出已知配置差异"


def subset(batch: dict, scenario: Scenario) -> dict:
    return {
        row["case_id"]: row
        for row in batch["cases"]
        if scenario == "all" or scenario_group(row["scenario"]) == scenario
    }


def round_info(batch: dict, scenario: Scenario = "all") -> dict:
    rows = list(subset(batch, scenario).values())
    cfg = batch["config"]
    stage = cfg["ranking_stage"]
    if stage not in ("pre_rerank", "post_rerank", "final", "t7_1_raw"):
        cfg = {**cfg, "ranking_stage": label(stage)}
    return {
        "run_id": batch["batch_id"],
        "created_at": batch["created_at"].isoformat(),
        "dataset_version_id": batch["dataset_version"],
        "index_version": label(batch["index_version"]),
        "config": cfg,
        "total": len(rows),
        "failed": sum(r["status"] == "failed" for r in rows),
        "metrics": summarize(rows),
    }


def policy_value(value) -> str:
    if value is None:
        return "未知"
    if isinstance(value, bool):
        return "开" if value else "关"
    return str(int(value)) if isinstance(value, float) and value.is_integer() else str(value)


def controls(left: dict, right: dict, factor: str | None) -> dict:
    a, b = left["config"], right["config"]
    changed = [k for k in FACTORS if a[k] is not None and b[k] is not None and a[k] != b[k]]
    unknown = [k for k in FACTORS if a[k] is None or b[k] is None]
    fields = ["adapter", "ranking_stage", "judge_status"]
    # Switching the judge on also populates its metadata. Compare these controls
    # only between two configured judges, not as five more independent changes.
    if a["judge_status"] == b["judge_status"]:
        fields.extend(
            ("judge_model_ref", "prompt_ref", "judge_endpoint_ref", "dependency_ref", "judge_limits")
        )
    fields.extend(("endpoint_ref", "embedding_ref", "service_version_ref"))
    drift = [k for k in fields if a.get(k) != b.get(k)]
    # Runs persist resolved values, not whether the caller supplied top_k.
    linked = all(
        c["top_k"] == c["k"] == c.get("requested_top_k", c["k"])
        and "top_k" not in c["conflicts"]
        for c in (a, b)
    )
    if a["k"] != b["k"] and not linked:
        drift.append("k")
    policy_changes = []
    for key, name in POLICY_NAMES.items():
        before, after = a.get("policy", {}).get(key), b.get("policy", {}).get(key)
        if before != after:
            drift.append(f"policy.{key}")
            policy_changes.append(f"{name} {policy_value(before)} → {policy_value(after)}")
    multi = len(changed) + len(drift) > 1
    grain = "chunk_size" in changed
    different = any(left[k] != right[k] for k in ("index_version", "dataset_version"))
    warnings = []
    if multi:
        warnings.append(MULTIPLE)
    if policy_changes:
        warnings.append("运行策略变化包括" + "、".join(policy_changes) + "，可能影响有效题范围。")
    if grain:
        warnings.append(GRAIN)
    if unknown or a["conflicts"] or b["conflicts"]:
        warnings.append("实际配置不完整或与请求冲突，无法核实单因素变化。")
    if factor and changed != [factor]:
        warnings.append("实际变化与指定实验因素不一致或尚未确认。")
    if different:
        warnings.append("题集或索引版本不同。仅比较问题一致且原文位置已对齐的题目。")
    if drift:
        warnings.append("存在额外配置变化，相关结果仅供观察。")
    if a["unconfirmed_versions"] or b["unconfirmed_versions"]:
        warnings.append("部分问答回执未明确索引版本，不能据此判别失败环节。")
    if any(c["adapter"] == "qa" and not c["service_version_ref"] for c in (a, b)):
        warnings.append("问答服务版本未经核实，需核对模型、提示词和候选筛选条件。")
    return {
        "factor": factor,
        "changed_factors": changed,
        "unknown_factors": unknown,
        "other_changes": drift,
        "change_summary": change_summary(changed, drift),
        "multi_factor_warning": multi,
        "cross_granularity": grain,
        "requires_anchor": different or grain,
        "warnings": warnings,
        "common_k": min(a["k"], b["k"]),
    }


def alignment(x: dict, y: dict, remap: bool) -> str | None:
    a, b = x["case"], y["case"]
    first = scenario_group(a.get("scenario", x.get("scenario")))
    second = scenario_group(b.get("scenario", y.get("scenario")))
    if first != second or any(
        a.get(k) != b.get(k) for k in ("question", "ground_truth", "history", "kb")
    ):
        return "case_changed"
    if remap and (not a.get("source_anchor") or a["source_anchor"] != b.get("source_anchor")):
        return "anchor_unaligned"
    return None


def excluded(row: dict | None, metric: str, index: str) -> str | None:
    if not row:
        return "missing_case"
    if row["status"] == "skipped":
        return "multi_turn_unsupported"
    if row["case"]["index_version"] != index or row["error"] == "index_version_mismatch":
        return "index_version_mismatch"
    if row["error"]:
        return "execution_failed"
    score = row["scores"].get(metric, {})
    if score.get("status") != "valid" or score.get("value") is None:
        reason = score.get("reason")
        if reason in (
            "missing_ranking",
            "context_missing",
            "judge_disabled",
            "judge_failed",
            "expected_no_evidence",
            "no_facts",
            "missing_score_value",
        ):
            return reason
        return (
            score.get("status")
            if score.get("status") in ("missing", "not_run", "not_applicable", "failed")
            else "invalid_score"
        )
    if metric in RETRIEVAL and (
        row["response"].get("ranked_chunk_ids") is None or not row["case"]["reference_chunk_ids"]
    ):
        return "missing_ranking"
    if metric == "faithfulness" and not row["response"].get("generation_context"):
        return "context_missing"
    return None


def value(row: dict, metric: str, k: int, recut: bool) -> float:
    if recut and metric in RETRIEVAL:
        result = evaluate_retrieval(
            row["case"]["reference_chunk_ids"], row["response"]["ranked_chunk_ids"], k
        )
        return getattr(result, metric)
    return row["scores"][metric]["value"]


def comparison_rows(batch: dict, scenario: Scenario, k: int) -> dict:
    """Keep native causes for generation metrics and the frozen trace."""
    rows = subset(batch, scenario)
    if batch["k"] != k:
        locations = {c["id"]: c for c in batch.get("chunks", {}).get("children", [])}
        for key, row in rows.items():
            rows[key] = {**row, "retrieval_attribution": attribution(row, locations, k)}
    return rows


def compare_metric(metric, left, right, pairs, check):
    included, exclusions = [], []
    recut = left["k"] != right["k"]
    cause = "retrieval_attribution" if metric in RETRIEVAL else "attribution"
    for key, x, y in pairs:
        reasons = {}
        for side, row, batch in (("baseline", x, left), ("experiment", y, right)):
            reason = excluded(row, metric, batch["index_version"])
            if reason:
                reasons[side] = reason
        if x and y and (issue := alignment(x, y, check["requires_anchor"])):
            reasons["alignment"] = issue
        if reasons:
            exclusions.append({"case_id": label(key), "reasons": reasons})
            continue
        before = value(x, metric, check["common_k"], recut)
        after = value(y, metric, check["common_k"], recut)
        included.append(
            {
                "case_id": label(key),
                "baseline": before,
                "experiment": after,
                "delta": after - before,
                "attribution": y.get(cause, y["attribution"]),
                "baseline_attribution": x.get(cause, x["attribution"]),
            }
        )
    n = len(included)
    a = sum(p["baseline"] for p in included)
    b = sum(p["experiment"] for p in included)
    return {
        "baseline": a / n if n else None,
        "experiment": b / n if n else None,
        "delta": (b - a) / n if n else None,
        "count": n,
        "cases": included,
        "exclusions": exclusions,
        "observation_only": metric in RETRIEVAL and check["cross_granularity"],
    }


def changes(report: dict, metric: Metric = "all", *, drops=True) -> list:
    return [
        {"metric": key, **row}
        for key in METRICS
        if metric in ("all", key)
        for row in report["metrics"][key]["cases"]
        if (row["delta"] < 0 if drops else row["delta"] > 0)
    ]


def representative(rows: list) -> list:
    seen = {}
    for row in rows:
        seen.setdefault(row["case_id"], row)
    return list(seen.values())[:3]


def trace(row: dict | None) -> dict | None:
    if not row:
        return None
    ranked = row["response"].get("ranked_chunk_ids")
    return {
        "attempt_id": row["attempt_id"],
        "revisions": {k: row["score_refs"][k]["revision"] for k in METRICS if k in row["score_refs"]},
        "returned": len(ranked) if ranked is not None else None,
        "anchor_ref": fingerprint(row["case"].get("source_anchor")),
        "attribution": row["attribution"],
    }


def compare(left: dict, right: dict, factor=None, scenario: Scenario = "all") -> dict:
    check = controls(left, right, factor)
    a = comparison_rows(left, scenario, check["common_k"])
    b = comparison_rows(right, scenario, check["common_k"])
    pairs = [(key, a.get(key), b.get(key)) for key in dict.fromkeys([*a, *b])]
    metrics = {m: compare_metric(m, left, right, pairs, check) for m in METRICS}
    report = {
        **check,
        "scenario": scenario,
        "metrics": metrics,
        "baseline": round_info(left, scenario),
        "experiment": round_info(right, scenario),
        "trace": [
            {"case_id": label(key), "baseline": trace(x), "experiment": trace(y)} for key, x, y in pairs
        ],
    }
    limits = list(check["warnings"])
    if "mock" in (left["config"]["adapter"], right["config"]["adapter"]):
        limits.append("含离线模拟或脱敏回放，仅用于验证计算流程，不能代表线上效果。")
    if left["config"]["offline_embedding"] or right["config"]["offline_embedding"]:
        limits.append("使用离线嵌入，不能据此评价真实语义检索质量。")
    if any(m["count"] < 5 for m in metrics.values()):
        limits.append("部分指标共同有效题不足 5 道，样本有限，建议扩样复验。")
    if left["k"] != right["k"]:
        limits.append(f"检索分和检索归因均按两轮共同截断位置 k = {check['common_k']} 复算。")
    if any("context_missing" in e["reasons"].values() for e in metrics["faithfulness"]["exclusions"]):
        limits.append("缺少实际生成上下文的题不计忠实度，不以引用或检索正文补齐。")
    gains, drops = changes(report, drops=False), changes(report)
    conclusion = "没有共同有效题，无法给出配置建议。"
    if any(m["count"] for m in metrics.values()):
        conclusion = f"共 {len(gains)} 项题目指标改善，{len(drops)} 项退步。"
        if check["warnings"] or not check["changed_factors"]:
            conclusion += "保留观察结果，先核实控制变量与证据。"
        elif drops:
            conclusion += "建议保留基线，优先复测退步题，再决定是否采用实验配置。"
        else:
            conclusion += "建议在相同场景扩样验证实验配置，并核对耗时和截断损失。"
    return {
        **report,
        "limits": limits,
        "conclusion": conclusion,
        "improvements": representative(gains),
        "regressions": representative(drops),
    }
