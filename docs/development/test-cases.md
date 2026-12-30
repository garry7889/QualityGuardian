# R1–R3 质量验收用例与手算记录

[Issue #13](https://github.com/garry7889/QualityGuardian/issues/13) · QA-01 · [PR #16](https://github.com/garry7889/QualityGuardian/pull/16) · 2026-12-29

> R2 验收章节（第 7–13 节）由 [Issue #35](https://github.com/garry7889/QualityGuardian/issues/35) 接续，覆盖自动裁判、RAGAS 对照、自动重试/人工重跑、核验回执、人工复核、场景分组与 Q5 联调边界。执行记录见 [r2-qa-retest.md](r2-qa-retest.md)。第 14 节记录 [#46 补验](us26-acceptance.md)，包含升级迁移和新增的 2 项 HTTP 测试。

第 1–6 节保留 R1 初测记录。当前集成版本的 H01–H10 及两项重跑恢复已通过，R2 前端专项覆盖进度见第 11 节。[第 15 节](#15-r3-实验退步复测与报告导出)记录 R3 手算与自动化用例。真实 Q5 由 [#51](https://github.com/garry7889/QualityGuardian/issues/51) 接续。

依据 [F03–F06 需求说明](../../request/T7-3质量卫士需求分析说明书.docx)、[概要设计第 9–13 节](T7-3-质量卫士概要设计说明书.docx)、[样例约定](contract.md) 和 [R1 任务单](r1-plan.md)。接口以 [12 月 28 日联调记录](../collaboration/README.md) 为准。

## 1. 测试数据与执行方法

使用 [示例手册](../../examples/knowledge/manual.md) 的 `mock-v1` 子块。A 说明 QG-1 属于甲类，B 说明甲类每 90 天维护一次，C 说明乙类每 30 天维护一次。按重排后排名 `post_rerank` 计分，编号区分大小写。

| 题目 | 问题与判定依据 | 参考块 |
| --- | --- | --- |
| Q1，多跳 | QG-1 属于哪类设备，多久维护一次？须同时答出甲类、90 天。 | A、B |
| Q2，正向 | 乙类设备的维护周期是多少天？C 单独给出 30 天。 | C |
| Q3，预期拒答 | QG-1 的额定功率是多少？手册无此信息，应说明依据不足。 | 显式空集 |

Q1 沿用 [题目](../../examples/evaluation/case.json) 与 [响应](../../examples/qa/response.json)。Q2、Q3 和边界变体见 [测试数据](../../backend/tests/unit/retrieval_cases.json)。这些是 QA 输入片段，字段名只供测试使用。每个 R 编号代表独立测试题，`question` 指向题干模板。做同批汇总时用 R 编号区分题目，避免多个 Q1 变体被当作同一道题的重试。

从仓库根目录运行以下命令。第一条核对原始 Q1，第二条用 [Python 标准库测试](../../backend/tests/unit/test_retrieval_cases.py) 复算手填分数和分母。两条命令均无需数据库、网络或模型。

```powershell
pwsh -NoProfile -File ./scripts/check-examples.ps1
python -B -m unittest discover -s backend/tests/unit -p test_retrieval_cases.py -v
```

## 2. F03 批量执行与重跑

| 编号 | 操作 | 应核对的记录与结果 |
| --- | --- | --- |
| E01 | 断网，用同一已发布题集跑 Q1、Q2。保存后修改工作副本，再回查原批次。 | 完成 2 题。可按运行、题、尝试、请求逐级查回原始排名、上下文、答案和引用。Q1 对应 `mock-001`，题集、索引和配置快照不随工作副本变化。 |
| E02 | 用模拟适配器捕获发往 T7-2 的两份请求体，检查第二题是否携带第一题内容。 | 每份只有 `question`、`kb`、`top_k`。无标答、参考块、标注备注或前题历史。各题请求可独立追踪。 |
| E03 | 将 Q2 响应的索引版本改为 `mock-v2`，题集仍为 `mock-v1`。 | 提示版本不一致，保留错误证据。不能把异版结果合进正常评分。 |
| E04 | 模拟 10 题中 9 题一次成功，末题连续超时 3 次，再只重跑该题并成功。 | 重跑前 9 成功、1 失败、12 次请求。重跑后 10 成功、0 失败、13 次请求。保留 3 次超时记录，汇总只计 10 题。 |
| E05 | 同一题先成功返回 A、B，第二次正常结束但缺排名，仅附引用 B。 | 采用第二次完整响应，检索记缺失。不得沿用前次排名或把两次证据拼在一起。 |

E04、E05 需要重试与重跑能力，可先用模拟响应演练。当前 T7-2 是同步单轮接口，暂不执行流式中断与多轮历史回放。

## 3. F04 检索指标与手算

先截取原始排名的前 k 位，再去重。命中数 H 是其中与去重参考集 G 相同的编号数。召回率为 H ÷ 参考块数，精确率为 H ÷ k。下表默认 k = 3，只有 R10 使用 k = 2。

| 编号 | 题目与输入排名 | 命中依据 | Recall | Precision | 汇总处理 |
| --- | --- | --- | ---: | ---: | --- |
| R01 | Q1 · B、C、B | 仅 B，重复命中算一次 | 1/2 | 1/3 | 有效 |
| R02 | Q2 · C、B、A | 参考集只有 C，全部找回 | 1 | 1/3 | 有效 |
| R03 | Q3 · 空列表 | 明确预期无证据，参考集为空 | — | — | 不适用 |
| R04 | Q1 · C | 有返回，未命中 A 或 B | 0 | 0 | 有效零分 |
| R05 | Q1 · B | 只返回一项，分母仍为 3 | 1/2 | 1/3 | 有效 |
| R06 | Q1 · B、C、B、A | 第四位 A 不补入，仍只命中 B | 1/2 | 1/3 | 有效 |
| R07 | Q1 · 缺排名，有引用 A、B | 引用无法证明排名 | — | — | 缺失 |
| R08 | Q1 · 空列表 | 已明确返回零条 | 0 | 0 | 有效零分 |
| R09 | Q3 · 缺排名 | 预期无证据且显式空参考，优先判不适用 | — | — | 不适用 |
| R10 | Q1 · A、B、C，k = 2 | 前两位全命中，H = 2 | 1 | 1 | 有效 |
| R11 | Q1 · 排名为 null，有引用 A、B | 引用不能补排名，同 R07 | — | — | 缺失 |
| R12 | Q3 · 排名为 null | 预期无证据且参考为空，同 R03、R09 | — | — | 不适用 |
| R13 | 独立清单含 A、a，参考 A，排名 a | 大小写不同，换成 A 后应命中 | 0 | 0 | 有效零分 |

例如 R06 的前三位去重后为 B、C，与 A、B 的交集只有 B。因此 H = 1，召回率为 1 ÷ 2，精确率为 1 ÷ 3。若先去重再截取，就会把第四位 A 错算成命中。

**导入前置检查**　可答题给空参考集、任意题缺少参考字段都应报错。只有题目明确预期无证据且显式提供空集，才能按 R03 或 R09 处理。实际发生拒答不能改变题目的预期意图。

**反例**　用 R05 将数组改为字符串 `"B"`，或传入空白、数字、未知块编号。参考、非空值排名、引用均须为数组。`k` 只接受正整数，拒绝布尔值。自检错误须包含用例编号与字段名。R13 和反例在单测内构造，避免改变共享 Q1 清单。

## 4. F05 生成评分与异常

| 编号 | 输入与操作 | 预期结果 |
| --- | --- | --- |
| J01 | 原样回放 Q1，关闭裁判。 | `judge_status = not_run`，忠实度与相关性均为 `null`。保留检索两项分数。 |
| J02 | 在独立模拟题中仅提供 B，回答“甲类每 90 天维护一次，保修期为两年”。 | 两条事实仅第一条有依据，忠实度为 1/2。能定位 B 和无依据的保修期陈述。 |
| J03 | 对 Q3 分别回答“手册未提供额定功率”和“额定功率为 100 W”。 | 相关性依次为 1、0。实际拒答与应拒未拒分列，检索均不适用。 |
| J04 | 为 Q1 启用模拟裁判，分别让忠实度返回破损 JSON、1.2 或超时。另测要求评分但缺实际上下文。 | 仅忠实度失败，前三种记执行异常，最后一种记缺输入。保留独立成功的相关性和检索分。失败不算零分。 |

J02–J04 用于核对裁判规则，需在裁判接入后验证。当前真实接口暂不提供实际入模上下文，忠实度与 RAGAS 先列为暂不可评，不能以排名或引用拼出上下文。

## 5. F06 逐指标汇总与复核

下表的零分题已包含在有效题中。先按指标筛出有效分，再求算术平均。S01–S05 的检索两项具有相同的有效题数。

| 编号 | 输入 | 有效题（其中零分） | 不适用 / 缺失 | 平均 Recall@3 | 平均 Precision@3 |
| --- | --- | ---: | ---: | ---: | ---: |
| S01 | R01、R03 | 1（0） | 1 / 0 | 1/2 | 1/3 |
| S02 | R01、R08、R07 | 2（1） | 0 / 1 | 1/4 | 1/6 |
| S03 | R03、R07 | 0（0） | 1 / 1 | 无数据 | 无数据 |
| S04 | R01、R02、R03、R04、R07 | 3（1） | 1 / 1 | 1/2 | 2/9 |
| S05 | R04、R08 | 2（2） | 0 / 0 | 0 | 0 |

- **S01**　Q1 与预期拒答题一起跑，两项检索都只除以 1。若误把拒答计零，均值会降为 1/4、1/6。
- **S02**　空排名要计零，缺排名不计分。召回率为 (1/2 + 0) ÷ 2 = 1/4，精确率为 (1/3 + 0) ÷ 2 = 1/6。
- **S04**　有效题为 R01、R02、R04。召回率为 (1/2 + 1 + 0) ÷ 3 = 1/2，精确率为 (1/3 + 1/3 + 0) ÷ 3 = 2/9。
- **S06**　向汇总模块输入两条独立的模拟评分记录，检索两项均沿用 R01 的分数。第一题两项生成分未评分，第二题忠实度超时、相关性为 1。预期检索有效 2 题，均值 1/2 和 1/3。忠实度未评分 1 题、失败 1 题，均值无数据。相关性未评分 1 题、有效 1 题，均值 1。保存后重新打开记录核对计数与均值，人工意见另存且不覆盖原分。
- **S07**　同一指标两次失败，有效数和零分数均为 0，失败数 2，均值为 null。
- **S08**　同一指标一次失败、一次有效零分，有效数 1，零分数 1，失败数 1，均值为 0。

[评分回归](../../backend/tests/unit/test_qa_scoring.py)为每个 R 编号设置独立题号和请求号，沿用版本与阶段，将 `positive`、`expected_refusal` 分别映射为 `single_hop`、`refusal`。S01–S05 将实际逐题分数送入 `summarize()`。S06–S08 在内存中注入模拟生成分，分别测试问答执行失败与裁判失败。真实裁判、生成评分落库后重开和人工意见留存仍待验收。

## 6. 执行记录

| 日期与基线 | 验证对象 | 实际结果 | 与预期的差异 |
| --- | --- | --- | --- |
| 2026-12-28 · 1ff5b89 | PowerShell 7.7.0，原始样例 R01、J01 | `PASS Q1 Recall@3=0.5 Precision@3=0.333333333333333`，两项生成分为空 | 无，限固定样例 |
| 2026-12-28 · 1ff5b89 加本分支测试 | Python 3.8.10 与 3.12.16，测试数据自检 | 两个环境均通过 4 个测试方法，覆盖 Q1 对照、10 组检索、2 个非法参考输入和 5 组汇总 | 与手算一致，未调用后端 |
| 2026-12-29 · 后端 a81d9bc，加本轮 QA 测试 | R01–R13、S01–S08、Q5 离线快照 | 合计 54 项测试、65 个子测试通过 | 不含真实裁判和上游服务 |
| 2026-12-29 · 后端 a81d9bc、前端 d621830 | H01–H10，含 E01、E03、S01 | H01、H06–H09 通过 | H02–H05、H10 待前端复验 |

应用复测按批次追加记录，保留原有结果。每条记录列出日期、提交号、用例编号、命令或请求编号、实际值、预期差异和脱敏证据位置。失败时记录复现步骤与修复后复测结果。

### 工程及联调复测清单

工程安装、服务启动、HTTP 接口测试及遗留问题见[复测记录](r1-qa-retest.md)。真实 Q5 分三项独立登记。

1. **通道连通，待验证。** 经授权且核对 SSH 主机指纹后，向 `POST /api/v1/qa/answer` 仅发送 `{"question":"整机质保期是多久？","kb":"it","top_k":3}`。记录脱敏问答回执中的 `decision`、`retrieved_chunk_ids`、`cited_chunk_ids`、`citations`、`trace_id`、`latency_ms`。取得同一次调用的检索回执，记录上游如何将 `trace_id` 关联到 `X-Request-ID`，不能假设两者相等。
2. **检索可评分，待确认。** 保留 `results[].chunk_id` 原始顺序。逐项核对问答排名阶段、索引版本、文档代次和父子块粒度。核实 D09 Q5 主出处。若命中 D06 第二条，核对整机质保及凭证顺延条件。分开记录子块直接命中和父块扩展。团队确认同版参考集并完成回执关联后才报正式检索分。
3. **生成可评分，待确认。** 若执行模型生成，核对父块扩展、实际排序、裁剪与最终入模正文，再比对回答及引用。缺实际上下文时忠实度和 RAGAS 暂不可评，排名、引用均不能替代正文。相关性单独判断。仅留脱敏记录，不保存凭据、指纹、认证头及原始会话。

---

## 7. R2 自动裁判与 RAGAS 对照

R2 默认不启用裁判。以下用例在测试环境中替换外部 HTTP，但执行真实的 `ragas==0.4.3` 两步判定与分数计算；不调用真实 DeepSeek，也不把合成分数当作真实模型验收。

| 编号 | 输入与操作 | 手算预期与判据 | 自动化证据 |
| --- | --- | --- | --- |
| J05 | 回答含两个原子事实：`甲类设备每 90 天维护一次`（有上下文）、`免检`（无上下文）；上下文同时包含甲类与乙类维护周期。 | 忠实度 = 1/2 = `0.5`；`judge.faithfulness.facts[1].supported=false`、`context_index=null`、`quote=null`；模型理由保留。RAGAS 忠实度与自研分并列，不被自研分覆盖。 | `test_r2_judge.py::test_ratio_and_absence`；`test_r2_api.py::test_judge_tool_dashboard_and_reviews`（`ragas.value=1`、`delta=0.5`） |
| J06 | 裁判输出 `facts: []`，无事实。 | `scores.faithfulness.status="not_applicable"`、`reason="no_facts"`，有效分母不增加；相关性仍独立执行。 | `test_r2_api.py::test_independent_scores_and_exclusions` |
| J07 | `Relevancy` 量表返回 `0 / 0.5 / 1`；分别构造漏答、部分满足、完整满足。 | 只接受这三个值；`0` 是有效零分，`0.5` 是部分满足，`1` 是完整满足；非法值（`0.25`、`true`、`1.5`、字符串）使该指标失败，不折算。 | `test_r2_judge.py::test_scale`、`test_reject_invalid_scale`；`test_refusal_scale_and_zero` |
| J08 | 问答成功但 `generation_context` 缺失；裁判开启。 | 仅忠实度 `failed/context_missing`，相关性照常；RAGAS `value=null`、`exclusion="context_missing"`；不计入忠实度有效分母。 | `test_answer_to_judge_boundaries_and_dashboard` |
| J09 | 裁判返回非法格式、重复 ID 或 HTTP 502。 | 忠实度记为 `judge_failed`（或对应原因），不进入有效分母；不把失败写成 `0`；已成功的相关性/检索分保留。 | `test_r2_judge.py::test_reject_invalid_evidence`；`test_r2_api.py::test_independent_scores_and_exclusions`、`test_judge_retry_per_question_and_concurrency` |
| J10 | 自研忠实度为 0.5，分别模拟 RAGAS 返回 HTTP 502、抽取到空事实列表。 | 两种情况下 `ragas.custom=0.5`，`ragas.value` 和 `ragas.delta` 均为 `null`。`ragas.exclusion` 分别为 `http_502` 和 `no_facts`。批次 `ragas.paired=0`，`ragas.mean_delta=null`。 | `test_independent_scores_and_exclusions` |
| J11 | 同一评分存在多个修订；最新修订有效/失效。 | 运行、明细、看板、`?recompute=true` 都使用同一次尝试的最新忠实度修订；最新修订失效时保留工具原分，`custom`/`delta` 为空并写排除原因。 | `test_latest_revision_controls_ragas_pairing` |
| J12 | 对同一运行再次 `GET /runs/{run_id}?recompute=true`。 | 复算只读落库事实、相关性和 RAGAS 判定，不重发裁判请求；结果与首次一致。 | `test_judge_tool_dashboard_and_reviews`、`test_independent_scores_and_exclusions` |

裁判预算与熔断作为边界补充：`JUDGE_BUDGET_CNY > 50` 启动返回 `503`；预算耗尽记 `budget_exhausted`；401/403 立即熔断，连续异常达到阈值后后续请求记 `circuit_open`；缺用量时保留预留。证据：`test_budget_and_breaker`、`test_budget_reservation_cross_runs`。

---

## 8. R2 自动重试与失败题重跑

| 编号 | 输入与操作 | 预期与判据 | 自动化证据 |
| --- | --- | --- | --- |
| E06 | 题号 0 连续三次连接超时，9 返回 `INSUFFICIENT`，1–8 正常。仅重跑 0。 | 首轮 9 成功、1 失败、1 实际拒答。0 调用 3 次，其余各 1 次，退避 1、2 秒。重跑后 0 累计 4 次，组号 `[1, 1, 1, 2]`，请求号互异。1–9 仍各 1 次。最终 10 成功、0 失败、1 实际拒答，召回和精确率有效数均为 10。 | `test_qa_ten_cases_one_timeout_and_one_refusal` |
| E07 | 上游返回 `INSUFFICIENT`。 | 属于正常业务拒答，不自动重试：单题只发一次请求，`response.status="refused"`；实际拒答独立于预期意图；缺生成上下文时忠实度 `context_missing`，不把问答记成失败。 | `test_qa_payload_retries_and_refusal`、`test_ten_cases_retry_only_failure` |
| E08 | 出站捕获 `POST /api/v1/qa/answer`。 | 请求体只能是 `question`、`kb`、`top_k`；不得出现 `ground_truth`、`reference_chunk_ids`、标答备注、前题历史或凭据；请求头中的密钥不入库、不回显。 | 新增 E06 用例；`test_qa_payload_retries_and_refusal`、`test_answer_to_judge_boundaries_and_dashboard` |
| E09 | 对 `POST /runs/{run_id}/retry` 传不同 `case_ids` 与 `operation_id`。 | 只允许最终失败题；选成功、跳过（多轮）、`pending_check`、运行中仍有待执行题、无失败题均 `409`；同号同参返回原组；不同参数复用同号 `409`；重跑不重复计数，旧尝试保留。 | `test_ten_cases_retry_only_failure`、`test_ambiguous_read_timeout_not_replayed`、`test_resolve_receipt_while_retrying_only_failed_case` |
| E10 | 问答成功但裁判仅失败，再尝试触发重跑。 | 不允许重发问答：没有最终执行失败题时 `retry` 返回 `409`；裁判失败只影响对应指标。 | `test_answer_to_judge_boundaries_and_dashboard` |
| E11 | 超时/断连后无法确认是否送达。 | 第一次即记 `pending_check`，计入剩余数，不自动重放；批次仍为 running；看板详情返回 `409`。 | `test_ambiguous_read_timeout_not_replayed`、`test_disconnect_requires_confirmation_before_retry` |
| E12 | 启用 `QA_IDEMPOTENT=true` 时同组重试。 | 每次请求 `X-Request-ID` 唯一，同组复用 `Idempotency-Key`；不携带旧会话 Cookie；有明确结果的重试仍按最终尝试汇总。 | `test_safe_read_timeout_does_not_carry_session` |

---

## 9. `pending_check` 核验回执

| 编号 | 输入与操作 | 预期与判据 | 自动化证据 |
| --- | --- | --- | --- |
| K01 | 生成 `pending_check` 后直接 `GET` 批次看板或选择该题重跑。 | 批次详情 `409`，直接重跑 `409`；`pending` 包含 `pending_check`，不能绕过核验。 | `test_ambiguous_read_timeout_not_replayed`、`test_resolve_receipt_while_retrying_only_failed_case` |
| K02 | `decision="processed"` 补录同一次请求的完整回执。 | `200`；题目成功；沿用原批次裁判设置；保留原始尝试；`request_id` 仍为当前 B；相同核验重复提交 `409`。 | `test_resolve_receipt_while_retrying_only_failed_case`、`test_resolve_receipt_judged_once` |
| K03 | 幂等重试的外层当前请求 B 收到首次请求 A 的缓存回执。 | 仅同运行、同题、同重试组、请求内容一致且创建时启用幂等时接受；外层 B 与回执内 A 分别保留；跨组或未知 A `422`；过期 A `409`。 | `test_resolve_cached_receipt_from_same_idempotent_group`、`test_reject_receipts_outside_current_group`、`test_non_idempotent_resolution_requires_current_request` |
| K04 | `decision="not_received"`，不附回执。 | 返回 `200`，该题转 `failed` 后才允许重跑；核验本身不再发问答请求。 | `test_disconnect_requires_confirmation_before_retry` |
| K05 | 回执中的版本、阶段、题号、请求号、引用或证据与冻结清单冲突，或引用未知/跨库编号。 | `422` 保留 `pending_check`；未知/过期块记 `unknown_or_stale_chunk`，不评分、不混算；普通引用 `id` 不当作知识块编号。 | `test_citation_details_checked_against_frozen_kb`、`test_reject_receipts_outside_current_group` |
| K06 | 传入过期的请求号、重复核验，或批次/裁判配置已变化。 | 过期/重复 `409`；启用裁判时原配置变化或批次仍在执行，补录 `409`；核验只在全部题目结束后供看板读取。 | `test_resolve_receipt_while_retrying_only_failed_case`、`test_reject_receipts_outside_current_group`、`test_resolve_receipt_judged_once`（裁判配置变更及并发补录） |

---

## 10. R2 人工复核

| 编号 | 输入与操作 | 预期与判据 | 自动化证据 |
| --- | --- | --- | --- |
| V01 | 用明细 `score_refs` 的 `score_id`/`revision` 提交 `POST /reviews`。 | `201`；人工意见追加保存；原 `scores`、`judge`、`ragas` 分数不被覆写；`GET /reviews?score_id=...` 与明细 `reviews` 一致。 | `test_judge_tool_dashboard_and_reviews` |
| V02 | 提交旧 `revision`，或评分产生新修订后再次提交旧号。 | `409`；不写入；提示刷新后重试。 | `test_judge_tool_dashboard_and_reviews` |
| V03 | 对同一 `score_id` 和有效 `revision` 先后提交“不同意”和“同意”，产生新修订后再用旧号提交。 | 两次有效提交均为 201，编号不同。回查与明细中的两条意见内容完整、顺序相同且时间不倒序。`scores`、`judge`、`ragas` 不变。旧号返回 409，仍保留原两条记录。 | `test_judge_tool_dashboard_and_reviews` |

---

## 11. R2 看板：雷达图、场景分组与前端联调

后端合同：`scenarios` 固定为 `direct`（含 `single_hop`）、`multi_hop`、`refusal`、`coreference`；空分母保持 `null`；`radar` 顺序为 `recall / precision / faithfulness / relevancy`；实际拒答独立于预期拒答；整批 `metrics` 与未筛选前端汇总口径一致。前端仍用逐题 `scores` 做筛选，用整批 `metrics` 校对未筛选结果。

| 编号 | 验收动作 | 预期与判据 |
| --- | --- | --- |
| R2-F01 | 打开 R2 汇总页，切换批次与筛选条件。 | 四指标雷达图显示 `Recall@k`、`Precision@k`、`Faithfulness`、`Relevancy` 与有效题数；缺上下文、裁判失败、未评分、不适用、数据缺失都不得绘成 `0`；无基线轮次标“无基线”。 |
| R2-F02 | 查看四类场景柱状对比并点击某一场景。 | 场景键与后端一致；点击后题目列表、雷达图有效分母与筛选条件同步；切换回全部后恢复整批口径。 |
| R2-F03 | 使用低分、失败、拒答与场景筛选。 | 低分当前口径为任一有效指标 `< 0.5`；缺失/失败/不适用不参与低分阈值；低分筛选结果与列表一致。 |
| R2-F04 | 打开逐题明细的裁判与 RAGAS 区，点击有据引文。 | `Faithfulness` 展示原子事实、`supported`、`context_index` 与 `quote`。定位时只忽略指定段内的空白差异，保留原文。空白引文、错段和数字变化均不能定位。`Relevancy` 展示 `0/0.5/1` 与理由。RAGAS 展示自研分、工具分、差值、版本与排除原因，工具空值保留为空。 |
| R2-F05 | 查看 `attempts`、`pending_check`、`failed` 与重跑入口。 | 显示历次尝试、状态、耗时、错误与核验结果；`pending_check` 时看板详情 `409` 有明确提示而非白屏；重跑只针对最终失败题，`202` 后尝试追加，`409` 有反馈，题数不重复。 |
| R2-F06 | 在明细提交人工复核，并用旧修订号重复提交。 | 提交后追加展示人工意见，原模型分保留；旧修订 `409` 提示刷新；查询回查一致。 |
| R2-F07 | 直接从明细返回列表，或切换筛选后进入明细再返回。 | 保留批次、场景、状态、拒答口径、上下文与搜索参数；列表、图表、雷达图和有效题数分母使用同一筛选上下文。 |
| R2-F08 | 未筛选与筛选后对比 KPI 文案。 | 未筛选显示“整批汇总”，筛选后显示“当前筛选子集”，不把子集均值冒充整批总分。 |

### 前端覆盖进度

[PR #36](https://github.com/garry7889/QualityGuardian/pull/36) 已合入 `develop` 的 `287aa7f`。[看板组件测试](../../frontend/src/views/__tests__/R2Dashboard.spec.ts)、[恢复测试](../../frontend/src/views/__tests__/BatchRecovery.spec.ts)、[汇总测试](../../frontend/src/views/__tests__/SummaryView.spec.ts)与[导航测试](../../frontend/src/views/__tests__/navigation.spec.ts)保留离线覆盖。

本机 HTTP 联调 **20/20 通过**。[原套件](../../frontend/qa/r1-http.spec.js)包含 H01–H10 和两项重跑恢复。[R2 专项](../../frontend/qa/r2-http.spec.js)的八个测试名称均以表中编号开头。按[复测记录](r2-qa-retest.md#复现命令)在仓库根目录运行 `python -B -m frontend.qa.run_http`，由[启动脚本](../../frontend/qa/run_http.py)创建独立数据库和合成批次。逐项预期、实测值及模拟边界见[验收矩阵](r2-qa-retest.md#r2-看板-http-验收矩阵)。真实 Q5 仍按第 13 节单独跟踪。

---

## 12. R2 双库迁移与全量回归

| 编号 | 操作 | 判据 |
| --- | --- | --- |
| M01 | 在干净 SQLite 测试库执行 `python -m backend.storage.migrate` 两次。 | 按顺序应用 `001_initial.sql`、`002_r2.sql`、`003_receipt_resolution.sql`；第二次无重复应用；`pytest backend/tests -q` 全绿。 |
| M02 | 在专用空 MySQL 8.0 数据库执行同一迁移与整库测试。 | 迁移记录同样包含 001/002/003；`judge_budget`、`receipt_resolution`、`score_review` 等 R2 表存在；同一套回归全绿；不得使用共享或生产库。 |
| M03 | 检查测试结束后的数据库。 | 仅写入合成题与合成批次；无密钥、原始凭据、真实用户资料或跨库业务数据；测试库可丢弃。 |

---

## 13. 首题 Q5 真实端到端联调（外部依赖）

| 编号 | 前置条件 | 验算内容 | 当前状态 |
| --- | --- | --- | --- |
| Q5-01 | T7-2 回传脱敏 `qa_q5.json` 和同次关联检索记录，私下核验 SSH 与授权访问条件。T7-1 提供同代次 170 条子块清单。 | 本地跑通通道与首题《FAQ》Q5（`kb:"it"`、`top_k:3`），核对 `decision`、64 位 T7-1 `retrieved_chunk_ids`、`citations`、`latency_ms`。按同一 `trace_id` 区分原始排名、候选和实际引用。仅保留脱敏验算结果。 | 待验。#40 已归档 T7-1 清单，核对结果见[复测记录](r2-qa-retest.md#q5-联调准备)。仍待 T7-2 两份回执及授权通道核验。 |

## 14. US26 问答业务指标补验

按 [J3 复现与复测](us26-acceptance.md#复现与复测) 运行[后端专项](../../backend/tests/integration/test_us26.py)与[看板 HTTP 套件](../../frontend/qa/r2-http.spec.js)。在第 12 节双库迁移基础上，确认 `004_us26_reviews.sql` 只应用一次。第 11 节原 20 项加本次 2 项共 22 项。

| 编号 | 输入与操作 | 判据 |
| --- | --- | --- |
| J3-01 | 回放 U01–U50，核对写入前后、重算及批次视图。 | 首字 850 ms，有效 1、未采集 49。答案 36/40，引用 4/5，拒答 9/10，误拒 2/40。四轴不变。 |
| J3-02 | 首字倒序 20 至 1 ms，追加首正文无时间戳、纯空白及断流各一题。 | P50 为 10，P95 为 19，有效 20，缺失 2。断流失败单列。不能借后文时间。 |
| J3-03 | 首字 0 ms、重复结束、负时间、乱序、结束后追加正文。 | 0 保留，重复结束只计一次。后三者返回 422。 |
| J3-04 | 缺记录、明确空引用、有引用无映射，另含空白回答。 | 三类各一题。引用判定分母 0，作答缺引 1，空白回答判错，其余待核。 |
| J3-05 | 重复引用、不同主张同引、无效编号强标支持、增删编号、冲突标签、并发修订、跨题写入。 | 支持 1/3，无效 1。错写整批拒绝。并发仅一次成功，保留历史，按最新修订重算。 |
| J3-06 | 应拒题分别缺依据不足声明、编造、直接作答。 | 拒答正确率 0/3，可答题误拒率无数据。 |
| J3-07 | 首次超时，另一题为不支持的指代题。仅重跑失败题。 | 首轮无分母，重跑后覆盖 1/2。旧尝试拒写，当前题只计一次。 |
| J3-08 | 模拟 T7-2 同步成功及待查后补录，均含总耗时 850 ms。 | 仅发原三个字段。首字有效 0、未采集 1，总耗时 850 ms。补录无额外问答。 |
| J3-09 | HTTP 看板核对整批，再筛选 U37、U41 及未核批次。 | 整批与接口一致。有效零显示 0%，空分母显示无数据，未核齐显示待核验。 |
| J3-10 | Q1 同一 B 块分别对应周期（支持）和类别（不支持）。修订时尝试漏项、重复周期或替换类别，再保留两项修改判定。 | 前三种返回 422，历史仍只有第 1 版，支持 1/2。完整修订返回 201，测试将周期改判为不支持后为 0/2。保留两版，运行、重算和看板一致。 |
| J3-11 | 同请求的首字、结束、总耗时分别为 850/900/100、850/900/875、850/缺失/100 ms。另测 850/900/1000、0/0/0、缺失/900/1000 ms。 | 前三组返回 422 且不创建运行。后三组合法，首字分别为 850、0、未采集，总耗时分别为 1000、0、1000 ms。 |
| J3-12 | `test_citation_boundary_with_identical_mock_and_qa_inputs` 对 Mock 与本地模拟 QA 分别输入相同的有效编号但原文不支持、未知引用、跨库引用、版本冲突四组数据。 | 首组均计错，无效对为 0。中间两组 Mock 映射后计错，QA 按 K05 整题排除。末组均排除。逐组核对[完成数、排除原因、引用分母与无效对数](us26-acceptance.md#引用对照结果)，重算与看板一致。 |

## 15. R3 实验、退步复测与报告导出

[复测结果与第二人抽检](r3-qa-retest.md) · [对比单测](../../backend/tests/unit/test_r3_comparison.py) · [接口测试](../../backend/tests/integration/test_r3_api.py) · [HTTP 与页面](../../frontend/qa/r3-http.spec.js)

### R3-F01　趋势与逐项交集（US19、US20、US21）

**独立手算。** `test_r3_qa_hand_calculated_intersections` 在对比层给定两轮评分记录。均选多跳，题号并集为 Q1–Q4。两轮请求上限均为 3，基线 A 计分 k 为 2，实验 B 为 3，所以 `common_k = min(2, 3) = 2`。排名中的 A、B、C 是知识块编号。先保留前两位，再去重，不能用第三位填补重复项。召回分母为去重参考块数，精确率分母恒为 2。

| 题号 | 参考块 | 基线原排名 → 去重结果 | 实验原排名 → 去重结果 | 召回 A → B | 精确 A → B |
| --- | --- | --- | --- | --- | --- |
| Q1 | A、B | A B C → A B | B B A → B | 1 → 1/2 | 1 → 1/2 |
| Q2 | B | 空数组 → 空集 | B C B → B C | 0 → 1 | 0 → 1/2 |
| Q3 | A、B | 缺排名 | A B C → A B | 排除 → 1 | 排除 → 1 |
| Q4 | A、B | B C A → B C | A B C → A B | 1/2 → 1 | 缺分 → 1 |

Q1 实验原生 k=3 时可命中两块，在共同位置只能命中 B。Q2 的空数组产生有效零分。Q4 人为移除基线精确率分值，即使有排名也不补分，用来验证一项缺分不会拖走其他指标。生成分由下表直接给定，不从检索结果推算。

| 题号 | 忠实度 A → B | 相关性 A → B |
| --- | --- | --- |
| Q1 | 1/2 → 1 | 1 → 1/2 |
| Q2 | 1 → 缺上下文 | 0 → 1/2 |
| Q3 | 1 → 1/2 | 1/2 → 0 |
| Q4 | 0 → 1/2 | 1 → 裁判失败 |

每项只在其共同有效题内分别求均值，差值为 B 减 A。单测逐题核对分数、排除侧与原因，再核对均值和差值。

| 指标 | 共同有效题 | 排除题及原因 | 基线均值 | 实验均值 | 差值 | 有效 + 排除 |
| --- | --- | --- | --- | --- | --- | --- |
| Recall@2 | Q1、Q2、Q4 | Q3 基线 `missing_ranking` | (1+0+1/2)/3 = 1/2 | (1/2+1+1)/3 = 5/6 | +1/3 | 3+1=4 |
| Precision@2 | Q1、Q2 | Q3 基线 `missing_ranking`，Q4 基线 `missing_score_value` | (1+0)/2 = 1/2 | (1/2+1/2)/2 = 1/2 | 0 | 2+2=4 |
| Faithfulness | Q1、Q3、Q4 | Q2 实验 `context_missing` | (1/2+1+0)/3 = 1/2 | (1+1/2+1/2)/3 = 2/3 | +1/6 | 3+1=4 |
| Relevancy | Q1、Q2、Q3 | Q4 实验 `judge_failed` | (1+0+1/2)/3 = 1/2 | (1/2+1/2+0)/3 = 1/3 | −1/6 | 3+1=4 |

**控制变量和排除反例**使用独立的接口输入。

| 自动化用例 | 操作与期望 |
| --- | --- |
| `test_trends_common_cut_and_independent_judge_exclusions` | 只改变 top-k，检查趋势及配置接口。实验缺上下文，忠实度有效数 0、均值为空。相关性仍可比，差值 −0.5。实验单轮召回为 1，共同 k 下为 0.5。仅选拒答时无交集。 |
| `test_relabel_by_source_and_case_and_warn_multiple_changes` | 分块 512 改为 256，同时打开重排，需警告多项变化。Q1 位置锚点一致，改用新块 X、Y 后召回增加 0.5。Q2 锚点不同、Q3 缺锚点，均记 `anchor_unaligned`。Q4 改题干记 `case_changed`。检索 1+3=4，`cross_granularity=true` 时仅两项检索为 `observation_only`。 |

### R3-F02　归因和退步三轮复测（US27、US28）

`test_attribution_requires_evidence` 以 A、B 为参考块，k=2，默认已确认版本、正常作答且相关性为 0.5。`test_no_omission_inferred_from_refusal_or_missing_evidence` 检查证据不足时不能推断漏答。

| 排名与入模证据 | 预期归因和反例 |
| --- | --- |
| 缺排名，或仅命中 A 且上下文为空白，或未确认版本 | `insufficient_evidence`。即使少了 B，也先处理证据不足。 |
| 排名 [A] 或 []，有非空上下文 | `retrieval_miss`。空排名与缺排名不同。 |
| [A,B]，正文只定位到 A | `context_lost`。即使引用列出 B，也不能代替实际入模正文。 |
| [A,B]，两段正文均可定位，B 仅有换行差异 | `generation_omission`。换为拒答或相关性未运行时回到 `insufficient_evidence`。 |

`test_retest_subset_idempotency_three_verdicts_and_frozen_scores` 另建四道参考块均为 A、B 的题。基线 k=2，均返回 [A,B]。实验 k=3，Q1–Q3 返回 [A,C,B]，Q4 保持 [A,B]。共同位置为 2，按召回筛选只得到前三题。

| 题号 | 复测排名 | 召回 A → B → R | 期望 |
| --- | --- | --- | --- |
| Q1 | [A,B] | 1 → 0.5 → 1 | `recovered`，恢复至基线即可 |
| Q2 | [C] | 1 → 0.5 → 0 | `still_regressed` |
| Q3 | 缺排名 | 1 → 0.5 → 无分 | `incomparable`，保留缺值 |
| Q4 | 不执行 | 1 → 1 → 无 | 未退步，强选返回 409 |

- 同一复测操作号重提相同内容返回同一运行，改筛选后复用该号返回 409。成功题走普通 `/retry` 返回 409。按全部指标重复选择 Q1 时只执行一题，返回两项判定。复测前后逐一读取 A、B 与实验快照 E，内容不变。
- `test_retest_cap_conflict_keeps_measured_score_and_history` 验证反例。三轮分值 1 → 0 → 1，复测生效 top-k 从 1 漂移到 3，保留实测 1，因 `configuration_conflict` 仍判不可比。

### R3-F03　脱敏报告（US22、US23）

[HTTP 首条用例](../../frontend/qa/r3-http.spec.js) 固定同一快照核对页面、JSON 与 Word。Q1 参考块为 A、B，基线 [A,B,C]、实验 [B,C,A]，共同 k=2。两项检索均为 1.000 → 0.500，差值 −0.500，共同 1、排除 0。裁判关闭，两项生成均无分，共同 0、各排除 1。核对配置、多因素警告、限制与结论。后端 `test_export_safe_projection_and_word_table` 另向输入及复核备注写入合成标记，扫描全部压缩包成员和 JSON。任一标记泄露或缺值变成 0.000 均失败。详见[报告验算](r3-qa-retest.md#报告验算)。
