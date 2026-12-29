# 质量卫士 R3 后端

本地评测从 JSON 草稿开始。发布时固定题目、索引版本和证据，运行时默认按题调用模拟适配器，每次尝试独立保存请求、响应和四项评分。前端只需保存返回的运行号即可回查进度、汇总与原文。

## 安装与启动

以下命令在仓库根目录用 PowerShell 7 运行。实测环境为 Windows、Python 3.12.15、uv 0.13.3。首次安装需要下载依赖。完成安装后，运行 Q1 全程无需网络、模型或上游服务。

```powershell
uv venv --python 3.12 backend/.venv
$py = '.\backend\.venv\Scripts\python.exe'
uv pip sync --python $py backend/requirements.txt
uv pip check --python $py
```

### 选择数据库

- 无需配置即可使用本地 SQLite，默认文件为 `backend/guardian.sqlite3`。此模式便于前端和 QA 断网复现。
- 组内集成使用 MySQL 8.0（实测 8.0.31）。先准备独立空库和对该库有建表、读写权限的账号。在本机复制 `backend/.env.example` 为 `backend/.env`，启用 MySQL 的 `DATABASE_URL` 并替换示例内容。密码中的特殊符号需 URL 编码。使用本地 MySQL 的 caching_sha2_password 时，可将 `MYSQL_PUBLIC_KEY` 指向已核实的服务端 **公钥** public_key.pem。不要上传配置或密钥。进程环境变量优先于文件。
- 升级代码或换库后先迁移。`003_receipt_resolution.sql` 新增回执核验表，`004_us26_reviews.sql` 新增业务判定表。已有 002 或 003 的库也需要执行下方迁移命令。迁移按数据库类型和文件名排序执行，已记录的版本自动跳过。MySQL 的 ID 列继承表级 utf8mb4_0900_bin，SQLite 使用默认 BINARY。请在同一目录下启动单进程服务。

```powershell
$py='.\backend\.venv\Scripts\python.exe'
& $py -m backend.storage.migrate
if($LASTEXITCODE){throw 'migration error'}
& $py -m uvicorn backend.main:app --host 127.0.0.1 --port 18011
```

打开 `http://127.0.0.1:18011/docs` 可查看交互接口，离线可直接使用下方命令或 `/openapi.json`。默认允许前端来源 `http://localhost:5173` 和 `http://127.0.0.1:5173`。设置 `FRONTEND_ORIGIN` 后只允许指定来源，复制了 `.env.example` 时请核对主机名。此版本面向本机的脱敏测试数据，未实现平台鉴权，不对公网开放。Ctrl+C 停止服务。

## 用 Q1 跑一轮

在第二个 PowerShell 7 窗口进入仓库根目录。先查看 [Q1](../examples/evaluation/case.json) 和 [子块 A、B](../examples/knowledge/chunks.json)，确认类别和周期都有证据后执行。脚本只对这条已核对的样例确认多跳证据，不自动排除异常题。

```powershell
$ErrorActionPreference='Stop'
$base = 'http://127.0.0.1:18011'
function Send-GuardianJson($path, $json) {
    Invoke-RestMethod -Method Post -Uri "$base$path" -ContentType 'application/json; charset=utf-8' -Body $json
}
$row = Get-Content -Raw -Encoding UTF8 examples/evaluation/case.json
$draft = Send-GuardianJson '/datasets/import' "[$row]"
$version = Send-GuardianJson "/datasets/$($draft.draft_id)/publish" '{"confirm_multi_hop":true}'
$payload = @{dataset_version_id=$version.dataset_version_id; k=3; ranking_stage='post_rerank'} | ConvertTo-Json
$run = Send-GuardianJson '/runs' $payload
$url = "$base/runs/$($run.run_id)"
for ($i=0; $i -lt 50; $i++) {
    $result = Invoke-RestMethod $url
    if ($result.status -eq 'completed') { break }
    Start-Sleep -Milliseconds 100
}
if ($result.succeeded -ne 1) { throw 'Q1 未完成，请检查服务日志' }
$result.metrics | ConvertTo-Json -Depth 5
Invoke-RestMethod "$url/cases/Q1" | Select-Object case_id, request_id, hits, missed, judge_status
```

预期请求号为 `mock-001`，排名 B、C、B，命中 B、遗漏 A。召回率 0.5，精确率 1/3。忠实度和相关性的分值为空，状态 `not_run`。重启服务后，仍可用相同的运行号请求 `GET /runs/{run_id}?recompute=true`，只用本地版本、尝试快照及 k 复算，无需重新导入。

## 前后端约定

| 方法与路径 | 输入 | 返回或错误 |
| --- | --- | --- |
| POST /datasets/import | UTF-8 题目数组，默认使用示例分块。自带清单时传对象 `{"cases":[…],"chunks":{…}}` | draft_id、total、valid、有效题的 scenario_counts、errors、requires_review。row 从 1 起，指向原始数组元素。 |
| POST /datasets/{draft_id}/publish | 传 `{}` 尝试发布。核查错误后可明确传 `exclude_invalid: true`。未提供要点映射的多跳题需 `confirm_multi_hop: true` | 未确认、无有效题返回 409。成功返回 dataset_version_id、count、index_version、excluded_rows。重复发布返回同一结果。 |
| POST /runs | dataset_version_id、可选 k（1–8，默认 3）、ranking_stage（默认 post_rerank）、operation_id 和 responses | 202 返回 run_id 及配置。相同操作号重复提交同一输入复用原运行，改变阶段等参数或使用未发布版本返回 409。省略操作号会生成新号。 |
| GET /runs | 运行列表 | 返回 `{"items":[…]}`，按创建时间倒序列出运行中的批次和已结束批次。每项包含 run_id、dataset_version_id、index_version、ranking_stage、k、total、pending、processed、status 和 created_at 等，不带明细。 |
| GET /runs/{run_id} | 可选 recompute=true | status、total、processed、succeeded、failed、pending、skipped、refused、metrics 和 cases。按题计数，refused 属于成功子集。completed 表示已结束，仍需检查 failed。 |
| GET /runs/{run_id}/cases/{case_id} | 按原题号区分大小写 | 题目和标答、attempt_id、request_id、request、response、scores、error、hits、missed 和 evidence。未知资源返回 404。 |
| GET /api/v1/evaluation/batches | 看板批次列表 | 返回 `{"items":[…]}`，仅列已结束批次，按创建时间倒序。空列表返回 `{"items":[]}`。 |
| GET /api/v1/evaluation/batches/{batch_id} | batch_id 取 run_id | 返回批次元数据、metrics、cases、chunks、source_file 和 source_text。未结束返回 409，未知批次返回 404。 |

### 看板 HTTP 联调

先按上节生成 Q1 运行。使用已包含前端工程的工作目录，在 `frontend/` 安装锁定依赖后启动 Vite。

```powershell
$env:VITE_DATA_SOURCE = 'http'
$env:VITE_API_BASE_URL = 'http://127.0.0.1:18011'
npm run dev
```

打开 Vite 输出的地址，用 `/?batch=<run_id>` 选中刚才的批次。核对 1 道有效题、召回率 0.500 和精确率 0.333。进入 Q1 明细，应看到命中 B、遗漏 A，忠实度和相关性均未评分。依次回查 A、B 原文，再返回汇总，批次和分母保持不变。

当前看板用批次接口一次读取所有题目，根据 `case.case_id` 定位明细。按需加载时，先从 `GET /runs` 获取运行号，读取 `GET /runs/{run_id}` 的 metrics 和题目摘要，点击后再取单题明细。两种方式共用同一运行号和评分记录。字段、异常状态和样例见[看板数据约定](../docs/development/contract.md#看板数据约定)。

### 导入和模拟响应

- 题目结构参见 Q1。case_id 在版本内唯一并区分大小写，单独的 `.` 和 `..` 会被路径规范化，导入时返回 `case_id:dot_segment`。问题、标答不得为空。kb 默认 it。history 为有序文本数组，指代题必填。
- 每题必须提供 reference_chunk_ids。refusal 表示预期无证据拒答，必须显式传 `[]`，非空报 `refusal_with_references`。single_hop、multi_hop 和 coreference 均需非空参考。按行报告题号和错误，默认阻止发布。
- 清单结构参见 chunks.json，每个 children 元素可补充从 1 起的 line。只接受对应版本的子块。引用去重后，多跳题至少两块，可附 `"point_evidence":{"类别":["A"],"维护周期":["B"]}`。校验覆盖关系，语义仍需人工复核。R1 只发布离线测试版本。修正后重新导入会产生新 ID，原版本不变。
- responses 是[模拟响应](../examples/qa/response.json)的数组，按 case_id 绑定，每题一个唯一 request_id。status 取 answered 或 refused。省略 responses 时仅为示例 Q1 读取默认响应。显式传 `[]` 时各单轮题记 `missing_fixture`。
- 每次运行固定一个 ranking_stage。测试重排前排名可传 `pre_rerank` 及对应响应。版本不符记 `index_version_mismatch`，阶段不符记 `ranking_stage_mismatch`。保留原响应，冲突题不参与均值。未记录阶段的旧批次按 Q1 默认阶段重新核对，保留原始记录。
- 运行失败原因记录在题目 error 中。默认未启用裁判，包括问答失败在内，faithfulness 和 relevancy 始终为 `not_run`，分值为 `null`。有效响应中 generation_context 缺失、为 null 或空数组时，仅 faithfulness 的 reason 为 `context_missing`，relevancy 保持 `judge_disabled`。
- 单题 scores 下各指标独立返回 status、value、reason。汇总 metrics 的 recall、precision、faithfulness、relevancy 各有 mean 和五类数量。valid 包含有效零分（zero 是其子集）。missing、not_applicable、failed、not_run 不入分母。无有效值时 mean 为 null。成功返回空排名为零分，缺排名为 missing。预期无证据拒答空参考优先记 not_applicable。
- 使用进程内后台任务，按题事务落库。进程中断后未完成的题保留 pending，不自动重发。

### T7-2 适配边界

`backend.adapters.qa.answer(client, query)` 接收配置好服务地址和授权的 httpx.AsyncClient 以及严格的 Question。只向同步 `POST /api/v1/qa/answer` 发送 question、kb、top_k。ANSWER / INSUFFICIENT 分别映射为 answered / refused。仅使用 retrieved_chunk_ids 作排名，引用独立保留。latency_ms 是总耗时。非 200 抛出独立错误码。未返回的版本、阶段与上下文不猜测，pending_context 表示忠实度暂不可评。真实适配器已接入执行器，当前用模拟传输验证。真实联调条件见[三组确认记录](../docs/collaboration/README.md)。

### R2 问答业务指标（US26）

在仓库根目录运行 `& $py -m scripts.check_us26`。脚本在临时 SQLite 库中导入并发布合成题，通过本地 API 运行、登记核验结果并校对汇总、重算和看板。输出含有效数、未采集数、分子和分母。脚本退出即清理临时库，无需配置密钥或启动服务。

已有批次可用 `GET /runs/{run_id}` 查 `business_metrics`，按单题明细中的 `attempt_id` 和 `business.revision` 向 `POST /runs/{run_id}/business-reviews` 提交脱敏核验记录，刷新看板查看结果。适配器只向 T7-2 发送原三个字段。同步总耗时与首字分别统计。参见[接口与核验示例](../docs/development/contract.md#us26-问答业务指标)和[补验记录](../docs/development/us26-acceptance.md)。

## R2 操作说明（#25）

### 启用裁判和复算

先按上文安装、执行迁移并发布样例。首次配置可复制 `backend/.env.example` 为 `backend/.env`，已有文件只补缺项。填写 `DEEPSEEK_API_KEY`，检查 `DEEPSEEK_BASE_URL`、`DEEPSEEK_MODEL=deepseek-chat` 和 `DEEPSEEK_TIMEOUT`（秒），重启服务。默认 `judge=false`，即使本机有密钥也不会调用裁判。仅向获准的服务发送合成题或已授权脱敏材料。勿提交配置、数据库及原始回执。

以下是独立校准题，复用 Q1 的题面和版本，另给模拟回答和实际入模文本。**启用后会产生模型费用**。先确认预算，在完成上文 Q1 的同一终端执行。使用固定操作号，重复查询不会再次扣费。更换题集或修改输入要换操作号。

```powershell
$fixture = Get-Content -Raw -Encoding UTF8 examples/qa/response.json | ConvertFrom-Json
$fixture.answer = 'QG-1 属于甲类设备。QG-1 每 90 天维护一次。'
$fixture.generation_context = @('设备登记记录显示，QG-1 属于甲类设备。')
$fixture.request_id = 'calibration-01'
$body = @{ dataset_version_id = $version.dataset_version_id; operation_id = 'r2-cal-01'
           judge = $true; responses = @($fixture) } | ConvertTo-Json -Depth 8
$cal = Send-GuardianJson '/runs' $body
$calUrl = "$base/runs/$($cal.run_id)"
do {
    Start-Sleep -Seconds 1
    $summary = Invoke-RestMethod $calUrl
} while ($summary.status -eq 'running' -and !$summary.pending_check)
$detail = Invoke-RestMethod "$calUrl/cases/Q1"
$detail | Select-Object scores,judge,ragas,score_refs | ConvertTo-Json -Depth 8
Invoke-RestMethod "$($calUrl)?recompute=true" | Select-Object metrics,radar,ragas
```

2026-12-29 的单题实测使用上述合成内容，另设题号 CAL-25。请求模型 `deepseek-chat`，4 次回执均标识为 `deepseek-flash`。回答覆盖两个诉求，相关性 1。上下文只支持设备类别，维护周期没有依据。自研忠实度与 RAGAS 0.4.3 各 1/2，差值 0。重开后按落库证据复算一致。此结果只验证调用链，提示词与量表校准仍由 PO 抽查。原始 Q1 默认未评分。

- 单题明细的 `judge_config` 包含模型参数、提示词、依赖摘要和 RAGAS 版本。`judge_trace` 保存每步实际消息、输出或安全错误码、回执模型和用量。复算读取已保存的事实、相关性量表输出与 RAGAS 逐条判定，重算原始修订的分数，不重发推理请求。相关性按 0、0.5、1 计分，区分合理拒答和编造。自研忠实度按有据事实数除以总数，支持项必须在相应上下文定位到逐字原文。
- 缺实际上下文时忠实度为 `failed/context_missing`，相关性独立执行。没有可核查事实时为 `not_applicable/no_facts`。裁判调用或格式失败记 `failed/judge_failed`，均不进入有效分母。工具无分保持 null，`ragas.delta` 仅在双有效时取工具分减自研分。运行摘要、单题明细、看板和复算均取同一次尝试的最新忠实度修订。修订无效时保留工具原分，配对数不增加，差值为空，排除原因见 `exclusion`。工具步骤使用锁定的 `ragas.metrics.collections.Faithfulness.ascore`，不走额外的 SDK 重试或遥测。
- `RUN_CONCURRENCY` 限制单批并发 1–3。`JUDGE_RETRIES` 是每题两项裁判和工具共享的重试次数（0–2），仅重试超时、输出不完整或校验失败。`JUDGE_FAILURE_LIMIT` 默认连续 3 次异常熔断本批后续模型请求，401/403 立即熔断。
- R2–R3 需共用计费数据库。数据库迁移不会重置余额。每次调用按 UTF-8 输入字节数加 1024 余量与 `JUDGE_MAX_TOKENS` 预留，原子检查 `JUDGE_BUDGET_CNY`（至多 50 元）。收到用量后按输入、输出 token 和配置的每百万 token 费率结算，计数单位为百万分之一元。缺用量或超时保留预留。通过 `SELECT used_micro FROM judge_budget WHERE id=1` 核对。示例费率是保守估算，使用前核实覆盖实际价格，另在服务商设置消费限额。跨库、其他程序调用和费率变化不在本地计数内。

### T7-1 清单和独立检索

`POST /datasets/import` 保留 R1 的两种输入。真实运行用 `{"cases":[...],"chunks":{"index_version":"snapshot-01","rows":[...]}}`。题目使用上文 Row 字段且 index_version 一致。支持 direct 及旧名 single_hop。导入前将导出文件转换为 JSON 行，逐行包含 kb_id、doc_id、generation、chunk_id、parent_id、content、content_hash，另可附 heading_path、page、source。对照[11 份文档快照](../docs/collaboration/snapshots/t7-1-11docs-version-health-2026-12-28.json)核验各文档代次与数量、170 条不重复子块、64 位小写十六进制编号、父子分离及题目分库。保留正文与来源哈希，原始哈希计算口径由 T7-1 核对。旧版本不得换入新代次内容。草稿中未映射的 null 参考块不能发布。

配置 `KNOWLEDGE_BASE_URL` 与对应分库的 `KNOWLEDGE_IT_API_KEY`、`KNOWLEDGE_TRAVEL_API_KEY` 或 `KNOWLEDGE_PEOPLE_API_KEY`。向本服务 `POST /knowledge/retrieve` 提交 `{"dataset_version_id":"D1","kb":"it","query":"整机质保期是多久？","mode":"hybrid","top_k":3}`。适配器用 X-API-Key 调用 `/api/v1/retrieve`，threshold 固定为 null。返回请求号、独立排名和上游状态码。按 T7-1 Q7 仅重试 429 和明确的 502 EMBEDDING_FAILED，最多三次。此原始顺序不混入 T7-2 候选，不能用作生成上下文。

### T7-2 执行、重跑与复核

- 接通已核验的 SSH 本地转发后设置 `QA_BASE_URL` 和 `QA_API_KEY`。运行请求 `{"dataset_version_id":"D1","adapter":"qa","k":3,"operation_id":"run-01"}`，可另加 `judge:true`。真实模式只接受已发布的 T7-1 清单，默认阶段为 post_rerank。双方约好共同截断阶段后可传 final，每条回执必须显式确认 final。真实运行不得混入模拟响应。每次只向 T7-2 发送 question、kb、top_k。单题明细保留原始 trace_id 与本次 request_id。按方案 A 逐个核对 `retrieved_chunk_ids`、`cited_chunk_ids` 和 `citations[].chunk_id` 的分库及冻结清单。任一未知或跨库编号记 `unknown_or_stale_chunk`，不评分。`index_check` 标明核对依据，空结果为 no_ids。看板的阶段和版本取该批配置，未经回传的字段在明细原响应中仍为空。
- `QA_TIMEOUT` 默认 30 秒，`QA_RETRIES` 默认 2。明确未送达的超时分别退避 1、2 秒，第三次仍超时则失败。收到非 200 或响应格式校验失败时直接记失败。INSUFFICIENT 作为正常结束的实际拒答，单列且不重试。读写超时、断连或协议中断时可能已送达，默认记 `pending_check`，计入剩余数，禁止直接重放。仅在对方确认可按 Idempotency-Key 去重后才可设置 `QA_IDEMPOTENT=true`，此时同组重试使用相同操作号，每次请求号唯一。即使开启去重，同组超时重试耗尽仍未能确认送达情况时，也要先核验再换组。当前不支持多轮，含历史的题单列跳过。
- 离线演练时给 `POST /runs` 传 `"mock_timeouts":{"Q1":3}`。首组将连续超时。没有题目正在执行时可调用 `POST /runs/{run_id}/retry`，传 `{"operation_id":"retry-01","case_ids":["Q1"]}`。省略 case_ids 时选全部最终失败题。待核验题不能选中，但不阻塞其他失败题重跑。沿用原配置，保留旧尝试。只统计最终结果，不能从上次响应补排名。执行成功但模型评分失败的题也不能重发问答。
- 对 `pending_check`，用单题明细的 `request_id` 和同组 `operation_id` 与 T7-2 核对。取得脱敏证据编号后调用 `POST /runs/{run_id}/cases/{case_id}/resolve`。已处理时用 `processed` 补录同一次请求的回执，按原设置评分，开启裁判的批次可能产生模型费用。只有确认该操作未受理时才用 `not_received` 转为失败，再显式调用重跑。两种核验都不重发问答。无法确认时保持待核验。上游去重和回执核对方式仍需对接方确认。
- 如上游按幂等键返回首次请求 A 的缓存回执，而本次待核验请求为 B，补录时外层填 B，回执内保留 A。仅当运行创建时已开启幂等，且历史记录证明两次请求属于同一运行、同一题、同一重试组并且请求内容一致时才接受。补录示例见[核验回执](../docs/development/contract.md#核验回执)。T7-2 是否沿用首次请求号仍待确认。
- 从明细 `score_refs` 取评分编号和修订号，通过 `POST /reviews` 追加结论和备注。用 `GET /reviews?score_id=3` 查阅，旧修订写入返回 409。详见[看板协议与 JSON 样例](../docs/development/contract.md)。

## R3 实验、复测与报告

按上文安装锁定依赖，在仓库根目录运行 `python -m backend.storage.migrate`。SQLite 和 MySQL 均先执行 `004_us26_reviews.sql`（业务判定），再执行 `005_experiment_report.sql`（实验快照）。已有 R2 库会自动跳过已执行的脚本。导出使用 python-docx 1.2.0，服务端无需安装 Word。

若开发库曾以 004 编号创建实验快照表，直接执行同一迁移命令即可。005 沿用原建表语句及 `IF NOT EXISTS`，保留已有快照和旧迁移记录，补记新文件名。再次执行时会跳过 005，无需删表或手改 `guardian_migrations`。

模拟排名先按回执声明的候选上限截断，缺省时采用请求的 `top_k`，再按 `k` 计分。做单因素实验时也要固定问答超时、并发、重试和幂等设置。对比报告会列出这些设置的变化。按题复测遇到 409 `ambiguous_case_id` 时，请核对原始题号与报告题号，改用能唯一指定目标题的编号。

在实验报告里，Recall 和 Precision 的逐题归因与分数共用较小的计分 k。单轮明细和报告 trace 保留原始 k。复测时，系统按题核对实验和复测回执，保留有效实测分。即使分数回升，候选上限冲突也会得到 `verdict=incomparable`、`reason=configuration_conflict` 和 `conflicts=["top_k"]`。真实回执未确认上限时，原因是 `unconfirmed_top_k`。可执行以下命令复现 [Q1 两个边界案例](../docs/delivery/r3-experiments-api.md)。

```powershell
& $py -m pytest backend/tests/integration/test_r3_api.py -q -k "retest_cap_conflict or retrieval_attribution_follows"
```

按上文跑完 Q1 后，可在同一 PowerShell 窗口执行以下示例。两轮均使用本地回放，基线命中 A 和 B，实验命中 B。预期共同题数为 1，Recall@3 从 1 降到 0.5，生成项无分。复测默认回放实验响应，结果仍退步。

```powershell
$fixture = Get-Content -Raw -Encoding UTF8 examples/qa/response.json | ConvertFrom-Json
$fixture.ranked_chunk_ids = @('A','B','C')
$fixture.request_id = 'mock-base'
$start = @{ dataset_version_id=$version.dataset_version_id; responses=@($fixture) }
$baseline = Send-GuardianJson '/runs' ($start | ConvertTo-Json -Depth 8)
for ($i=0; $i -lt 50; $i++) {
    $batch = Invoke-RestMethod "$base/runs/$($baseline.run_id)"
    if ($batch.status -eq 'completed') { break }
    Start-Sleep -Milliseconds 100
}
$pair = @{ baseline_run_id=$baseline.run_id; experiment_run_id=$run.run_id }
$report = Send-GuardianJson '/experiments' ($pair | ConvertTo-Json)
$report.metrics.recall | Format-List
$url = "$base/experiments/$($report.experiment_id)"
Invoke-WebRequest "$url/report.docx" -OutFile (Join-Path $env:TEMP 'qg-r3.docx')
$selection = $pair + @{ experiment_id=$report.experiment_id; metric='recall'
    operation_id=[guid]::NewGuid().ToString(); case_ids=@('Q1') }
$testRun = Send-GuardianJson '/experiments/retests' ($selection | ConvertTo-Json)
for ($i=0; $i -lt 50; $i++) {
    $three = Invoke-RestMethod "$base/experiments/retests/$($testRun.run_id)"
    if ($three.status -eq 'completed') { break }
    Start-Sleep -Milliseconds 100
}
$three.items | Format-List
```

真实实验须先核对 T7-1 清单与 T7-2 生效参数。重建后可用服务端环境变量 `KNOWLEDGE_SNAPSHOT_FILE` 选择已复核的同结构健康快照，注明 `index_version` 和 `chunk_size`，重新导入并发布标注。默认沿用已归档的三库快照。不要将未脱敏日志写入快照。回放、离线嵌入及缺上下文的限制见 [R3 API 契约](../docs/delivery/r3-experiments-api.md)。

## 验证与依赖维护

```powershell
$py = '.\backend\.venv\Scripts\python.exe'
& $py -m pytest backend/tests -q
pwsh -NoProfile -File ./scripts/check-examples.ps1
```

默认每个集成测试使用独立的 SQLite 临时文件。复测 MySQL 时，将当前终端的 `R1_TEST_MYSQL_URL` 指向**专用测试库**，按需设置 MYSQL_PUBLIC_KEY，再运行同一条 pytest 命令。测试会迁移并写入合成数据，不清空已有表。不要使用共享或生产库。双库使用同一套回归测试。R2 测试替换外部 HTTP 请求，真实执行 RAGAS 的两步判定与分数计算。

仅在升级依赖时修改 requirements.in 并执行下列命令。Tortoise ORM 0.25.4 在本次 MySQL 验证中与 asyncmy 0.3.0 读取结果不兼容，当前锁定已验证的 0.2.18。

```powershell
uv pip compile backend/requirements.in --python $py --universal -o backend/requirements.txt --no-emit-index-url --no-header
```
