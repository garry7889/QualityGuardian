# R1 QA 复测记录 · 2026-12-29

[Issue #13](https://github.com/garry7889/QualityGuardian/issues/13) · [PR #16 评审](https://github.com/garry7889/QualityGuardian/pull/16#pullrequestreview-6531749041) · [验收用例](test-cases.md)

## R1 终验交接 · 2026-12-29

`develop@2bacb8a` 已含 #24、#31 和 #30。使用 Python 3.12.16、本机 FastAPI、独立 SQLite（001–003 迁移）和 Node 26.13.0，按本文 H01–H10 命令复跑，前端改动前后均为 **10/10 通过**。H02–H05 与 H10 原有差异已消除。合成问答仅验证本组接口，未完成真实 Q5 联调。R2 接手人可沿用 [HTTP 脚本](../../frontend/qa/r1-http.spec.js)与[前端操作说明](../../frontend/README.md)。

## R1 首次复测归档

**当时结论**　离线评分与汇总回归通过。批次列表和详情接口可用，Q1 可以从汇总追到原文。跨端 10 项验收通过 5 项，另 5 项需要前端处理。真实 Q5 通道未验证，保留 Refs #13。

## 版本与复测范围

在 Windows 独立目录导出后端 [a81d9bc](https://github.com/garry7889/QualityGuardian/commit/a81d9bc323ba72a546f333c086c0c5a672846cfa)，叠加前端 [d621830](https://github.com/garry7889/QualityGuardian/commit/d621830a83c343966f383e7a9c40ee1edf9d2cba) 的 frontend 目录及本轮 QA 文件。#18 合入后核对 `git diff --exit-code a81d9bc 33d7cc9`，两棵 Git 文件树完全相同。后端使用专用 SQLite，模拟问答。未使用共享数据库、外部模型、真实密钥或上游服务。

| 检查 | 观测结果 | 退出码 |
| --- | --- | --- |
| PowerShell 7 固定样例 | Q1 召回率 0.5，精确率 0.333333333333333 | 0 |
| Python 3.8.10、3.12.16 独立手算 | 各 5 项通过，含 R01–R13、非法输入、S01–S05 | 0 |
| uv 0.13.9，新建 Python 3.12.16 虚拟环境 | 安装并检查 34 个包，首次应用 001_initial.sql，第二次无重复迁移 | 0 |
| pytest，原后端 → 加本轮 QA | 42 项通过 → 54 项通过，另有 65 个子测试通过 | 0 |
| Node 26.13.0、npm 11.20.0 | 全新安装 149 个包，类型检查、20 项原有测试、构建通过。默认跳过 10 项须启动服务的 QA 测试 | 0 |
| Uvicorn、Vite | 本机 18011 的 /openapi.json、5173 的 / 均返回 HTTP 200，检查后已停止 | 启动正常 |
| Vitest 单独启用 HTTP 测试 | 5 项通过，5 项失败，详见下表 | 1 |

前端构建提示主 JS 包压缩前约 604 kB，超过默认 500 kB 警告线。npm 另有依赖弃用提示。以上均未阻止构建。MySQL、真实浏览器交互及多轮重试不在本次验证范围内。

## PR #16 逐项复验

| 评审项 | 处理与结果 |
| --- | --- |
| 01 显式空排名 | 旧版 R07 加 null 可复现 TypeError。新增 R11 返回 missing，R12 返回 not_applicable。原 R07、R09 保留。R08 空数组仍为有效零分。 |
| 02 类型及编号 | 旧版 R05 的字符串 B 误通过。现在拒绝非法数组、空白和非字符串编号、非法 k、意图与参考集冲突。R13 的 A 和 a 不相等。 |
| 03 异常汇总 | S06 两项检索均有 2 题有效，均值 1/2、1/3。忠实度 1 次未运行、1 次失败，均值 null。相关性 1 次未运行、1 次有效，均值 1。S07、S08 同时覆盖检索与模拟裁判。 |
| 04 后端真实评分 | 调用 evaluate_retrieval、evaluate、summarize 复算。S01 仅 1 道有效题，S03 均值 null，S05 两道有效零分。 |
| 05 同次请求证据 | 已补齐[三项核对清单](test-cases.md#工程及联调复测清单)。真实回执待上游提供。 |

## 前后端 HTTP 联调

[自动化验收脚本](../../frontend/qa/r1-http.spec.js)向本机 FastAPI 导入合成题、发布、启动评测，再获取相同运行号的汇总和批次详情。10 组均核对了持久化结果与复算结果、批次 metrics 与运行汇总。前端使用 HTTP 数据源。H01 在 jsdom 挂载 Vue 汇总和明细组件，替换图表绘制组件。其余用例直接调用前端适配器及汇总函数。

| 用例 | 输入 | 预期与实测 |
| --- | --- | --- |
| H01 通过 | Q1 | 有效 1 题，0.500、0.333。命中 B、遗漏 A，原文高亮可回查。 |
| H02 失败 | Q1 + 应拒却作答的 Q3，排名为空数组 | 后端有效 1 题，均值 1/2、1/3。前端误算为 2 题，均值 1/4、1/6。 |
| H03 失败 | Q1 + 实际拒答且无上下文的 Q3 | 后端 refused 为 1，前端为 0。忠实度缺上下文与实际拒答应独立统计。 |
| H04 失败 | Q2 的阶段为 pre_rerank，运行要求 post_rerank | 后端 ranking_stage_mismatch，前端两项检索均显示 missing，题目显示 pending_context。 |
| H05 失败 | Q2 无模拟响应 | 后端 missing_fixture，前端同 H04。 |
| H06 通过 | 可答题排名为 null | 前后端均无有效分，均值 null。 |
| H07 通过 | 可答题排名为 [] | 前后端均为有效零分。 |
| H08 通过 | S01 正常拒答与 Q1 同批 | 实际拒答 1 次，检索有效 1 题，均值 1/2、1/3。 |
| H09 通过 | E01，Q1 与 Q2 同批 | 完成 2 题，平均召回率 0.75。修改本地响应副本后，按题回查的尝试号、请求号及原响应仍可核对。 |
| H10 失败 | E03，Q2 响应为 mock-v2，题集为 mock-v1 | 后端 index_version_mismatch，前端同 H04。 |

**前端复验条件**　按 [#18 复审意见](https://github.com/garry7889/QualityGuardian/pull/18#issuecomment-8171999881)，逐题先读 scores，未筛选时用 metrics 核对分母与均值。H02 的预期拒答意图独立于实际回答。H03 的实际拒答看 response.status。H04、H05、H10 的执行状态应为 error，指标 failed 映射为 scoring_failed。修订后用新提交号重跑 H01–H10，保留本轮差异。

## Q5 单侧离线复算

依据 [#20 归档的三模式快照](https://github.com/garry7889/QualityGuardian/blob/a1a58c391d026cdf8f78567973d26046220db9de/docs/collaboration/snapshots/t7-1-q5-three-mode-retrieve-2026-12-28.json)，将每次检索的有序子块与建议的两条直接证据比对。核对 it 库、文档、运行代次、三次独立请求和原始顺序。

| 模式 | 直接命中名次 | Recall@3 | Precision@3 |
| --- | --- | ---: | ---: |
| BM25 | 1、3 | 1 | 2/3 |
| Hybrid | 1 | 1/2 | 1/3 |
| Vector | 1 | 1/2 | 1/3 |

Hybrid 和 Vector 第 3 名只有 D06 父块包含相应条款，不能算作子块直接命中。以上仅为 T7-1 离线快照复算。尚缺 T7-2 的同次脱敏问答与检索回执，未判定真实检索或生成质量。

## 复现命令

在包含上述三个版本的独立工作目录执行。以下命令使用全新本地 SQLite 测试库。HTTP 测试会写入合成批次，使用专用服务，避免连接已有业务库。

```powershell
pwsh -NoProfile -File ./scripts/check-examples.ps1
python -B -m unittest discover -s backend/tests/unit -p test_retrieval_cases.py -v
uv venv --python 3.12 backend/.venv
$py = '.\backend\.venv\Scripts\python.exe'
uv pip sync --python $py backend/requirements.txt
uv pip check --python $py
$env:R1_TEST_MYSQL_URL = $null
$env:DATABASE_URL = 'sqlite://backend/qa-r1.sqlite3'
& $py -m backend.storage.migrate
& $py -m backend.storage.migrate
& $py -m pytest backend/tests -q
& $py -m uvicorn backend.main:app --host 127.0.0.1 --port 18011
```

另开终端，前端常规检查和 HTTP 复验分开运行。未包含 #17 前端工程时此步骤需在组合目录执行。

```powershell
Set-Location frontend
npm.cmd ci --no-audit --no-fund
npm.cmd run typecheck
npm.cmd run test
npm.cmd run build
$env:VITE_DATA_SOURCE = 'http'
$env:VITE_API_BASE_URL = 'http://127.0.0.1:18011'
$env:QA_R1_HTTP = '1'
npm.cmd run test -- qa/r1-http.spec.js --reporter=verbose
```

前端启动检查可在同一目录运行 `npm.cmd run dev -- --host 127.0.0.1 --port 5173 --strictPort`。HTTP 自动化直接请求后端，不依赖 Vite 页面持续运行。

## 开发与 Agent 使用记录

2026-12-29，R1-QA。Codex 协助复现空排名和字符串误通过、补充数据自检及后端回归、复算 Q5、搭建隔离环境、编写运行 HTTP 用例并汇总差异。仅新增或修改 QA 测试与记录。人工待核验项为异常态展示、Q5 参考集与上游同次回执。未代签验收。
