# 前端 · QualityGuardian R3 看板

前端将后端的逐题评分、问答状态和证据整理为**单轮汇总**与**逐题明细**。默认使用本地样例。切换到 HTTP 模式后，前端通过[批次接口](../docs/development/contract.md)读取评测结果。

技术栈：Vue 3 + Vite + TypeScript + ECharts + Vue Router。

## [Issue #42](https://github.com/garry7889/QualityGuardian/issues/42) 对比实验与趋势

从仓库根目录进入 `frontend/`，运行 `npm.cmd ci` 和 `npm.cmd run dev`。首次安装需要网络。默认读取合成数据，演示时无需外部模型或密钥。

| 页面 | 复现步骤与预期 |
| --- | --- |
| [趋势](http://127.0.0.1:5173/experiments) · [截图](../docs/product/screenshots/r3-trend.png) | 第 2 轮两项生成指标均无有效题，曲线断开。点击节点或轮次按钮查看配置、版本、失败数与分母。切换场景后，“查看单轮”沿用场景。 |
| [多因素警告](http://127.0.0.1:5173/experiments?base=R3-04&experiment=R3-06) · [截图](../docs/product/screenshots/r3-warnings.png) | 同时改变 top-k、分块和重排，提示不能单独归因。Q07 缺原文锚点，展开排除明细可核对。R3-03 对 R3-04 可单独观察分块变化，R3-05 对 R3-03 可观察重排变化。 |
| [退步复测](http://127.0.0.1:5173/experiments?base=R3-05&experiment=R3-06&metric=relevancy) · [截图](../docs/product/screenshots/r3-retest.png) | 4 道相关性退步题分别展示漏检、上下文丢失、生成遗漏与证据不足。点“发起复测”，Q01 和 Q03 恢复、Q02 仍退步、Q05 不可比。点击分数回查原始题，返回保留结果。 |
| [调优报告](http://127.0.0.1:5173/report) · [截图](../docs/product/screenshots/r3-report.png) | 核对配置、共同有效题、排除原因及正反案例。点击“下载 Word 报告”，浏览器按当前选择生成原生 DOCX 表格。仅导出允许的标识、配置和统计字段，不带原始请求、全文或认证信息。 |

每项指标独立取交集。默认 R3-05 对 R3-06 的共同有效题数依次为 6、6、2、7。计分 k 从 3 变为 5，趋势展示原轮均值，对比按前 3 位排名和各自参考块重算。跨版本以题号、题目、标注、历史和原文锚点核对。有效零分保留，缺值不补零。少于 5 道共同有效题时提示扩样，这只是前端提示，不作验收门槛。样例复测是预设结果，只在当前页面会话中保留，不改写原轮次。单轮汇总已移除重复检索柱状图，保留雷达、场景和五态表。

### R3 HTTP 联调与复验

本次使用 [后端 #45 的接口契约](https://github.com/garry7889/QualityGuardian/blob/bead20244344c10d0937fab8cfb7e0c04c995727/docs/delivery/r3-experiments-api.md)。后端须包含迁移 004 和 Word 依赖。仅离线样例在浏览器生成报告。

- 趋势读取 `GET /experiments/trends`，正向问答映射为 `direct`。点击节点可查看请求量、生效上限、计分位置、版本及超时。缺值断开，零分保留。
- 两轮和场景确定后，`POST /experiments` 保存实验快照。刷新、预览和回查复用 URL 中的 `snapshot`。页面使用快照中各指标的共同有效题、排除原因和归因，保留后端给出的警告、限制和结论。下载读取同一快照的 `report.docx`。
- 按题号去重，向 `POST /experiments/retests` 提交快照号、运行号和筛选指标。按题号和指标读取 `GET /experiments/retests/{run_id}` 的判定。配置冲突时保留实测分并显示不可比原因。同一页面会话内，回执丢失时沿用操作号，已受理后重试只查询进度。
- [本机 HTTP 报告截图](../docs/product/screenshots/r3-http-report.png)使用 Q1 回放。基线 k=2、实验 k=3，按共同 k=2 对比，Recall 与 Precision 均从 1.000 变为 0.500。实验侧归因是漏检，单轮明细仍按原 k 展示。复测再次回放实验响应，两项仍退步。未启用裁判，两项生成指标均无有效题。

在独立的 #45 后端目录，按后端 README 安装依赖后执行以下命令。SQLite 路径每次新建，测试会写入 Q1 运行和实验记录。

```powershell
$env:PYTHON_DOTENV_DISABLED = '1'
$db = Join-Path $env:TEMP ("qg-r3-" + [guid]::NewGuid() + ".sqlite3")
$env:DATABASE_URL = 'sqlite://' + $db.Replace('\','/')
$py = '.\backend\.venv\Scripts\python.exe'
& $py -m backend.storage.migrate
& $py -m uvicorn backend.main:app --host 127.0.0.1 --port 18425
```

在本分支的 `frontend/` 另开终端执行以下命令。测试仅允许本机 18425 端口，使用 mock 适配器并关闭裁判。

```powershell
$env:VITE_DATA_SOURCE = 'http'
$env:VITE_API_BASE_URL = 'http://127.0.0.1:18425'
$env:QA_R3_HTTP = '1'
npm.cmd run test -- qa/r3-http.spec.js
```

2026-12-29 在 #45 的 `bead202` 上验证。常规测试 68 项通过，独立运行 R1/R2 HTTP 20 项和 R3 HTTP 1 项均通过。类型检查、构建及 Q1 样例通过。Chrome 以 1024 和 1280 像素宽度检查对比和报告，下载 Word 后核对差值、归因及限制。Codex 协助接入接口、测试和记录结果。未调用真实问答或付费裁判，生产配置与实验结论仍需团队核验。

### PR #49 评审回归

- HTTP 从快照的 `trace` 分别取基线与实验的 `attempt_id`。退步列表和报告案例用对应批次的尝试号打开原题，题号只用于展示。尝试缺失或不唯一时停止回查，避免误开同名题。返回保留快照、场景和指标。
- 离线选择 R3-02 对 R3-03。页面和 Word 均显示重排序与裁判启用状态同时变化，无法单独归因。四指标共同有效题数分别为 6、6、0、0，生成指标保持缺值。改选 R3-05 对 R3-03 时只有重排序变化。HTTP 使用配置中的 `judge_status` 和快照中的 `other_changes`，不根据评分是否为空推断开关。
- Codex 辅助修复和回归。按上方命令执行 R3 HTTP 两项用例，覆盖 Q1、非标准题号及与脱敏编号重名的题目。另用 Chrome 在 1024 像素宽度检查两组离线页面并核对下载的 Word 正文。未请求外部问答或付费裁判。

## [Issue #34](https://github.com/garry7889/QualityGuardian/issues/34) 演示与验收

在 `frontend/` 安装依赖后执行 `npm.cmd run dev`，打开 [R2 离线演示](http://127.0.0.1:5173/?batch=R2-DEMO)。离线重跑和复核只保留在页面内存中，刷新恢复初始状态。

| 入口 | 可核对的结果 |
| --- | --- |
| [汇总页](../docs/product/screenshots/r2-summary.png) | 6 题。Recall@3 为 0.625，Precision@3 为 0.250，忠实度为 0.875，相关性为 0.700。各自有效题数为 4、4、4、5。没有基线时不绘制基线。 |
| [场景筛选](../docs/product/screenshots/r2-filtered.png) | 点击多跳推理组，列表只保留 D01、D06，Recall@3 变为 0.250。再次点击取消。低分暂按任一有效指标小于 0.5 筛选，缺值与失败不补零。明细返回保留查询条件。 |
| [裁判明细](../docs/product/screenshots/r2-detail.png) | D01 中两条事实仅一条有依据，点击引文定位入模片段。本组分 0.500、RAGAS 1.000，差值为工具减本组。选择指标后追加复核，原模型分保留。 |
| [重跑记录](../docs/product/screenshots/r2-retry.png) | 点“仅重跑最终失败题”作用于整批。D05 在三次超时后增加第 2 组成功记录，题数仍为 6。 |

图表与列表使用同一筛选结果。`direct`、`single_hop` 和旧样例 `positive` 归为正向问答。指标没有有效题时雷达图仅画其他有效点，分组图只保留对应的浅灰刻度槽。多轮单列题不参与单轮均值。

### 本机 HTTP 复验

按下文配置 HTTP 模式并使用[后端说明](../backend/README.md)中的专用测试库。批次接口提供 `judge`、`ragas` 与 `score_refs`。尝试记录取自 `GET /runs/{run_id}/cases/{case_id}`。按评分 ID 回查复核记录，提交结论和备注时附当前修订号，遇到旧版本提示刷新。重跑只提交操作编号，后端选择最终失败题，前端轮询运行进度。打开待核验批次的直链时，前端根据运行状态列出待核验题号。

2026-12-29 在 `develop@2bacb8a` 基础上复测。使用 Node 26.13.0、Python 3.12.16 和独立 SQLite。执行 `npm.cmd run typecheck`、`npm.cmd run test`、`npm.cmd run build` 均通过，默认 50 项通过，另行启用 H01–H10 后 10 项通过。Chrome 在 1024 和 1280 像素宽度下检查了列表，无横向裁切。

本机 FastAPI 使用后端 R2 测试中的合成回包，运行 RAGAS 0.4.3。浏览器验证了裁判理由、0.500 对 1.000、复核提交 201 和刷新回查 200。故意保留索引版本冲突的批次重跑返回 202，新增一组失败记录，错误仍为 `index_version_mismatch`。待核验和旧修订的 409 提示由前端模拟响应测试覆盖。未接入真实 DeepSeek 或 T7-2 服务。

Codex 辅助完成界面、接口适配、自动化测试和截图。低分阈值和演示效果待 PO 核验，截图中的复核为合成演示记录。

## 环境与安装

- Node.js **>= 20.19**
- npm（推荐用 `npm ci` 复现锁文件）
- 离线样例和默认测试无需后端或密钥。H01–H10 需要本机后端和专用测试库。

```powershell
cd frontend
npm ci
```

## 启动 / 构建 / 测试

均在本目录执行：

```powershell
# 开发模式（默认 http://127.0.0.1:5173）
npm run dev

# 生产构建，先做类型检查
npm run build

# 预览生产构建（默认 http://127.0.0.1:4173）
npm run preview

# 仅做类型检查
npm run typecheck

# 自动化测试
npm run test

# 监听模式
npm run test:watch
```

`npm run dev` 会持续占用终端；本地验证时可在另一个终端运行 `npm run preview`。

## 路由与样例入口

| 路由 | 内容 |
| --- | --- |
| `/` | 单轮汇总、雷达图与场景分组 |
| `/experiments` | 多轮趋势、单因素对比与退步复测 |
| `/report` | 调优报告与 Word 下载 |
| `/batches/:batchId/cases/:caseId` | 逐题明细、执行记录与人工复核 |

默认批次为 `R2-DEMO`。原有 R1 验收样例保留在批次下拉框中。

| 批次号 | 用途 |
| --- | --- |
| `R2-DEMO` | 六题合成样例，覆盖四类场景、裁判证据、RAGAS、人工复核与重跑 |
| `R1-Q1-001` | Q1 验收：Recall@3=0.5、Precision@3=1/3、命中 B、遗漏 A、生成未评分 |
| `R1-STATES-001` | 五态、过渡态与执行失败：有效零分、不适用、数据缺失、评分失败、未评分、待补充上下文、不支持多轮、执行失败 |
| `R1-REFUSAL-001` | 预期/实际拒答对照：应拒题被回答、可答题被误拒、两种拒答口径计数与筛选 |
| `R1-NO-VALID-001` | 无有效题：显示“无数据”，不能显示 0 |
| `R1-ZERO-001` | 有效零分：显示 `0.000`，不能显示“无数据” |

Q1 的明细链接：`/batches/R1-Q1-001/cases/Q1`。

## 数据源切换

默认读取本地样例，不访问网络：

```powershell
# 默认就是 sample，可不设置
$env:VITE_DATA_SOURCE = 'sample'
npm run dev
```

接本机 R2 后端时，使用 HTTP 数据源（按 `docs/development/contract.md` 的已确认接口）：

```powershell
$env:VITE_DATA_SOURCE = 'http'
$env:VITE_API_BASE_URL = 'http://127.0.0.1:8000'
npm run dev
```

- `src/api/index.ts` 选择数据源；组件只依赖 `QualityApi` 接口。
- `src/api/adapters.ts` 是唯一读取 `case_id`、`reference_chunk_ids`、`ranked_chunk_ids`、`generation_context` 等上游字段名的位置。
- `src/api/httpApi.ts` 使用 `/api/v1/evaluation/batches` 和 `/api/v1/evaluation/batches/{batch_id}`；批次详情与逐题页共用同一份数据。
- 适配层从后端 `cases[].scores` 读取 `status / value / reason`：`failed → scoring_failed`，`context_missing` 只影响忠实度，`multi_turn_unsupported` 映射为多轮提示；不根据 `expected` 数值或实际回答反推状态。
- 预期拒答由 `scenario = "refusal"` 读取，实际拒答由 `response.status = "refused"` 统计；详情显示“预期意图 / 实际结果”，看板分别展示“实际拒答 / 预期拒答”。
- 前端代码不写入后端或上游 API Key、SSH 密码或真实用户资料；联调鉴权应由后端代理 / 同源部署处理。
- 若后端未就绪，`VITE_DATA_SOURCE=http` 会直接报 HTTP 错误；不要用它替代离线验收。

## 真实 HTTP 验收（H01–H10）

在仓库根目录按[后端说明](../backend/README.md)准备 Python 环境，并按[复测记录](../docs/development/r1-qa-retest.md)用独立 SQLite 库启动 FastAPI。验收脚本固定使用 `127.0.0.1:18011`，与上面开发示例的端口不同。另开终端进入 `frontend/`，执行以下命令。

```powershell
$env:VITE_DATA_SOURCE = 'http'
$env:VITE_API_BASE_URL = 'http://127.0.0.1:18011'
$env:QA_R1_HTTP = '1'
npm run test -- qa/r1-http.spec.js --reporter=verbose
```

脚本会导入合成题、发布题集并启动评测，务必使用专用测试库。H01 在 jsdom 中挂载汇总和明细组件，其余用例核对接口返回值、前端适配与汇总逻辑。执行后关闭该终端，避免 HTTP 环境变量影响后续离线测试。

## 目录

```text
src/
  api/
    adapters.ts       上游 snake_case → 内部模型
    httpApi.ts        HTTP 数据源边界（已对齐 R1 契约）
    sampleData.ts     本地 Q1、状态与拒答对照样例
    types.ts          QualityApi 与上游 payload 类型
  charts/
    TrendChart.vue          ECharts 多轮趋势，缺值断开
  components/
    AppHeader.vue / CaseTable.vue / EmptyState.vue
    MetricTable.vue / StatusBadge.vue
  composables/
    listContext.ts    明细返回时恢复批次/筛选
  domain/
    types.ts          内部数据模型
    metrics.ts        五态标签、颜色与格式化
    summarize.ts      逐指标汇总与筛选
    evidence.ts       Q1 命中/遗漏/重复与分数展示证据
  views/
    dashboard/SummaryView.vue
    detail/DetailView.vue
    detail/OriginalTextView.vue
  test/               测试路由、setup 与测试数据辅助
```

交互原型与状态口径见 [docs/product/dashboard.md](../docs/product/dashboard.md)。

## 状态语义

| 内部状态 | 展示 | 规则 |
| --- | --- | --- |
| `valid` + 非零 | 有效 | 进入均值与有效题集 |
| `valid` + `0` | 有效零分 / `0.000` | 有效，不得显示“无数据” |
| `not_applicable` | 不适用 | 不进入均值 |
| `missing` | 数据缺失 | 不进入均值，不得补 0 |
| `scoring_failed` | 评分失败 | 不进入均值，不得补 0 |
| `not_run` | 未评分 | 不进入均值，不得补 0 |
| `not_run` + `context_missing` | 待补充上下文（忠实度暂不可评） | 仅忠实度；保留缺失状态 |
| `not_applicable` + `multi_turn_unsupported` | 当前接口暂不支持多轮 | 整题单列，不进入单轮总分 |
| 问答状态 `error` | 执行失败 | 保留后端 `error`；检索可评分失败、生成未评分 |
| `scenario = "refusal"` | 预期拒答 | 正常完成问答时检索不适用。执行失败时保留后端失败状态 |
| `response.status = "refused"` | 实际拒答 | 独立于上下文是否缺失 |
| 上下文缺失标志 | 待补充上下文（忠实度暂不可评） | 不是 `pending_context` 问答状态；不影响实际拒答与相关性 |

## R1 历史记录 · Issue #22 验收与复测

[Issue #22](https://github.com/garry7889/QualityGuardian/issues/22) 在 PR #17 的基础上修正了拒答判断、排名截断、异常文案、忠实度汇总、场景名称及数据源提示。具体输入、预期结果和人工核验步骤见[看板验收表](../docs/product/dashboard.md#issue-22-验收表)。

### 默认检查

从仓库根目录打开新的 PowerShell 终端。首次运行时先按上文安装前端依赖。

```powershell
pwsh -NoProfile -File ./scripts/check-examples.ps1
Set-Location frontend
npm run typecheck
npm test
npm run build
```

| 检查 | 本轮结果 |
| --- | --- |
| 固定样例 Q1 | PASS，Recall@3 为 0.5，Precision@3 为 1/3 |
| 类型检查与生产构建 | 均通过。主 JS 文件约 615 kB，超过 Vite 的 500 kB 提示线 |
| 默认 Vitest | 8 个测试文件共 **44 项通过**，比 PR #17 增加 10 项。另有 10 项 HTTP 用例默认跳过 |
| 单独启用 H01–H10 | 本机 FastAPI 与专用 SQLite 连续两轮均 **10/10 通过** |

### 验证范围

- 自动化覆盖单轮汇总、逐题证据、筛选返回、异常状态和接口映射。浏览器中的人工验收仍待完成。
- HTTP 验收使用模拟问答。真实 T7-2 Q5、真实裁判及多轮历史回放均未在本轮验证。
