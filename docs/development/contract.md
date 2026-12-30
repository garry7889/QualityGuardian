# Q1 · 本组离线样例约定

这是内部草案，不代表上游已确认字段。四个 JSON 文件对应一次多跳问答，编号为区分大小写的字符串。

| 文件 | 提供什么 | 消费方 |
| --- | --- | --- |
| [chunks.json](../../examples/knowledge/chunks.json) | 同一父块下的子块编号和原文 | 评估集校验、证据回查 |
| [case.json](../../examples/evaluation/case.json) | 题目、标准答案、参考块 | 执行器和评分模块 |
| [response.json](../../examples/qa/response.json) | 一次模拟请求的有序排名、实际上下文、回答与引用 | 评分模块 |
| [expected.json](../../examples/evaluation/expected.json) | 手算结果和裁判状态 | 测试与界面原型 |

用 `case_id` 关联题目、响应和预期值，用 `index_version` 核对语料。题号区分大小写，允许 `Q1` 与 `q1` 并存，拒绝单独的 `.` 和 `..`。每次运行固定一个 `ranking_stage`，样例默认取重排后的子块排名 `post_rerank`。真实数据需先确认阶段与粒度。引用不代替排名，排名也不代替模型实际收到的文本。

## F04 手算

参考块 A、B，前 3 位 B、C、B。先截断再去重，只有 B 命中。Recall@3 = 1/2，Precision@3 = 1/3。重复项不补位，短列表仍除以 k。

| 情况 | 统计规则 |
| --- | --- |
| 可答题明确返回空排名 | 两项都计 0 |
| 缺少排名数据 | 两项缺失，不计均值 |
| 预期无证据的拒答题显式给出空参考集 | 两项不适用，不计均值 |
| 缺少参考字段、可答题没有参考块或 refusal 带有非空参考 | 导入报错，默认阻止发布 |
| 响应索引版本或排名阶段不符 | 原始响应留在单题明细。检索记 failed，不计均值 |
| 本例裁判未运行，包括问答执行失败时 | 两项生成分数为 null，状态 not_run，展示未评分 |

例如复制 Q1 为 Q2，改用新的请求号并令排名为 `["A","B"]`。若 Q2 阶段为 `pre_rerank`，默认批次只计 Q1，召回率均值为 0.5。两题都是 `post_rerank` 时计 2 题，召回率均值为 0.75。

从仓库根目录执行 `pwsh -NoProfile -File ./scripts/check-examples.ps1`。该脚本只核验固定样例的一致性和两项手算值。

## 看板数据约定

前端 HTTP 模式先请求 `GET /api/v1/evaluation/batches`，从 `items` 选取已结束批次。再请求 `GET /api/v1/evaluation/batches/{batch_id}`，汇总与逐题页使用同一份数据。前端按题号查找对应的 `cases[]` 元素。运行进度、单题原始记录和复算继续使用[后端运行接口](../../backend/README.md#前后端约定)。

需要按题加载时，`GET /runs` 的 `items` 同时包含 running 和 completed 批次。选定 run_id 后，`GET /runs/{run_id}` 返回汇总和题号。用 `GET /runs/{run_id}/cases/{case_id}` 读取单题，`evidence[chunk_id]` 包含 id、text、source、parent_id、index_version 及可选行号 line。两条取数路径共用评分和分块快照。

| 看板字段 | 后端来源与含义 |
| --- | --- |
| batch_id、dataset_version | 分别对应 run_id、dataset_version_id。列表与批次详情共用 title、created_at、index_version、ranking_stage、k 和 case_count |
| cases[].case | 已发布的题目快照。scenario 中的 refusal 表示预期无证据拒答，独立于实际回答 |
| cases[].response | 正常响应的 status 为 answered 或 refused。多轮跳过映射为 unsupported_multi_turn，执行失败映射为 error。后两者的排名为 null，避免误算有效零分 |
| cases[].expected | 与 expected.json 同形，取持久化的四项分值、题号、k 和 judge_status。只有有效分数为数值 |
| cases[].status、error、scores | 分别为执行状态、错误码和逐指标状态。判断指标以 scores 为准，不能只凭分值为 null 或实际拒答推断。后端 failed 对应看板 scoring_failed |
| scores.faithfulness.reason | 有效响应缺少生成上下文时为 context_missing，忠实度显示“待补充上下文”。相关性保持 judge_disabled。两项均未评分，问答失败原因单独读取 error |
| metrics | 与运行汇总使用相同的逐指标分母和状态计数。无有效题时 mean 为 null |
| chunks、source_file、source_text | 分块与题集版本绑定。内置样例在导入时保存手册原文。自带清单可传 chunks.source_text，未提供则返回 null。source 仅作来源标识，服务端不按该路径读文件 |

Q1 的批次响应节选如下。完整的单题内容可对照上表所列四个样例文件。

```json
{
  "ranking_stage": "post_rerank",
  "case_count": 1,
  "cases": [{
    "case": {"case_id": "Q1", "reference_chunk_ids": ["A", "B"]},
    "response": {"status": "answered", "ranked_chunk_ids": ["B", "C", "B"]},
    "expected": {
      "case_id": "Q1", "k": 3, "recall": 0.5, "precision": 0.3333333333333333,
      "faithfulness": null, "relevancy": null, "judge_status": "not_run"
    }
  }]
}
```

## US26 问答业务指标

R2 在 `GET /runs/{run_id}`、`?recompute=true` 及 `GET /api/v1/evaluation/batches/{run_id}` 返回独立的 `business_metrics`。四轴 `metrics`、`scores`、`radar` 和原复核接口保持原有含义。旧服务没有 `business` 字段时，前端隐藏业务区块。新服务的看板按当前筛选结果汇总逐题 `business`。

### 业务判定写入和回查

先查 `GET /runs/{run_id}/cases/{case_id}` 的标答、回答、实际引用、冻结原文及 `attempt_id`。核对后向 `POST /runs/{run_id}/business-reviews` 发送非空数组。以下为 Q1 示例，提交时替换尝试号。回答只说明维护周期，引用 B 支持周期这一主张。

```json
[
  {
    "case_id": "Q1", "attempt_id": "replace-with-current-attempt-id",
    "revision": 0, "evidence_ref": "Q1-check-01",
    "answer": {"all_points_correct": false, "conflict": false},
    "pairs": [{"claim_id": "period", "chunk_id": "B", "supported": true}]
  }
]
```

- 可答且作答时用 `answer` 核对全部必答点与冲突。应拒且拒答时用 `"refusal":{"explicit_insufficiency":true,"fabricated":false}` 核对原因和编造。误拒、应拒却作答、空白回答直接判错。没有充分依据的判定先留空。请求至少提供一种判定或一组引用对。
- `pairs` 来自本次回答的主张与引用映射。提供时必须覆盖且仅覆盖实际引用 ID，含详情中显式的 `chunk_id`。同题同主张同引用去重，结论矛盾时报错。后端按发布版本、分库和正文核实编号。仅 `supported` 和 `valid_id` 同为真才计入分子。普通引用序号、检索候选、标准参考块和裁判事实均不能推导映射。没有映射时省略 `pairs`。
- `evidence_ref`、`claim_id` 用 1–64 位脱敏代号，可用文字、数字、下划线、点和短横线。原始材料留在授权环境。所有核验只写本地，不调用上游或裁判。
- 首次提交用 `revision=0`。修订时提交最新 `business.revision` 及完整判定，保留先前已核项目。成功返回 201 和 `{"run_id":"...","recorded":1}`，单题 `business_reviews` 按修订顺序保留时间、证据编号和判定。统计只取当前成功尝试的最新修订。
- 修订逐项核对上一版的 `(claim_id, chunk_id)`。可以补充主张、调整顺序或更正 `supported`，必须保留每个旧组合。例如同引 B 的 `period` 和 `class` 已登记，漏掉后者、改名或重复前者代替后者，均返回 422。该批不写入，历史、版本号和统计不变。
- 普通修订不支持撤销映射。判定有误时保留原组合，提交完整修订，用新 `evidence_ref` 指向注明更正原因的脱敏核对记录。确属误建映射时，在验收记录标明原运行、尝试、修订、误建组合和原因，保留原批次供审计。另建独立回放批次重新核验，记录新旧运行号与证据编号，勿将回放冒充线上结果。
- 整批原子写入。未知批次或题号返回 404。失败、待核验、过期尝试或过期修订返回 409。重复题号、错用判定类型、丢弃旧判定、引用不全或冲突返回 422。

### 引用核验与冻结清单

先检查回执能否用于评分，再判断引用是否支持主张。2026-12-29 PO 确认，在 T7-1 与 T7-2 尚未共同冻结同一代次清单期间，QA 沿用 [K05](test-cases.md)。T7-1 已提供本地冻结快照。仅凭版本字段一致和候选有效，无法确认两组使用同一份清单。

- 同步 QA 首次回执若版本冲突，整题按 `index_version_mismatch` 排除。候选、引用列表或引用详情中的显式 `chunk_id` 未知、过期或跨库时，整题按 `unknown_or_stale_chunk` 排除。即便只有引用编号未知，也不能认定回答确实错引。该题仍计入总题数，不增加完成数、引用分母或无效对数。待查回执通过 `/resolve` 补录时，冲突返回 422，保留 `pending_check`。
- Mock 回放可预设清单外或跨库的引用作为已知错引。版本与检索候选有效且题目正常结束时，完成数加一。核验主张映射后，每个去重的无效对计入引用分母和 `invalid`，分子不增加。版本冲突仍整题排除。
- 两条路径中，若引用编号有效但原文不支持对应主张，该对计入分母，既不计入分子也不增加 `invalid`。有引用但缺少主张映射时按 `unmapped` 单列，暂不计入引用分母。

两组共同冻结后，结合同次问答与检索回执再由 PO 和后端复核。当前规则不会因版本字段相同而自动切换。见[两条路径的对照结果](us26-acceptance.md#引用对照结果)。

### 计时与统计字段

仅模拟 `responses[]` 可附加 `stream_events`，每项的 `elapsed_ms` 相对于本次请求发出时刻。忽略 `handshake`、`heartbeat` 和纯空白 `body`。首个非空 `body` 无时间戳则单列未采集。事件须按时间升序，允许相同时间和重复结束。无结束的事件序列记 `stream_incomplete`，不计残答。省略事件序列代表非流式回执。同步 T7-2 的 `latency_ms` 只用于总耗时，向其发送的字段仍限 `question,kb,top_k`。

模拟事件与 `latency_ms` 从同一请求发出时刻计时。已知时间须满足 `0 ≤ 首字 ≤ 结束 ≤ 总耗时`。总耗时存在时，所有有时间戳的事件均不得超过它，即使其他事件缺时间戳也按已有值校验。矛盾输入在 `POST /runs` 返回 422，不创建运行。合法的 0 参与统计。首字、结束和总耗时不互相补值。

| 字段 | 单位及缺失处理 |
| --- | --- |
| `cases[].business` | 正常结束时含 `adapter, revision, first_ms, latency_ms, correct, citation_status, pairs, supported, invalid`。待判 `correct=null`。未正常结束时整个对象为 `null`。 |
| `total, completed, coverage, excluded, exclusion_reasons` | 总题数、正常结束数、覆盖率、按状态和具体原因分别统计的排除数。 |
| `first_response_ms, latency_ms` | 分别给出 `valid, missing, p50, p95`，缺失数只计正常结束题。 |
| `answer_accuracy, refusal_accuracy, false_refusal_rate` | 按题返回 `numerator, denominator, valid, pending, value`。有效数为已判题数。待核题保留在分母，核齐前 `value=null`。 |
| `citation_accuracy` | 分子为支持对，分母和有效数为已映射的去重对。`invalid` 计无效对。另按题统计 `empty`（明确空引用）、`missing_citations`（其中已作答的题）、`missing_record`（缺记录）、`unmapped`（有引用无主张映射）。 |

空分母和无有效时延时数值为 `null`，页面显示“无数据”。有效 0 仍显示为 0。合成输入、分位计算与实测输出见 [US26 补验记录](us26-acceptance.md)。

## R2 看板接口增量（#25）

保留批次和逐题 URL、原有 `scores` 五态与 `metrics` 分母。默认不启用裁判。新建运行可传 `{"dataset_version_id":"D1","adapter":"mock","judge":true}`。仅在已授权脱敏环境启用。真实 T7-2 用 `adapter: "qa"`。Q1 原样例不变。

`GET /runs/{run_id}` 与 `GET /api/v1/evaluation/batches/{run_id}` 增加下列字段。以下为独立合成题的响应节选，省略其余维度。场景键固定为 direct（含 single_hop）、multi_hop、refusal、coreference，空分母保留 null。雷达轴的顺序为 recall、precision、faithfulness、relevancy，实际拒答数独立于预期。工具差值取 RAGAS 减自研，仅双有效题可计算。

```json
{
  "scenarios": {"direct":{"total":1,"refused":0,"metrics":{"faithfulness":{"mean":0.5,"valid":1}}}},
  "radar": [{"metric":"faithfulness","mean":0.5,"valid":1}],
  "ragas": {"mean":1.0,"valid":1,"paired":1,"mean_delta":0.5,"exclusions":{}},
  "cases": [{
    "scores":{"faithfulness":{"status":"valid","value":0.5,"reason":null}},
    "score_refs":{"faithfulness":{"score_id":3,"revision":1}},
    "judge":{"faithfulness":{"reason":"仅第一条有据","facts":[
      {"id":1,"statement":"甲类","supported":true,"context_index":0,"quote":"甲类"},
      {"id":2,"statement":"免检","supported":false,"context_index":null,"quote":null}
    ]}},
    "ragas":{"status":"valid","value":1.0,"custom":0.5,"delta":0.5,"exclusion":null}
  }]
}
```

逐题 `GET /runs/{run_id}/cases/{case_id}` 另含 attempts 历史、judge_config、judge_trace、reviews。原子事实 context_index 从 0 起，quote 须能在对应的 generation_context 原文中定位。启用后缺上下文仅忠实度 failed/context_missing，相关性照常。裁判异常 failed/judge_failed，具体原因读 judge 中的 error。工具状态独立，分数缺失保留 null。运行、明细、看板和 `?recompute=true` 都按同一次尝试的最新忠实度修订填入 `ragas.custom`，有效零分参与配对。自研修订失效时保留工具原分，`custom`、`delta` 为空，`exclusion` 取失败原因，缺少原因时用 `faithfulness_unavailable`。工具无效时优先显示工具原因。无有效配对时 `paired=0`、`mean_delta=null`。复算只读落库证据。前端仍用 scores 做筛选，用整批 metrics 校对未筛选结果。

批次的 `cases[].expected.judge_status` 按题返回 not_run、completed 或 failed。运行级 judge_status 表示开关，取 not_run 或 enabled。批次 response 的 index_version、ranking_stage 始终为字符串。上游缺字段时展示该批的版本与阶段，冲突值原样保留，失败题不计分。T7-1 多文档清单没有统一父块，前端逐块读取 `chunks.children[].source` 和 `parent_id`，旧清单可继续使用顶层来源。

- `POST /runs/{run_id}/retry` 传 `{"operation_id":"retry-1","case_ids":["C1"]}`，返回 202 和 groups。省略 case_ids 选全部最终失败题。`pending_check` 不阻塞同批其他失败题的重跑。选中成功、跳过或待核验题，批次仍有 `pending` 题正在执行，或没有失败题时返回 409。同号同参返回原组。
- `POST /reviews` 传 `{"score_id":3,"revision":1,"conclusion":"不同意","note":"第 2 条见原文第 3 行"}`，返回 201。旧修订返回 409。用 `GET /reviews?score_id=3` 查询追加记录。

### 核验回执

`GET /runs/{run_id}` 的 `pending` 包含 `pending_check`。待核验时批次仍为 running，看板详情返回 409。用单题 `attempts` 中的请求号向对接人核实同一操作的结果，再向 `POST /runs/{run_id}/cases/{case_id}/resolve` 提交一种结论。`evidence_ref` 仅填脱敏核验凭据编号，不填写密钥或原始日志。

**上游已处理**时，按同一请求补录完整回执。以下为合成的正常拒答。

```json
{
  "request_id": "req-01",
  "decision": "processed",
  "evidence_ref": "check-01",
  "receipt": {
    "trace_id": "trace-1", "case_id": "Q1", "decision": "INSUFFICIENT",
    "answer": "材料不足", "latency_ms": 850,
    "retrieved_chunk_ids": [], "cited_chunk_ids": [], "citations": []
  }
}
```

返回 200 和 `{"request_id":"req-01","status":"succeeded","decision":"processed"}`。补录沿用原批次裁判设置。在线调用与补录均检查候选、引用列表及引用详情中的显式 `chunk_id`。只有所有编号都在冻结清单且属于当前库时才标 `manifest_ids`，全部为空时标 `no_ids`。普通引用 `id` 不作知识块编号。补录时题号、请求号、版本、阶段或证据有冲突，返回 422 并保留待核验状态。

**幂等重试返回缓存回执**时，外层仍填当前待核验请求号 B，保留上游回执内的首次请求号 A。以下示例假设对接人已核实这两次请求的幂等键相同。

```json
{
  "request_id": "B",
  "decision": "processed",
  "evidence_ref": "verified",
  "receipt": {
    "request_id": "A", "trace_id": "trace-1", "case_id": "Q1",
    "decision": "INSUFFICIENT", "answer": "材料不足", "latency_ms": 850,
    "retrieved_chunk_ids": [], "cited_chunk_ids": [], "citations": []
  }
}
```

仅人工核验允许此例外。以运行创建时的幂等开关为准。后端查找同一运行、同一道题和同一重试组内更早的尝试，并核对请求内容。这三个编号共同确定发送时的 `Idempotency-Key`。关闭幂等、跨运行、跨题、跨组或未知的回执编号均不能替代 B，返回 422。外层传过期的 A 或重复补录返回 409。

核验成功后，B 的 `attempts[].resolution.response.request_id` 保留 A，核验凭据记在对应的 `evidence_ref`。单题和看板的 `response.request_id` 仍为 B，仅在回执编号不同时增补 `response.receipt_request_id` 为 A。

**上游确认未受理**时传 `{"request_id":"req-01","decision":"not_received","evidence_ref":"check-02"}`，不得附回执。返回 200 和 `{"request_id":"req-01","status":"failed","decision":"not_received"}`。此时才可选中该题调用 `/retry`。

核验本身不发新问答。单题明细 `attempts[].resolution` 记录 decision、evidence_ref、created_at 和规范化的 response。原始尝试保留，顶层 response 和 scores 显示核验结果。过期或重复提交的核验请求返回 409。启用裁判时，原配置变更或批次中仍有题正在执行，补录也返回 409。全部题目结束后看板可查。

## R3 趋势、对比与复测

批次列表与详情路径不变。详情增加 `config`、`cases[].case.source_anchor`、`cases[].version_confirmed` 与 `cases[].attribution`。新增字段均为增量，旧轮次无确认值时返回 null。前端以批次顶层 k 计分，`config.requested_top_k` 是请求数，`config.top_k` 是已知生效数。不要根据排名条数或阶段名推断重排开关。案例、状态码与字段见 [R3 API 契约](../delivery/r3-experiments-api.md)。

| 操作 | 路径 | 核对要点 |
| --- | --- | --- |
| 趋势与配置 | GET /experiments/trends、GET /experiments/runs/{run_id}/config | 已结束轮次按时间升序。无有效样本的 mean 为 null，valid 为 0 |
| 固定对比 | POST /experiments | 传 baseline_run_id 与 experiment_run_id，可指定 factor 与 scenario。返回 201 和独立的 experiment_id |
| 查看报告 | GET /experiments/{experiment_id}/report、GET /experiments/{experiment_id}/report.docx | 从同一份冻结快照读取。按题号、尝试号和修订号回查 |
| 退步清单 | GET /experiments/{experiment_id}/regressions?metric=recall | 只选该指标共同有效且实验分低于基线的题 |
| 复测 | POST /experiments/retests、GET /experiments/retests/{run_id} | 202 后也可轮询 GET /runs/{run_id}，处理完成后查看 retest.items |

模拟回放先按生效的 `top_k` 截断排名，未声明时使用请求数，再按独立的 k 计分。对比时还需核对 `policy` 中的超时、并发、重试和幂等开关。以实验报告的 `other_changes`、`multi_factor_warning` 和 `warnings` 为准，Word 共用同一份限制说明。

新快照的 `change_summary` 依次汇总 `changed_factors` 和 `other_changes`。两轮各自满足请求数、生效数和计分位置相等且候选数无冲突时，按默认联动计一项。其余情况下独立变化的计分位置记入 `other_changes`。页面和 Word 读取保存的摘要，旧快照仅按已有变化键显示，不回写。见[判定示例与正式题集导入](../delivery/r3-experiments-api.md#正式-50-题的导入与重标)。

四项指标按题号独立取交集。两轮计分 k 不同，检索指标在较小 k 处按原排名先截断再去重。换题集、换索引或改变分块时，需核对原问题、标答、历史、场景、分库及重标的同一原文锚点。看板逐题的 `scenario` 和 `case.scenario` 及实验对齐均将 single_hop 归入 direct，运行明细保留原名。跨粒度的检索分仅供观察。没有上下文时保留可计算的检索分与相关性，忠实度和失败归因分别按缺失与证据不足处理。

对比页与 Word 使用同一 `experiment_id`。检索分和归因共用 `common_k`。从报告的 `metrics.<指标>.cases[]` 取 `baseline_attribution` 和 `attribution`，分别表示基线侧和实验侧。批次详情、报告 `trace` 与生成指标保留原始 k 的归因。

普通 `/runs/{run_id}/retry` 只重跑最终失败题。复测为实验轮题集的退步子集创建独立运行，计分 k 与共同截断位置一致。指定的原始题号或报告题号须唯一，重名指向不同题时整批返回 409 `ambiguous_case_id`，不创建运行。复测不回填原批次、不扩大旧分母。真实模式仍只发 question、kb、top_k，遵循 R2 的核验、预算和重试约束。

复测页按报告题号和指标读取 `GET /runs/{run_id}` 的 `retest.items[].verdict`、`reason` 和 `conflicts`。实验或复测的生效上限与请求冲突、真实上限未确认或回传的配置发生冲突时，该题保留实测分并判为 `incomparable`。不得仅用分数大小重新判定，也不能将单题冲突套用到整批。见 [R3 逐题复测规则](../delivery/r3-experiments-api.md#3-筛选退步题与复测)。
