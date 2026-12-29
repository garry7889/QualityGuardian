# R2 QA 复测记录 · 2026-12-29

[PR #37](https://github.com/garry7889/QualityGuardian/pull/37) · [Issue #35](https://github.com/garry7889/QualityGuardian/issues/35) · `test/r2-qa-judge-e2e` · 集成基线 `develop` 的 `c99b554`

**后端双库全量回归、前端常规测试与现有 12 项 HTTP 测试通过。** [PR #36](https://github.com/garry7889/QualityGuardian/pull/36) 已合入，前端专项可以继续执行。R2-F01–R2-F08 仍有 HTTP 场景待补，Q5 真实联调未执行。两项由 #35 继续跟踪。

## 版本与历史记录

| 版本 | 当时的验证范围和结果 |
| --- | --- |
| `2bacb8a` + 本 PR 初版 QA（截至 `f8dcfcf`） | 含后端 #30、计划 #33、前端 #31。原作者在 Python 3.13.5、临时 SQLite 和隔离 MySQL 8.0.46 上分别通过 99 项测试、65 个子测试。001–003 已应用。R1 前端常规 44 项通过，H01–H10 全部通过，类型检查与构建通过。 |
| #36 候选 `4b92344` | 原作者独立复测常规 55 项通过，H01–H10 全部通过，类型检查与构建通过。针对该版本的二轮评审指出，后端已受理重跑但浏览器未收到回执时，重复提交可能生成新的操作编号。 |
| #36 修复 `8585e42` → `develop` 的 `287aa7f` | 修复了恢复重跑时的操作编号复用问题。随 #36 合入后，本轮在 PR #37 原分支同步该基线，复验两种回执恢复路径。 |
| #38 文档更新 `c99b554` | [PO 评审](../product/r2-po-review.md)已通过看板截图与实现口径检查。QA 的逐项 HTTP 证据仍按第 11 节单独跟踪。 |

## 本轮复测

使用仓库外的干净源码副本、新虚拟环境及前端锁文件安装依赖。后端测试运行真实的 RAGAS 0.4.3 评分流程，外部问答和模型使用合成响应。未调用真实 DeepSeek、T7-2 或共享数据库。

| 检查 | 环境与结果 |
| --- | --- |
| 后端 SQLite | Python 3.12.15，临时 SQLite 文件，**100 passed，65 subtests passed** |
| 后端 MySQL | 同一测试集，MySQL 8.0.31 临时数据目录、随机回环端口、专用空库，**100 passed，65 subtests passed**。测试结束后已停服清理 |
| 迁移和样例 | 两库均运行 001、002、003 迁移及重复迁移回归。Q1 的 Recall@3 为 0.5，Precision@3 为 1/3 |
| 前端 | Node 22.22.2、npm 10.9.7，类型检查和生产构建通过。常规 Vitest **57 项通过**，另有 12 项 HTTP 测试默认跳过 |
| 前后端 HTTP | 本机 Uvicorn、独立 SQLite 和 `qa/r1-http.spec.js`，**12/12 通过**。包括 H01–H10 及请求未送达、202 回执丢失两项恢复测试 |

### 评审问题与验收矩阵

本次在[后端集成测试](../../backend/tests/integration/test_r2_api.py)补强三个场景。新增的 J10 独立参数使每套数据库的测试数由 99 增至 100。

| 编号 | 自动化证据 | 结果 |
| --- | --- | --- |
| E06 | `test_qa_ten_cases_one_timeout_and_one_refusal` | 首轮 9 成功、1 失败，题号 0 连接超时三次，退避 1 秒、2 秒。只重跑 0 后，该题累计 4 次，组号为 1、1、1、2，请求号互异。题号 1–9 仍各调用一次。最终 10 成功、0 失败、1 实际拒答，两个检索指标有效数均为 10。 |
| J10 | `test_independent_scores_and_exclusions` | 工具 502 和工具无事实两种场景都保留 `ragas.custom=0.5`，工具分、差值和平均差值均为空，配对数为 0。排除原因依次为 `http_502`、`no_facts`。 |
| V03 | `test_judge_tool_dashboard_and_reviews` | 同一评分修订连续写入两条不同意见，均返回 201 且编号不同。列表与明细的内容和顺序一致，时间不倒序。原评分、裁判记录及 RAGAS 对照不变。旧修订返回 409 后回查仍为原两条。 |
| 其余后端回归 | [用例表第 7–10 节](test-cases.md) | 双库回归覆盖既有裁判、预算、请求隔离、重跑去重、`pending_check`、同组缓存回执、跨组拒绝及旧修订冲突。 |
| R2-F01–R2-F08 | [逐项覆盖与待补清单](test-cases.md#前端覆盖进度) | 组件与模拟响应已有部分验证。现有 HTTP 套件中 R2 专项覆盖 F05 的两种重跑恢复路径，其余联调工作见清单。 |
| Q5-01 | [跨组协作约定](../collaboration/README.md) | 真实通道未验证。历史检索快照仅作 T7-1 单侧回归，未据此报告真实问答或生成分。 |

**E06 反例复现**　在隔离副本中，于题号 0 第四次请求前额外向模拟问答处理器发送一次题号 9 的请求。原测试仍通过，修订后在逐题调用次数断言处失败，明确显示题号 9 实际 2 次、预期 1 次。撤销临时注入后重新运行上述全量回归。该反例验证测试的检出能力，未发现生产路径重复发送的证据。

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

仅为 HTTP 回归启动临时 SQLite 服务。在仓库根目录打开一个新终端，确保本机 18011 端口空闲。

```powershell
$env:PYTHON_DOTENV_DISABLED = '1'
$db = Join-Path $env:TEMP ("qg37-" + [guid]::NewGuid().ToString("N") + ".sqlite3")
$env:DATABASE_URL = 'sqlite://' + $db.Replace('\', '/')
.\.venv\Scripts\python.exe -m backend.storage.migrate
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 18011
```

在另一终端运行 HTTP 测试，完成后停止服务并清理本轮临时库。关闭测试终端以免环境变量影响后续运行。

```powershell
Set-Location frontend
$env:VITE_DATA_SOURCE = 'http'
$env:VITE_API_BASE_URL = 'http://127.0.0.1:18011'
$env:QA_R1_HTTP = '1'
npm.cmd run test -- qa/r1-http.spec.js --reporter=verbose
```

## 后续验收

1. 在 [#35](https://github.com/garry7889/QualityGuardian/issues/35) 下另行补充 R2 看板 HTTP 自动化及复测记录，逐项核对图表、筛选、裁判与工具明细、重跑核验、复核回查和返回状态。
2. Q5 保留待验。核实脱敏 `qa_q5.json`、同次关联检索记录、SSH 授权访问条件和 T7-1 同代次知识块清单后，再按用例表第 13 节执行。不得记录凭据、指纹、完整认证头或原始会话。
3. 本轮仅提交自动化证据，人工验收和合并决定交由维护者。
