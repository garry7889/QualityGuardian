# 前端 · QualityGuardian R1 看板

前端将后端的逐题评分、问答状态和证据整理为**单轮汇总**与**逐题明细**。默认使用本地样例。切换到 HTTP 模式后，前端通过[批次接口](../docs/development/contract.md)读取评测结果。

技术栈：Vue 3 + Vite + TypeScript + ECharts + Vue Router。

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
| `/` | R1 单轮汇总 |
| `/batches/:batchId/cases/:caseId` | R1 逐题明细 |

默认批次是 `R1-Q1-001`（Q1 离线验收样例）。切换批次下拉可见四个补充样例：

| 批次号 | 用途 |
| --- | --- |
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

接 R1 后端时，使用 HTTP 数据源（按 `docs/development/contract.md` 的已确认接口）：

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
    RetrievalBarChart.vue   ECharts 检索均值柱状图，0–1 刻度，无有效题时不画 0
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

## Issue #22 验收与复测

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
