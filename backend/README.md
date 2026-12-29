# 质量卫士 R1 后端

本地评测从 JSON 草稿开始。发布时固定题目、索引版本和证据，运行时按题调用模拟适配器，每次尝试独立保存请求、响应和四项评分。前端只需保存返回的运行号即可回查进度、汇总与原文。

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
- 每次换库后先迁移。迁移按数据库类型和文件名排序执行，已记录的版本自动跳过。MySQL 的 ID 列继承表级 utf8mb4_0900_bin，SQLite 使用默认 BINARY。请在同一目录下启动单进程服务。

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
- 运行失败原因记录在题目 error 中。R1 未启用裁判，包括问答失败在内，faithfulness 和 relevancy 始终为 `not_run`，分值为 `null`。有效响应中 generation_context 缺失、为 null 或空数组时，仅 faithfulness 的 reason 为 `context_missing`，relevancy 保持 `judge_disabled`。
- 单题 scores 下各指标独立返回 status、value、reason。汇总 metrics 的 recall、precision、faithfulness、relevancy 各有 mean 和五类数量。valid 包含有效零分（zero 是其子集）。missing、not_applicable、failed、not_run 不入分母。无有效值时 mean 为 null。成功返回空排名为零分，缺排名为 missing。预期无证据拒答空参考优先记 not_applicable。
- R1 用进程内后台任务，按题事务落库。运行中断后尚未执行的题保留 pending，需用新操作号重跑。多轮题标 skipped / multi_turn_unsupported，不计入有效分。首轮未上线自动重试、断点恢复或模型裁判。

### T7-2 适配边界

`backend.adapters.qa.answer(client, query)` 接收配置好服务地址和授权的 httpx.AsyncClient 以及严格的 Question。只向同步 `POST /api/v1/qa/answer` 发送 question、kb、top_k。ANSWER / INSUFFICIENT 分别映射为 answered / refused。仅使用 retrieved_chunk_ids 作排名，引用独立保留。latency_ms 是总耗时。非 200 抛出独立错误码。未返回的版本、阶段与上下文不猜测，pending_context 表示忠实度暂不可评。接口只做模拟传输测试，未接入离线执行器。真实联调条件见[三组确认记录](../docs/collaboration/README.md)。

## 验证与依赖维护

```powershell
$py = '.\backend\.venv\Scripts\python.exe'
& $py -m pytest backend/tests -q
pwsh -NoProfile -File ./scripts/check-examples.ps1
```

默认每个集成测试使用独立的 SQLite 临时文件。复测 MySQL 时，将当前终端的 `R1_TEST_MYSQL_URL` 指向**专用测试库**，按需设置 MYSQL_PUBLIC_KEY，再运行同一条 pytest 命令。测试会迁移并写入合成数据，不清空已有表。不要使用共享或生产库。两种数据库各通过 42 项后端测试，包括混合阶段隔离、拒答校验、未评分计数、题号回查、运行列表、看板批次和上下文缺失处理。

仅在升级依赖时修改 requirements.in 并执行下列命令。Tortoise ORM 0.25.4 在本次 MySQL 验证中与 asyncmy 0.3.0 读取结果不兼容，当前锁定已验证的 0.2.18。

```powershell
uv pip compile backend/requirements.in --python $py --universal -o backend/requirements.txt --no-emit-index-url --no-header
```
