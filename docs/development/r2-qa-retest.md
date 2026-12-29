# R2 QA 复测记录 · 2026-12-29

[PR #37](https://github.com/garry7889/QualityGuardian/pull/37) · [Issue #35](https://github.com/garry7889/QualityGuardian/issues/35) · `test/r2-qa-judge-e2e` · 集成基线 `develop` 的 `72099a7`

**R2-F01–R2-F08 全部通过，本机 HTTP 合计 20/20 通过。** 本轮从 [#37 二次复审](https://github.com/garry7889/QualityGuardian/pull/37#pullrequestreview-6543108929)通过的 `b393f04` 出发，保留后端测试，补齐看板验收及 K06 证据索引，修复 F04 发现的换行引文定位问题。T7-1 历史快照核验通过。Q5 真实联调尚未执行，#35 继续开放。

## 版本与历史记录

| 版本 | 当时的验证范围和结果 |
| --- | --- |
| `2bacb8a` + 本 PR 初版 QA（截至 `f8dcfcf`） | 含后端 #30、计划 #33、前端 #31。原作者在 Python 3.13.5、临时 SQLite 和隔离 MySQL 8.0.46 上分别通过 99 项测试、65 个子测试。001–003 已应用。R1 前端常规 44 项通过，H01–H10 全部通过，类型检查与构建通过。 |
| #36 候选 `4b92344` | 原作者独立复测常规 55 项通过，H01–H10 全部通过，类型检查与构建通过。针对该版本的二轮评审指出，后端已受理重跑但浏览器未收到回执时，重复提交可能生成新的操作编号。 |
| #36 修复 `8585e42` → `develop` 的 `287aa7f` | 修复了恢复重跑时的操作编号复用问题。随 #36 合入后，本轮在 PR #37 原分支同步该基线，复验两种回执恢复路径。 |
| #38 文档更新 `c99b554` | [PO 评审](../product/r2-po-review.md)已通过看板截图与实现口径检查。当时 QA 的逐项 HTTP 证据尚待补齐。 |
| #40 资料更新 `98ad776` | 在 `f005f66` 同步 170 条子块与 50 题映射。相对 `b393f04` 仅更新资料，未改动前后端实现。 |
| #39 引文校验 `72099a7` | 在 `098def9` 同步。后端增加两项引文空白校验测试，双库各由 100 项增至 102 项。前端补充一项定位回归，常规测试由 57 项增至 58 项。 |

## 本轮复测

使用仓库外的干净源码副本、新虚拟环境及前端锁文件安装依赖。后端测试运行真实的 RAGAS 0.4.3 评分流程，外部问答和模型使用合成响应。未调用真实 DeepSeek、T7-2 或共享数据库。

| 检查 | 环境与结果 |
| --- | --- |
| 后端 SQLite | Python 3.12.15，临时 SQLite 文件，**102 passed，65 subtests passed** |
| 后端 MySQL | 同一测试集，MySQL 8.0.31 临时数据目录、随机回环端口、专用空库，**102 passed，65 subtests passed**。测试后已核实独立实例停服 |
| 迁移和样例 | 两库均运行 001、002、003 迁移及重复迁移回归。Q1 的 Recall@3 为 0.5，Precision@3 为 1/3 |
| 前端 | Node 22.22.2、npm 10.9.7、Vitest 3.2.7。类型检查和生产构建通过。常规 **58 项通过**，另有 20 项 HTTP 测试默认跳过 |
| 前后端 HTTP | 本机 Uvicorn 与临时 SQLite。[原套件](../../frontend/qa/r1-http.spec.js) **12/12**（H01–H10 和两种重跑恢复），[R2 专项](../../frontend/qa/r2-http.spec.js) **8/8**。两套一起执行，共 **20/20** |

### 评审问题与验收矩阵

首轮整改在[后端集成测试](../../backend/tests/integration/test_r2_api.py)补强三个场景。新增的 J10 独立参数使每套数据库的测试数由 99 增至 100。

| 编号 | 自动化证据 | 结果 |
| --- | --- | --- |
| E06 | `test_qa_ten_cases_one_timeout_and_one_refusal` | 首轮 9 成功、1 失败，题号 0 连接超时三次，退避 1 秒、2 秒。只重跑 0 后，该题累计 4 次，组号为 1、1、1、2，请求号互异。题号 1–9 仍各调用一次。最终 10 成功、0 失败、1 实际拒答，两个检索指标有效数均为 10。 |
| J10 | `test_independent_scores_and_exclusions` | 工具 502 和工具无事实两种场景都保留 `ragas.custom=0.5`，工具分、差值和平均差值均为空，配对数为 0。排除原因依次为 `http_502`、`no_facts`。 |
| V03 | `test_judge_tool_dashboard_and_reviews` | 同一评分修订连续写入两条不同意见，均返回 201 且编号不同。列表与明细的内容和顺序一致，时间不倒序。原评分、裁判记录及 RAGAS 对照不变。旧修订返回 409 后回查仍为原两条。 |
| 其余后端回归 | [用例表第 7–10 节](test-cases.md) | 双库回归覆盖既有裁判、预算、请求隔离、重跑去重、`pending_check`、同组缓存回执、跨组拒绝及旧修订冲突。 |
| K06 | `test_resolve_receipt_judged_once` | 切换裁判配置后补录返回 409。恢复配置后并发提交相同回执，分别返回 200 和 409，只执行一轮裁判。 |
| R2-F01–R2-F08 | [看板验收用例](test-cases.md#前端覆盖进度) | 原 12 项 HTTP 用例全部保留。新增 8 项结果见下表。 |
| Q5-01 | [跨组协作约定](../collaboration/README.md) | 真实通道未验证。历史检索快照仅作 T7-1 单侧回归，未据此报告真实问答或生成分。 |

**E06 反例复现**　在隔离副本中，于题号 0 第四次请求前额外向模拟问答处理器发送一次题号 9 的请求。原测试仍通过，修订后在逐题调用次数断言处失败，明确显示题号 9 实际 2 次、预期 1 次。撤销临时注入后重新运行上述全量回归。该反例验证测试的检出能力，未发现生产路径重复发送的证据。

## R2 看板 HTTP 验收矩阵

按[二次评审清单](https://github.com/garry7889/QualityGuardian/pull/37#issuecomment-8181674842)核对。下表使用 [Vitest 脚本](../../frontend/qa/r2-http.spec.js)中的测试名。Vue 在 jsdom 中挂载，通过实际路由和 HTTP 适配器访问本机 FastAPI。图表核对传给 ECharts 的轴、柱值、提示和点位，模拟柱图点击事件选择场景，再用页面分组按钮取消。画布与坐标转换使用测试替身，未验证浏览器像素渲染。

看板批次用 9 道合成题，`k=2`，C1 多轮单列。M1 两个参考块命中一个，前两位命中一次，两条事实仅一条有据，相关性为 0.5。四项均恰好为 0.5，可单独验证低分阈值。四元组按 Recall、Precision、Faithfulness、Relevancy 排列。重跑另用 3 题批次。

| 测试名 | 预期 | 实测结果 |
| --- | --- | --- |
| R2-F01 四轴、有效零分与缺轴 | 逐轴对齐运行摘要和批次，显示无基线。缺值不增加零分点 | 均值 (0.625, 0.375, 0.667, 0.643)，有效数 (4, 4, 3, 7)。Z0 保留有效零分。N1 排名缺失且无事实、J1 裁判失败、R0 缺上下文、X1 执行失败时分别绘制 1、3、1、0 个有效点。R0 的唯一有效点为相关性 0 |
| R2-F02 四组柱值、点击与取消 | 逐组对照 `scenarios` 的均值、分母及列表，再次点击恢复整批 | 正向 5 题、多跳 1 题、预期拒答 2 题、指代 1 题。四组各四项柱值和提示与接口一致。指代组四项有效数均为 0，取消后恢复 9 题 |
| R2-F03 低分边界、失败与拒答交集 | 仅有效分低于 0.5 时入选，场景与拒答条件取交集 | 低分仅 Z0、R0，M1 未入选。预期拒答组中口径不符仅 R0，实际拒答与低分交集为空。正向组失败筛出 J1、X1，再限执行错误仅 X1 |
| R2-F04 事实定位、相关性与工具配对 | 事实及理由对齐明细，工具减本组，仅双有效时计算 | M1 点击有据引文定位第 2 段，无依据事实无定位按钮。本组 0.500、RAGAS 0.4.3 得 1.000、差 0.500。T1 的工具 502 保留本组 0.500，工具和差值显示 —。R0 显示 `context_missing`。三题相关性依次为 0.5、1、0，理由与接口一致 |
| R2-F05 待核验、仅重跑失败题与旧页面冲突 | 待核验阻断看板，核验后刷新，仅失败题追加尝试，旧页重跑提示冲突 | 409 指明 WAIT。通过 `/resolve` 确认未受理后刷新，重跑 202。WAIT 有 1、2 两组，核对请求号、耗时、原始异常、核验结论和成功状态。KEEP、SKIP 各保留 1 条尝试。出站次数为 2、1、0。总题数仍为 3，旧页重跑 409 并提示无最终失败题 |
| R2-F06 连续复核、刷新回查与旧修订拒写 | 复核只追加，重新加载可按顺序查回，旧修订被拒绝 | 两次提交均为 201。重新挂载后编号和意见顺序与 `GET /reviews`、明细一致，原分、裁判及工具结果未变。产生 v2 后旧页提交返回 409，v1 仍为两条，点击刷新读到 v2 |
| R2-F07 组合筛选进入明细再返回 | 保留批次及全部筛选条件，图表和列表统计同一子集 | 场景、实际状态、拒答口径、上下文、质量和搜索词“额定功率”均保留，往返都只显示 R1。有效数 (0, 0, 0, 1)，拒答组仅相关性有值 1.000 |
| R2-F08 整批、低分子集与清空筛选 | 统计范围提示、题数和四项均值同步切换 | 整批 9 题、单轮纳入 8 题。低分子集 2 题，提示仅统计子集，均值 (0, 0, 1, 0)，有效数 (1, 1, 1, 2)。恢复后题号、分母及均值回到 F01 |

**F04 修复前后**　M1 第二段含换行、连续空格和制表符，裁判引文为“每 90 天维护一次”。#39 后端认定有据，原界面仍逐字匹配空白，缺少定位按钮，实测 19/20 通过。[JudgePanel](../../frontend/src/components/JudgePanel.vue) 现在仅在指定段落内归一化双方空白后比较。修复后 M1 定位第 2 段、T1 原样引文定位第 1 段，保留原始引文和段落，20/20 通过。[组件回归](../../frontend/src/views/__tests__/R2Dashboard.spec.ts)另测空白引文、数字变化、错段和越界均不能定位。

**隔离与差异**　[启动脚本](../../frontend/qa/run_http.py)复用后端测试夹具，经应用接口导入、发布并执行合成批次。HTTPX 拦截外部调用。F05 用读超时构造待核验，再经本机 HTTP 提交核验。F06 仅在临时应用注册测试入口，给 M1 的忠实度追加同分新修订，页面仍持有旧版本。重跑、复核、回查及 409 均由原业务接口处理。未修改生产路由或后端评分逻辑。

## Q5 联调准备

### T7-1 归档数据核验

[离线检查脚本](../../scripts/check_t7_1.py)使用 2026-12-28 20:55:09（UTC+8）快照及 `offline:1:1024`，不访问服务、不发布数据集。

| 检查对象 | 实测结果 |
| --- | --- |
| [子块清单](../collaboration/snapshots/t7-1-11docs-170-child-chunks-2026-12-28.json)与版本快照 | 三库 11 份文档的代次和块数一致，88 个父块、170 个不重复的子块。170 条正文重新计算的 SHA-256 均与 `content_hash` 一致 |
| [50 题标注](../product/T7-3-评测集-50题标注草稿.json) | 40 道可答题的 61 条有效证据均与库、文档、代次和内容哈希匹配。QG-029 的跨库说明单列。10 道拒答题的参考集为空 |
| [历史 Q5 三模式](../collaboration/snapshots/t7-1-q5-three-mode-retrieve-2026-12-28.json) | D09、D06 两个参考块均可定位。9 个排名位置的文档、代次、父块和内容哈希一致。bm25 的 Recall@3 和 Precision@3 分别为 1 和 2/3，hybrid、vector 均为 0.5 和 1/3。两者第 3 名仅父块相同，不计直接命中 |

为适配后端 `validate_rows`，脚本在内存中选取导入字段，将 8 道指代题的历史转成带角色的字符串列表，并按多跳题全部判分点建立 `point_evidence`。若只取必选判分点，QG-027、QG-028 均缺价格说明对应的参考块，返回 `invalid_point_evidence`。保留可选点的映射后 50/50 通过，原题集、判分要求和参考块未改动。此项只验证导入结构与证据映射。

### T7-2 公开契约核对

核对 [KnowBalance_public](https://gitcode.com/amdilo/KnowBalance_public) 的 `main` 提交 `e6f0a58`。测试脚本指定首题和 `kb="it"`，OpenAPI 默认 `top_k=3`。本组适配器能解析 README 的示例馆响应，保留追踪号、候选顺序、引用编号与耗时，未提供入模正文时为 `pending_context`。

该示例的 `citations` 含六个字段，当前适配器的 `citation_details` 只保留了其中的 `chunk_id`。验收时需对照脱敏原始响应核实库、文档、页码及章节。示例馆响应、测试请求和 T7-1 历史排名均不能证明本次 Q5 的实际返回。

## 复现命令

从干净的 PR 检出目录执行。使用 Python 3.12 和 Node 22。本轮复用了本机依赖缓存，首次安装可去掉 `--offline`。

```powershell
$env:PYTHONUTF8 = '1'
$env:PYTHON_DOTENV_DISABLED = '1'
uv venv --python 3.12 .venv
$python = (Resolve-Path .\.venv\Scripts\python.exe).Path
uv pip sync --offline --python $python backend/requirements.txt
uv pip check --python $python
pwsh -NoProfile -File ./scripts/check-examples.ps1
& $python -B -m scripts.check_t7_1
Remove-Item Env:R1_TEST_MYSQL_URL -ErrorAction SilentlyContinue
& $python -m pytest backend/tests -q --tb=short
Push-Location frontend
npm.cmd ci --offline --no-fund --no-audit
npm.cmd run typecheck
npm.cmd run test
npm.cmd run build
Pop-Location
```

MySQL 回归使用独立临时实例和专用空库。通过本地安全配置给新终端注入 `R1_TEST_MYSQL_URL`，需要时将 `MYSQL_PUBLIC_KEY` 指向该实例的公钥文件。测试夹具会执行迁移。避免使用共享库和开发库。

```powershell
if ($env:R1_TEST_MYSQL_URL -notlike 'mysql://*') { throw '请先配置专用 MySQL 测试库' }
.\.venv\Scripts\python.exe -m pytest backend/tests -q --tb=short
```

**HTTP 两套测试**　在已安装上述依赖的仓库根目录执行。保持 `127.0.0.1:18011` 空闲，脚本先绑定端口，端口占用时直接退出。无需预先启动服务或配置密钥。

```powershell
.\.venv\Scripts\python.exe -B -m frontend.qa.run_http
```

脚本禁用 `.env`、迁移新建的 SQLite 库并启动 Uvicorn。Vitest 子进程启用 HTTP 模式和两套用例，结束后核对出站次数，关闭服务并清理临时 SQLite 库。应看到 `20 passed (20)` 且命令退出码为 0。常规 `npm.cmd run test` 默认跳过这 20 项。

## 后续验收

1. [#35](https://github.com/garry7889/QualityGuardian/issues/35) 继续跟踪真实 Q5。仍待 T7-2 脱敏 `qa_q5.json`、同次检索记录及授权通道核验。到位后按用例表第 13 节核对请求、决策、检索编号、引用与耗时，按同一 `trace_id` 分别核对原始排名、筛选后候选及实际引用。
2. 仅用实际送入生成模型的证据正文核验忠实度和 RAGAS。正文缺失时标为待补充上下文。只提交脱敏验算结果，人工验收和合并决定交由维护者。
