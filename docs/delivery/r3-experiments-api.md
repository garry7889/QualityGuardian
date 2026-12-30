# R3 实验与报告 API

本契约供看板、QA 和报告复核使用。运行与发布沿用 [R2 契约](../development/contract.md)，本机服务默认地址为 `http://127.0.0.1:18011`。先在仓库根目录运行 `python -m backend.storage.migrate`，确认已依次应用 `004_us26_reviews.sql` 和 `005_experiment_report.sql`，再按 [Q1 示例](../../backend/README.md) 验证完整流程。下文的 A、B、E、R 分别代表基线运行号、实验运行号、实验快照号和复测运行号，调用时替换为实际值。

## 1. 记录配置并读取趋势

- `POST /runs` 沿用题集、适配器和裁判参数。可分别指定 `top_k` 和 `k`，范围均为 1 至 8。前者控制向问答服务请求的候选数，默认跟随后者。后者决定检索计分位置，默认 3。真实请求仍仅发送 question、kb、top_k。
- `GET /experiments/trends?scenario=all` 返回 `{scenario, items}`。按创建时间、运行号升序排列已结束的运行。可用场景为 all、direct（包含 single_hop）、multi_hop、refusal、coreference。保留选中场景没有有效题的轮次。
- `GET /experiments/runs/A/config` 返回该轮全部场景的配置与统计。每轮有 run_id、created_at、dataset_version_id、index_version、config、total、failed、metrics。四个指标键为 recall、precision、faithfulness、relevancy。每项含 mean、valid、zero 和四种无效状态计数。无有效题时 mean 为 null，趋势断线。有效零分计入 valid。
- 保留 `GET /api/v1/evaluation/batches` 及 `GET /api/v1/evaluation/batches/A`。详情为 #42 提供 config、逐题 source_anchor 和 attribution。看板的 `cases[].scenario` 和 `cases[].case.scenario` 统一将 single_hop 显示为 direct。运行明细 `GET /runs/A/cases/Q1` 保留导入时的名称。完整的配置差异与限制取自两轮绑定后的报告。

看板若使用 `single_hop` 作为本地筛选键，调用趋势和实验接口时应传 `scenario=direct`。页面与导出请使用同一实验快照的 `warnings`、`limits` 和 `conclusion`，只比较 top_k、chunk_size 和 rerank 会漏掉运行策略变化。

| 配置项 | 核对依据 | 缺失和冲突处理 |
| --- | --- | --- |
| requested_top_k、top_k | 请求数与各成功回执的 `effective_config.top_k`。模拟模式未指定生效值时沿用本地请求数 | 真实模式未回传则未知。回执间不一致返回 null，和请求不符时保留实测值并记录 conflicts |
| chunk_size | 本地分块清单 `chunks.chunk_size` 或独立核验的 T7-1 健康快照顶层 chunk_size，取正整数 | 缺失为 null，不从块正文长度猜测 |
| rerank、service_version_ref | 同次回执的 `effective_config.rerank` 和 `service_version`。服务版本用摘要表示 | 开关须为布尔值。缺失或同轮不一致时为 null。按服务端登记的实验号和版本核实，不从排名阶段推断 |
| ranking_stage、adapter、judge_status | 冻结的运行设置 | 若双方约定 final，真实回执必须明确返回 final。默认 post_rerank 兼容既有回执 |
| policy、judge_limits、模型及依赖标识 | 保存的并发、超时、重试、预算、计费参数、模型及提示词摘要 | 不返回访问地址、提示词正文或凭据。offline_embedding 表示离线嵌入，unconfirmed_versions 统计未明确索引版本的成功响应 |

离线模拟可在每条 `responses[]` 中附加如下对象，真实模式只读取上游可选回执。该扩展尚待 T7-2 确认，不作为其已经支持该字段的证明。

```json
{"effective_config":{"top_k":3,"rerank":false,"service_version":"v2"}}
```

模拟回放先按每条回执的 `effective_config.top_k` 截断原始排名，未声明时用请求的 `top_k`。候选不足时不补齐。再按独立的计分位置 `k` 截取并去重。例如参考块为 [A, B]，排名为 [C, A, B]，请求 `top_k=1`、`k=3` 且未声明生效值时，只返回 [C]，Recall@3 和 Precision@3 均为 0。空数组计零，排名缺失不计分。真实回执保留上游返回的排名。

生效上限与请求不符、同轮上限不一致，或历史排名长度超过已知上限时，新对比会在 `config.conflicts` 中列出 `top_k` 并提示无法核实单因素变化。历史成绩和已经保存的报告保持不变。

## 2. 保存实验和独立交集

三项实验分别选用同一基线。向 `POST /experiments` 提交下列 JSON，成功返回 201 与整份报告。factor 可省略或取 top_k、chunk_size、rerank。scenario 默认 all。重复绑定会新建快照，读取原结论请保存返回的 experiment_id。

```json
{"baseline_run_id":"A","experiment_run_id":"B","factor":"top_k","scenario":"all"}
```

- baseline、experiment 保留各轮原生 k 的配置和统计。changed_factors 记录已确认的因素变化，unknown_factors 和 other_changes 分别列出未确认因素与其他配置漂移。多项变更时 `multi_factor_warning=true`，提示“多项变化，无法单独归因”。factor 仅用于核对计划，不覆盖生效参数。
- `other_changes` 逐项记录 `policy.timeout`、`policy.concurrency`、`policy.retries` 和 `policy.idempotent` 的变化。例如重排开启且超时从 30 秒改为 60 秒时，JSON 的 warnings 和 Word 的限制说明均列出超时前后值及多项变化提示。仅切换重排时不会触发多项变化提示。
- 场景筛选和跨版本对齐均将 single_hop 与 direct 视为同一场景。仅名称不同的单跳题可双向比较，题干或实际场景发生变化时记 case_changed。
- 先按场景取两轮题号并集。每题核对问题、标答、历史、场景和分库。换题集、索引或粒度时，须按新清单重新标注 reference_chunk_ids，在两版题目上分别填同一个非空 `source_anchor`。建议将原始文档标识和所有原文位置按固定顺序组成稳定字符串，例如 `D09#质保/第2段|D06#第2条`。人工负责核对位置与标注，服务校验锚点相等和版本内引用有效性。缺失或不等记 anchor_unaligned，旧块号不参与新版本匹配。
- metrics 下四项分别取两轮有效交集。每项有 baseline、experiment、delta（实验减基线）、count、cases 和 exclusions。每个 cases 元素含 case_id、两轮值、差值与归因。每条 exclusions 由 case_id 和 reasons 组成，原因按 baseline、experiment、alignment 分列。无交集时三项数值均为 null，count 为 0。
- 检索共同位置 `common_k = min(A.k, B.k)`。两轮 k 不同时，各按自己的排名先截取前 common_k 位再去重。分子为命中的不同参考块数，召回率分母为本版去重参考块数，精确率分母为 common_k。空排名计零，缺排名排除。若 `cross_granularity=true`，检索两项标记 observation_only，仅供观察，不可单凭检索升分判定改善。
- trace 提供各题两侧 attempt_id、评分修订号、实际返回条数、原文锚点标识和归因。授权人员可由运行号、原题号在 `GET /runs/A/cases/Q1` 核对对应尝试。用报告内每项 cases 分别复算均值与差值，勿使用整轮均值相减。

### 变化摘要与计分位置

新建对比时把 `change_summary` 一起写入快照。按 `changed_factors`、`other_changes` 的顺序去重，使用中文白名单，未识别键显示“其他配置”。两列均为空才显示“未检出已知配置差异”。裁判开关变化时只计一次，随启用而出现的模型、提示词、端点、依赖和限额不重复计数。两轮都开启裁判时仍比较这些配置。报告不会输出端点原文。

每轮保存的是解析后的值。仅当两轮分别满足 `requested_top_k == top_k == k` 且候选数无冲突，才将同时变动视为默认联动。显式传入相等值也按这个口径处理。生效数未知时不推定联动。以下基线均为 (3,3)，其余配置已知且不变。

| 实验轮 (top_k, k) | changed_factors | other_changes | common_k | 多项警告 |
| --- | --- | --- | ---: | --- |
| (5,1) | top_k | k | 1 | 有 |
| (5,3) | top_k | 空 | 3 | 无 |
| (3,1) | 空 | k | 1 | 无 |
| (5,5)，省略 top_k | top_k | 空 | 3 | 无 |
| (3,3) | 空 | 空 | 3 | 无 |

同一实验号的 HTTP 页面和 Word 直接使用已保存的摘要。对没有此字段的历史报告，仅翻译当时保存的两个变化列表，不补判警告或修改分数。若旧报告当时漏记了 k，需用原运行号重新绑定。离线样例用相同的联动与中文标签规则。

### 正式 50 题的导入与重标

在仓库根目录运行以下 PowerShell 命令。使用后端锁定依赖，保留默认归档健康快照。输出含题目、标答与原文，仅保存在本地临时目录中。

```powershell
$dir = Join-Path $env:TEMP ("qg-r3-" + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $dir | Out-Null
python -B -m scripts.check_t7_1 --output "$dir/formal.json"
if ($LASTEXITCODE) { throw "正式题集校验失败" }
python -B -m scripts.r3_local_chunks "$dir/local"
if ($LASTEXITCODE) { throw "本地重标失败" }
python -B -m pytest -q backend/tests/integration/test_r3_alignment.py
```

最后一条命令在测试库内实际调用导入、发布、运行和实验接口。手工复现时，在已迁移的隔离服务上把 `formal.json` 整份作为 `POST /datasets/import` 的 JSON 请求体。检查 `valid=total=50`、`errors=[]`、`requires_review=[]`，再用空对象 `{}` 调用 `POST /datasets/{draft_id}/publish`，应返回 50 题且 `excluded_rows=[]`。再次导入同一文件并发布，保留两个不同的题集号。用 `adapter=mock`、关闭裁判，按[复测记录](../development/r3-qa-retest.md)核对分母。

正式版锚点依赖原文位置，不含检索编号。可答题将有效证据的文档编号与定位排序去重，加上原文件 SHA-256 和标注摘录等信息的摘要。拒答题使用 `negative:` 前缀，记录邻近条款所在文档、核查主题、11 份原件摘要和查证依据，参考块始终为空。对齐前仍校验题干、标答、历史、场景、分库、索引和版本内参考块。

`local/import-160.json` 与 `local/import-96.json` 仅供本地模拟，分别按上面流程导入发布，固定 top_k=k=3、重排关闭。两套窗口在归档子块内独立切分。按原文和表头重新标注后才能比较，不能使用这些本地编号发起真实 QA。上游重新分块时，先取得同次生效参数、健康快照和完整清单，复核每份文档的代次。通过服务端 `KNOWLEDGE_SNAPSHOT_FILE` 指定已核验的快照并按新版证据重标，保留旧版本。不得把本地参数写入 T7-1 归档。

### 对比归因与原始记录

检索指标的 `metrics.recall.cases[]` 和 `metrics.precision.cases[]` 中，`baseline_attribution` 对应基线，`attribution` 对应实验。两侧的分数和归因均以 `common_k` 为准。退步清单、复测项和 Word 的典型案例使用这份结果。改善案例展示基线侧原因，退步案例展示实验侧原因。生成指标、单轮批次和 `trace` 仍按各自运行的原始 k 归因。旧实验快照保持原样，需要新口径时用同一对运行号重新绑定。

例如 Q1 的参考块为 [A, B]，基线 k=2，排名 [A, B]，实验 k=3，排名 [B, C, A]，两轮均使用样例上下文。共同位置为 2，实验只计 [B, C]。Recall@2 和 Precision@2 都从 1 降至 0.5，实验侧均为 `retrieval_miss`。单轮实验在第 3 位已命中 A，但入模文本中缺少 A 的正文，因此 `trace[].experiment.attribution` 仍为 `context_lost`。交换顺序后差值为 +0.5，漏检归到基线侧。

### 四类归因

缺少排名、实际生成上下文、参考证据或明确版本，执行失败或多轮单列时，优先记 insufficient_evidence。引用编号、独立检索结果和参考块正文都不能代替入模文本。证据具备时依次判断以下条件。

1. 前 k 位漏掉至少一个参考块，记 retrieval_miss。
2. 参考块命中但正文未在实际入模片段中定位，记 context_lost。核对正文时归一化连续空白。
3. 证据齐全且实际作答，相关性有效且低于 1，记 generation_omission。无充分依据时保留 insufficient_evidence，不从低精确率推断漏答。

## 3. 筛选退步题与复测

`GET /experiments/E/regressions?metric=recall` 返回 metric 和 items。metric 可为 all 或任一指标键。按题和指标保留共同有效且实验值严格低于基线的记录。同一题在多个指标退步只执行一次。

`POST /experiments/retests` 接受下列请求。建议使用 experiment_id 固定对照，省略时按两个运行号新建全部场景快照。省略 case_ids 时选中指定指标的全部退步题。

```json
{
  "baseline_run_id":"A", "experiment_run_id":"B", "experiment_id":"E",
  "metric":"all", "case_ids":["Q1"], "operation_id":"retest-001"
}
```

`case_ids` 可使用原始题号或报告中的脱敏题号。后端先在 B 的完整题集中核对每个编号是否唯一，再检查退步资格。同题重复选择只执行一次。任一编号同时指向不同题时，整批返回 409 `ambiguous_case_id`，不创建运行、不发起问答。请改用能唯一定位该题的另一种编号。

返回 202 与 `{"run_id":"R","experiment_id":"E"}`。相同操作号和请求重复提交返回同一运行。沿用 B 的发布题集、问答参数与裁判配置，检索按 common_k 计分。mock 可传新的脱敏 responses，未传时重放 B 的选定响应。qa 禁止注入，重新调用上游，启用裁判时会按原预算计费。普通 retry 仍只处理最终执行失败题。

轮询 `GET /runs/R` 至 status 为 completed，读取 `retest.items`，或查 `GET /experiments/retests/R` 的 `items`。每条结果含 case_id、metric、baseline、experiment、retest、verdict、reason 和 conflicts。页面按报告题号和指标读取 verdict。即使三轮都有数值，也可能不可比。待核验的问答按 R2 流程补录，核验后重新读取。复测不修改 A、B 或 E。

按题核对 E 中冻结的实验尝试与复测选中的尝试，含已核验回执。两次请求和生效上限均应与 B 的 `requested_top_k` 一致。A 的候选数可不同，计分位置仍为 `common_k`。同一题的冲突适用于其所有退步指标，同批其他题独立判定。

| 条件 | verdict | reason 与 conflicts |
| --- | --- | --- |
| 上限不符、排名超出请求上限，或两次均明确回传的重排开关、服务版本发生变化 | incomparable | `configuration_conflict`，列出涉及的 `top_k`、`rerank`、`service_version`，不输出服务版本原文 |
| 无冲突，但 qa 模式下 B 或 R 未确认生效上限 | incomparable | `unconfirmed_top_k`，空数组。mock 未声明时取本地执行的请求上限 |
| 缺少尝试、可用回执或有效分数 | incomparable | 分别为 `missing_attempt`、`missing_receipt`、`missing_score`，空数组 |
| 配置核对通过且三轮分数有效 | 达到或超过基线为 recovered，低于基线为 still_regressed | null，空数组 |

例如 Q1 排名固定为 [C, A, B]，k=3，基线和实验分别请求 3 和 1。复测仍请求 1，生效为 1 时 Recall@3 为 0，判定仍退步。若回执声明生效为 3，接口保留实测分 1，并返回以下字段。

```json
{"case_id":"Q1","metric":"recall","baseline":1,"experiment":0,"retest":1,
 "verdict":"incomparable","reason":"configuration_conflict","conflicts":["top_k"]}
```

## 4. 报告交付与异常

`GET /experiments/E/report` 读取保存的 JSON，`GET /experiments/E/report.docx` 下载同一快照生成的 Word。improvements 和 regressions 各选至多三道不同题，limits 包括共同有效题不足 5 道、缺上下文、离线模拟、非真实嵌入等限制。conclusion 与 Word 共用。页面与 Word 显示三位小数，统计使用未舍入值。按指标核对共同有效数加排除数应等于所选场景的题号并集大小。

导出保留系统生成的运行号与题集号、课程标准题号和可识别格式的索引版本。其他自由标识使用稳定摘要，同一标识可跨轮核对。报告不收录原始问题、回答、回执、上下文、认证头、连接信息、人工备注或日志。导出校验会解析表格并检查压缩包的全部成员。

| 状态 | 常见原因 | 处理 |
| --- | --- | --- |
| 404 | unknown_run、unknown_experiment、unknown_retest | 核对运行号、快照号与复测号 |
| 409 | run_in_progress、only_common_regressions、experiment_pair_mismatch | 等待完成，核对指定实验与退步清单 |
| 409 | ambiguous_case_id | 选用唯一的原题号或报告题号后重新提交整批 |
| 409 | operation_id_conflict、configuration_changed | 检查幂等请求，恢复原服务与裁判配置 |
| 422 | 两轮相同、非法参数、模拟回执重复或真实运行注入模拟数据 | 修正请求，保留原数据 |
| 503 | check_runner_configuration | 核对本地配置，勿把凭据放入请求或报告 |
