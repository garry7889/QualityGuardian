# 前端 · QualityGuardian R1 看板

本目录负责把后端评估结果展示成两个可复核的视图：**单轮汇总**和**逐题明细**。R1 先用 `examples/` 的固定 Q1 离线样例验证状态与交互，真实 API 就绪后再替换数据源。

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

默认批次是 `R1-Q1-001`（Q1 离线验收样例）。切换批次下拉可见三个补充样例：

| 批次号 | 用途 |
| --- | --- |
| `R1-Q1-001` | Q1 验收：Recall@3=0.5、Precision@3=1/3、命中 B、遗漏 A、生成未评分 |
| `R1-STATES-001` | 五态与两项过渡态：有效零分、不适用、数据缺失、评分失败、未评分、待补充上下文、不支持多轮 |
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

后续接 R1 后端时，使用 HTTP 数据源（当前为拟议端点，待后端正式确认）：

```powershell
$env:VITE_DATA_SOURCE = 'http'
$env:VITE_API_BASE_URL = 'http://127.0.0.1:8000'
npm run dev
```

- `src/api/index.ts` 选择数据源；组件只依赖 `QualityApi` 接口。
- `src/api/adapters.ts` 是唯一读取 `case_id`、`reference_chunk_ids`、`ranked_chunk_ids`、`generation_context` 等上游字段名的位置。
- `src/api/httpApi.ts` 当前使用拟议路径 `/api/v1/evaluation/batches` 和 `/api/v1/evaluation/batches/{batchId}`；真实契约确认后只改该文件与 adapter。
- 前端代码不写入后端或上游 API Key、SSH 密码或真实用户资料；联调鉴权应由后端代理 / 同源部署处理。
- 若后端未就绪，`VITE_DATA_SOURCE=http` 会直接报 HTTP 错误；不要用它替代离线验收。

## 目录

```text
src/
  api/
    adapters.ts       上游 snake_case → 内部模型
    httpApi.ts        后续 HTTP 边界（拟议路径）
    sampleData.ts     本地 Q1 与补充状态样例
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
| `not_run` + `context_missing` | 待补充上下文（忠实度暂不可评） | 保留缺失状态 |
| `not_applicable` + `multi_turn_unsupported` | 当前接口暂不支持多轮 | 整题单列，不进入单轮总分 |

## 验收与已知限制

当前自动化测试覆盖 20 个用例：Q1 汇总/明细、无有效题、有效零分、五态计数、命中遗漏分数、待补充上下文、多轮提示、批次与筛选返回保持，以及上游字段隔离。

已验证：

- `npm run typecheck`
- `npm run test`（20 passed）
- `npm run build`
- Q1 明细页面在浏览器中可查看 A/B 原文、命中 B / 遗漏 A、Recall 1/2、Precision 1/3 与生成“未评分”。

尚未验证 / 待后端确认：

- HTTP 路径、响应信封与鉴权方式（当前 HTTP 适配器是拟议契约）。
- 真实上游是否把多轮题标记为 `unsupported_multi_turn`；样例中按该状态与 `R1-STATES-001` 批次演示。
- 仍不包含 P1 的雷达图、趋势图、分组对比、真实裁判触发与多轮历史回放。
