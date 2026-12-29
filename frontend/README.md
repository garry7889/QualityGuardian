# 前端 · QualityGuardian R1 看板

本目录负责把后端评估结果展示成两个可复核的视图：**单轮汇总**和**逐题明细**。R1 先用 `examples/` 的固定 Q1 离线样例验证状态与交互，同时按最新[接口约定](../docs/development/contract.md)对齐真实 HTTP 数据源；PR #17 评审清单 01–06 与 PO 复审条件均已完成，已同步最新 develop 并用本机后端跑通 HTTP QA H01–H10。

技术栈：Vue 3 + Vite + TypeScript + ECharts + Vue Router。

## 环境与安装

- Node.js **>= 20.19**
- npm（推荐用 `npm ci` 复现锁文件）
- 不需要数据库、后端服务或任何 API Key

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

先按 [docs/development/r1-qa-retest.md](../docs/development/r1-qa-retest.md) 启动本机后端（默认 `127.0.0.1:18011`），再执行：

```powershell
$env:VITE_DATA_SOURCE = 'http'
$env:VITE_API_BASE_URL = 'http://127.0.0.1:18011'
$env:QA_R1_HTTP = '1'
npm run test -- qa/r1-http.spec.js --reporter=verbose
```

QA 用例会向专用 SQLite 后端导入 Q1、Q2、Q3 合成题、发布并启动评测，再通过前端 `qualityApi` 与汇总函数复核 H01–H10。不要指向共享业务库。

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
| `scenario = "refusal"` | 预期拒答 | 独立于实际回答；检索指标不适用 |
| `response.status = "refused"` | 实际拒答 | 独立于上下文是否缺失 |
| 上下文缺失标志 | 待补充上下文（忠实度暂不可评） | 不是 `pending_context` 问答状态；不影响实际拒答与相关性 |

## 验收与已知限制

当前自动化测试覆盖 **8 个测试文件、34 个用例**：Q1 汇总/明细、无有效题、有效零分、五态计数、命中遗漏分数、待补充上下文、多轮/执行失败、预期与实际拒答、上下文独立性、数据异常、批次与筛选返回保持、上游字段隔离，以及 HTTP 路径与后端 `scores` 映射；`frontend/qa/r1-http.spec.js` 的 10 项真实 HTTP 验收默认跳过，设置 `QA_R1_HTTP=1` 后单独运行。

已验证：

- `npm run typecheck`
- `npm run test`（34 passed，10 skipped）
- `npm run build`
- 真实 HTTP：`QA_R1_HTTP=1` 后 H01–H10 **10/10 通过**（本机后端、专用 SQLite、Q1 运行号）
- Q1 明细页面在浏览器中可查看 A/B 原文、命中 B / 遗漏 A、Recall 1/2、Precision 1/3 与生成“未评分”。
- `S-NA` 不显示 `0/3` 或有效零分说明；`S-ZERO` 仍显示有效零分；`S-PEND` 仅忠实度待补充上下文。
- 未筛选时 KPI 显示“整批汇总”；应用筛选后显示“当前筛选子集”，避免与整批总分混淆。

尚未验证 / 待外部确认：

- 真实上游模型与上游检索服务（R1 当前使用模拟适配器）；真实 Q5 联调不在本轮 R1 看板范围内。
- 仍不包含 P1 的雷达图、趋势图、分组对比、真实裁判触发与多轮历史回放。
