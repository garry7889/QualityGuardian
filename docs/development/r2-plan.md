# R2 迭代任务总单与 GitHub Issue 清单

> **适用阶段**：R2（四项指标可复核、LLM 自动裁判与 RAGAS 对照、自动重试与真接口渐进联调、ECharts 雷达图与分组对比看板）。
>
> **上游依据**：[产品待办列表（含 R2 裁判拍板）](../product/backlog.md)、[需求分析说明书 28 项评审稿](../product/T7-3-需求分析说明书-28项评审稿.docx)（第 08 节）、[R1 任务总单](r1-plan.md)、[R1 QA 复测记录](r1-qa-retest.md)、[T7-1 / T7-2 联调进展](../collaboration/README.md)。

---

## 一、本轮目标、范围优先级与前提结论

### 1. R2 故事范围与优先级（共 46 点：先保 38 点 M，再做 8 点 S）

| 工作包 | 故事编号 | 点数 | 优先级与范围说明 |
| --- | --- | ---: | --- |
| **2.1 题集补全与映射** | `US10`、`US25` | 6 | **必做（M）**：复核四类场景标注，获取 T7-1 同代次 170 条子块清单后完成 40 道可答题 `reference_chunk_ids` 映射与 10 道拒答题查证，交付正式版 50 题清单及缺项记录 |
| **2.2 真实执行与容错** | `US11`、`US26`（M）+ `US12`（5 点，S） | 15 | **先保 10 点 M**：执行器接入 T7-2 同步适配器与 T7-1 检索/清单适配、实现自动重试（首次超时自动重试，连续 3 次记失败，业务拒答不重试）及四项问答指标核验；`US12`（人工单独重跑最终失败题）为 **S 级缓冲项**（延期仍须验收自动重试与失败留痕） |
| **2.3 自动裁判与复核** | `US13`、`US14`（M）+ `US15`（3 点，S） | 16 | **先保 13 点 M**：接入 DeepSeek 自动裁判（`Faithfulness` 原子事实占比、`Relevancy` 取 `0 / 0.5 / 1`）与 **RAGAS 忠实度单列对照**，保留提示词、版本、理由与异常原因；`US15`（系统内登记人工复核意见）为 **S 级缓冲项**（延期仍须提交离线人工抽查复核表） |
| **2.4 看板升级** | `US16`、`US17`、`US18` | 9 | **必做（M）**：ECharts 雷达图、四类场景分组对比、低分筛选与单题回查（图表与列表共用同一筛选条件，缺失/失败/不适用严禁绘成 `0` 分） |

> 若 R2 工期吃紧，经 PO 确认可将 `US12`（5 点）或 `US15`（3 点）顺延至 R3 补验；顺延须在看板登记原因、影响与补验轮次，未交付项不计入 R2 完成点数。

### 2. 已拍板的 R2 关键约束（防踩坑底线）
- **裁判模型与预算（PR #23 已拍板）**：默认 **DeepSeek（`deepseek-chat`）**，通过 OpenAI 兼容接口接入；`base_url`、`api_key`、`model` 与超时参数全部经 `.env` 注入，严禁入仓或打印明文。R2–R3 总预算上限 **50 元（CNY）**，后端必须配置并发上限、单题重试上限与失败熔断。
- **RAGAS 忠实度对照**：锁定 `ragas` 版本到 `backend/requirements.in` 并在运行快照中记录；按题并列本组分、RAGAS 分、差值、输入与排除原因，严禁拿本组分填补 RAGAS 空值。
- **跨组降级口径（离线可验、真联调可插拔）**：
  - T7-2 已确认走**方案 A**（切接 T7-1 原始 64 位小写十六进制 SHA-256 `chunk_id`）；当前待 T7-2 回传首题 `qa_q5.json`、关联检索记录及 SSH 密码/ED25519 指纹，待 T7-1 导出 170 条子块正文清单。
  - 在拿到真实 `generation_context` 前：`Relevancy`（不依赖生成上下文）可直接实测；`Faithfulness` 与 RAGAS 先用离线/脱敏模拟上下文打通全链路与自动化验收，真实运行缺上下文时统一标 `context_missing`，严禁拿 `retrieved_chunk_ids` 或 `citations` 拼造上下文。
  - 8 道指代消解题（`requires_multi_turn: true`）在 T7-2 支持多轮或提供本地完整版 `traces` 快照前继续单列，不混入单轮总分。

---

## 二、R2 角色调整与五人任务总览表

> **R1 → R2 角色互换与交接现状**：本轮**前端（FE）与测试（QA）互换**——由 **王天航** 接任 **R2-FE**，**席子家** 接任 **R2-QA**。
> - **R1 闭环状态**：R1 前端修复（#24）、V2 界面优化与 R1→R2 视觉交接口径（#28/#31）及 R1 稳定基线发布至 `main`（#32）均已完成，R2-FE 与 R2-QA 可直接基于最新 `develop` 开工。

| Issue 槽位 | 认领人与角色 | GitHub Issue 标题 | 覆盖故事与依赖 | GitHub Issue 号（建完回填） |
| --- | --- | --- | --- | --- |
| R2-BE | 吴玥呈（架构与后端） | `[R2][BE] 实现 DeepSeek 裁判、RAGAS 对照、自动重试与真接口适配` | US11/13/14/26（M）+ US12/15 后端接口与 `pending_check` 核验（已合入 `develop`：PR #30） | 已随 PR #30 闭环 |
| R2-FE | 王天航（前端与交互，原 QA 互换） | `[R2][FE] 实现 ECharts 雷达图、四类场景分组、裁判明细与重跑/复核交互` | US16/17/18（M）+ US12/15 与 `pending_check` 前端对接（已合入 `develop`：PR #36） | #34 |
| R2-QA | 席子家（质量与交付，原 FE 互换） | `[R2][QA] 完成 R2 裁判/RAGAS/重跑与核验边界验收及 Q5 真联调` | 覆盖 US10–18/25/26 及 `/retry`、`/resolve`、`/reviews` 边界验收（进行中：`test/r2-qa-judge-e2e`） | #35 |
| R2-PO | 李子曦（产品负责人） | `[R2][PO] 完成 50 题正式版映射定稿、裁判 Prompt 校准与人工抽查评审` | US10/25（M）+ 人工抽查标尺；已完成 50 题初审、Prompt 评审与看板验收，待 170 子块清单与试评抽查 | #26 |
| R1-收尾 / PO-UI | 李子曦（产品负责人） | `[R1][PO] 评审前端界面优化并确认 R1→R2 视觉交接口径` | 已完成（PR #31 归档 V2 视觉基线，PR #32 合入 `main`） | #28 |
| R2-SM | 宫正（Scrum Master / 集成） | `[R2][SM] 推进 R1 关单燃尽图更新、催收跨组回件与维护 R2 集成基线` | 持续推进；跟进 T7-1 170 子块清单、T7-2 首题回执与 SSH 凭据 | #27 |

---

## 三、GitHub Issue 正文（直接复制创建）

### Issue 1 · 后端（R2-BE）

**标题**：`[R2][BE] 实现 DeepSeek 裁判、RAGAS 对照、自动重试与真接口适配`

```markdown
## 目标
在 R1 离线闭环基础上完成 R2 后端核心能力：DeepSeek 自动裁判（忠实度 + 相关性）、RAGAS 忠实度同批对照、执行器自动重试与真实适配接入、以及面向 R2 看板的聚合与人工复核接口。优先保证 38 点 M 项全绿，`US12`/`US15` 按缓冲项预留并争取同步交付。

## 参考资料
- `docs/product/backlog.md`（第六节：DeepSeek `deepseek-chat` 选型、50 元预算与 RAGAS 降级口径）
- `docs/product/T7-3-需求分析说明书-28项评审稿.docx`（第 08 节 R2 任务 2.2 / 2.3）
- `docs/development/T7-3-详细设计与评测集复查清单.md`（B1–B6 接口与存储约束）
- `docs/collaboration/README.md`（T7-1 64 位 SHA-256 `chunk_id` 与 T7-2 方案 A 口径）

## 任务清单
### 必须完成（M 项核心）
- [ ] **DeepSeek 自动裁判（`backend/evaluation/judge/`）**：通过 OpenAI 兼容接口接入 `deepseek-chat`（`base_url`/`api_key`/`model`/超时全走 `.env`），实现 `Faithfulness`（原子事实拆分 + 上下文证据定位，得分 = 有支持事实数 ÷ 总事实数，无事实时记 `not_applicable`，缺 `generation_context` 严格记 `context_missing`）与 `Relevancy`（固定量表 `0 / 0.5 / 1`，依赖问题、历史、回答与标答意图，可先行实测）
- [ ] **裁判可复现与预算熔断**：持久化裁判模型名、参数与提示词快照，记录裁判评分理由与失败原因（`judge_failed` 不入有效分母）；配置单批最大并发、单题重试上限与预算/异常熔断（贴合 R2–R3 总预算 50 元上限）
- [ ] **RAGAS 忠实度对照**：锁定 `ragas` 版本到 `backend/requirements.in` 并重编 `requirements.txt`；同批并列输出自研忠实度、RAGAS 忠实度、差值、输入快照与排除原因，严禁以自研分填补 RAGAS 空值
- [ ] **执行器自动重试与真实适配（`backend/runner/`、`backend/adapters/`）**：打通 `adapters/qa` 真实同步调用 T7-2 与 `adapters/knowledge`（支持导入 T7-1 170 条子块清单及调用 `/retrieve`）；首次超时按配置自动重试（连续 3 次超时记失败，鉴权/非 200 错误直接记失败，业务拒答 `INSUFFICIENT` 单列不重试）；单题失败不阻塞整批，汇总按题仅计最终有效态一次，严禁跨请求拼接
- [ ] **R2 看板聚合接口**：扩展汇总与明细 API，返回四项指标均值/有效题数、按四类场景（direct / multi_hop / refusal / coreference）分组统计、雷达图所需维度数据、裁判理由/原子事实及 RAGAS 对照字段，并同步更新 `backend/README.md` 与迁移脚本（SQLite + MySQL 双库可跑）

### 缓冲项（S 项，视工期交付）
- [ ] **US12 人工重跑最终失败题**：新增「仅重跑指定批次最终失败题」接口，沿用原运行配置新建尝试记录，拒绝重跑已成功题，保持全部历史尝试可回查且汇总不重复计数
- [ ] **US15 系统内人工复核留痕**：新增逐题人工复核意见写入与查询接口，独立保存复核结论与备注，不覆写原模型裁判得分

## 验收标准
- 离线模拟裁判/测试桩下全套单元测试与集成测试在 SQLite 与 MySQL 均通过（含两条事实仅一条有依据得 `0.5`、无事实 `not_applicable`、裁判异常 `judge_failed` 不入分母、10 题中 1 题失败→重试/重跑去重、RAGAS 并列不覆写空值）
- 真实调用 DeepSeek 验证单题 `Relevancy` 与带模拟上下文的 `Faithfulness` + RAGAS 输出可复算、可回查版本与理由，且出站请求严格不向 T7-2 泄露 `ground_truth` 与 `reference_chunk_ids`
- 运行 `pwsh -NoProfile -File ./scripts/check-examples.ps1` 与 `pytest backend/tests -q` 通过

## 协作提醒
- 从 `develop` 切短期分支（如 `feature/r2-be-judge-runner`），PR 描述写 `Closes #<本Issue号>`
- 严禁提交 `.env`、DeepSeek Key、T7-1/T7-2 凭证或未脱敏联调日志
```

---

### Issue 2 · 前端（R2-FE · 角色互换：王天航接任）

**标题**：`[R2][FE] 实现 ECharts 雷达图、四类场景分组、裁判明细与重跑/复核交互`

```markdown
## 目标
基于已闭环的 R1 V2 前端基线接管 `frontend/`，完成 R2 核心可视化（ECharts 雷达图、四类场景分组对比、低分筛选）与自动裁判/RAGAS 明细展示，并按后端已落地契约对接失败题重跑（US12）、人工复核（US15）与待核验状态（`pending_check`）提示。

## 参考资料
- `docs/product/dashboard.md`（重点对齐第 10 节：R1→R2 视觉 Token、反框套框、色彩降噪与布局扩展位）
- `frontend/src/charts/chartTheme.ts`（必须复用 `CHART_COLORS`、`formatChartScore` 与坐标/提示基线）
- `docs/development/contract.md`（待 `feature/r2-be-judge-runner` 合入 `develop` 后核对 R2 完整接口字段）
- `docs/product/backlog.md`（五态不混零分底线与 R2 裁判/RAGAS 口径）

## 任务清单
### 必须完成（M 项核心）
- [ ] **复用 V2 扩展位与主题**：在 `AppHeader.vue` 的 `.header-nav` 按需挂接 R2 视图导航，图表统一复用 `frontend/src/charts/chartTheme.ts`，保持 `1024px+` 视口下 `CaseTable.vue` 无横向裁切
- [ ] **ECharts 四项指标雷达图（US16）**：在汇总页使用 `0–1` 刻度雷达图展示 `Recall@k`、`Precision@k`、`Faithfulness`、`Relevancy` 均值及有效题数；无基线轮次显式标注「无基线」；任意指标为 `missing` / `not_applicable` / `scoring_failed` / `not_run` / `context_missing` 时严禁折算或绘成 `0`
- [ ] **四类场景分组对比图（US17）**：按 `single_hop`（正向问答）/ `multi_hop` / `refusal` / `coreference` 分组柱状对比（`0–1` 刻度与浅灰背景槽），点击分组直接联动筛选下方题目列表，图表与列表共用同一筛选条件
- [ ] **低分筛选与逐题裁判明细（US18）**：支持低分/失败/拒答/场景筛选；在 `DetailView.vue` 右侧「回答质量」区纵向扩展 `Faithfulness`（原子事实拆解与证据定位）、`Relevancy`（`0 / 0.5 / 1` 与理由）及 **RAGAS 忠实度对照**（本组分 vs RAGAS 分、差值、版本与排除原因），延续「文字 + 色彩」双重状态区分
- [ ] **多尝试留痕与 `pending_check` 兼容**：在单题明细展示同题历次 `attempts`（状态、耗时、失败原因、核验结果），当批次处于 `pending_check` 导致看板详情返回 `409` 时给出清晰的「存在待核验请求」提示而非白屏报错

### 对接后端已实现交互（S 项：US12 / US15）
- [ ] **US12 失败题重跑入口**：对接 `POST /runs/{run_id}/retry`，支持触发「仅重跑最终失败题」并展示重跑进度与新增尝试；对后端返回的 `409`（含 `pending_check` / 无失败题 / 运行中）给出明确反馈
- [ ] **US15 人工复核面板**：在明细页「回答质量」区对接 `POST /reviews` 与 `GET /reviews?score_id=...`，按 `score_refs` 提交结论与备注，独立展示历次追加复核记录且不覆写模型原分；遇到旧 `revision` 返回 `409` 时提示刷新后重试

## 验收标准
- 离线样例模式与连接 R2 本机 FastAPI 的 HTTP 模式均可完整渲染雷达图、分组对比、低分筛选、裁判/RAGAS 明细及重跑/复核交互
- 切换场景筛选后，雷达图、分组图、有效题数分母与下方列表严格同步；从明细返回保留批次与筛选上下文
- `npm.cmd run typecheck`、`npm.cmd run test`、`npm.cmd run build` 全绿；更新 `frontend/README.md` 与 R2 关键界面截图至 `docs/product/screenshots/`

## 协作提醒
- 从最新 `develop` 切短期分支（如 `feature/r2-fe-radar-judge`），PR 描述写 `Closes #<本Issue号>`；后端 `feature/r2-be-judge-runner` 合入 `develop` 前可先用离线样例 + 契约字段并行开发
- 严禁在前端代码中写入任何 API Key
```

---

### Issue 3 · 测试与交付（R2-QA · 角色互换：席子家接任）

**标题**：`[R2][QA] 完成 R2 裁判/RAGAS/重跑与核验边界验收及 Q5 真联调`

```markdown
## 目标
正式接任 R2-QA：针对已落地的 R2 后端（DeepSeek 裁判、RAGAS 对照、自动重试/重跑、回执核验 `pending_check` 与人工复核）及 R2 前端看板建立完整自动化验收体系，并在上游回执与 SSH 凭据到位后完成首题 D09 Q5 真实端到端联调验算。

## 参考资料
- `docs/development/r1-qa-retest.md` 与 `docs/development/test-cases.md`（R1 隔离环境复测范式与用例表）
- `docs/development/contract.md`（含 R2 重跑 `/retry`、复核 `/reviews` 与核验回执 `/resolve` 契约）
- `docs/product/backlog.md`（F03、F05、F06、F07 验收例与第六节预算/RAGAS 约束）
- `docs/collaboration/README.md`（首题 Q5 联调口径与脱敏规范）

## 任务清单
- [ ] **扩展验收用例表（`docs/development/test-cases.md`）**：补齐 R2 自动裁判、RAGAS 对照、自动重试/人工重跑、`pending_check` 回执核验、人工复核与场景分组筛选的手算预期与判据
- [ ] **裁判与 RAGAS 边界验收**：复验两条原子事实仅一条有支持得 `0.5` 并定位无支持项、无事实记 `not_applicable`、`Relevancy` 落在 `0 / 0.5 / 1`、缺上下文记 `context_missing`、裁判失败记 `judge_failed` 不入分母、RAGAS 失败或空值不被自研分覆盖；核验后端 SQLite 与 MySQL 双库执行 `002_r2.sql`、`003_receipt_resolution.sql` 迁移及全量 `pytest` 通过
- [ ] **容错重试、重跑（US12）与核验回执（`pending_check`）验证**：
  - 构造超时自动重试（退避 1s/2s、连续 3 次记失败）、业务拒答 `INSUFFICIENT` 不重试、出站请求不泄露 `ground_truth` / `reference_chunk_ids`；
  - 验 `POST /runs/{run_id}/retry`：重跑去重不重复计数、选成功/跳过/`pending_check` 题返 `409`、执行成功但仅裁判失败的题禁止重发问答；
  - 验 `POST /runs/{run_id}/cases/{case_id}/resolve`：`pending_check` 期间看板详情返 `409`、`processed` 补录（含同幂等组缓存回执 A/B 校验与 `422`/`409` 拦截）、`not_received` 转 `failed` 后才允许重跑、`unknown_or_stale_chunk` 拒绝混算
- [ ] **人工复核（US15）验证**：验 `POST /reviews` 追加留痕不覆写原模型分、`GET /reviews?score_id=...` 回查一致、旧 `revision` 写入返回 `409`
- [ ] **前后端 R2 HTTP 联调复测**：扩展 `frontend/qa/` 自动化脚本，在干净隔离环境核验雷达图、场景分组筛选一致性、裁判与 RAGAS 明细、缺值不画 `0` 分、重跑与人工复核交互，产出 `docs/development/r2-qa-retest.md`
- [ ] **首题 Q5 真实端到端联调验算**：待 T7-2 回传脱敏 `qa_q5.json`、关联检索记录及 SSH 凭据后，本地跑通通道与首题《FAQ》Q5（`kb: "it"`，`top_k: 3`），核对 `decision`、64 位 T7-1 `retrieved_chunk_ids`、`citations`、`latency_ms` 并留存脱敏验算记录

## 验收标准
- R2 边界测试、双库迁移复测与前后端 HTTP 联调脚本在干净环境全绿，保留完整复现命令与差异清单
- 真实联调记录完全脱敏，不含任何 API Key、SSH 密码、指纹或完整认证头；不代签人工验收结论

## 协作提醒
- 从最新 `develop` 切短期分支（如 `test/r2-qa-judge-e2e`），PR 描述写 `Closes #<本Issue号>`
- 严禁将任何凭证、`.env` 或含明文认证头的截图提交进仓库
```

---

### Issue 4 · 产品负责人（R2-PO）

**标题**：`[R2][PO] 完成 50 题正式版映射定稿、裁判 Prompt 校准与人工抽查评审`

```markdown
## 目标
推动 50 题评测集从草稿状态升为可发布正式版（`US10`、`US25`），把控 R2 自动裁判提示词与评分标尺一致性，组织人工抽查核对，并在工期受限时决策 `US12`/`US15` 缓冲项取舍。

## 参考资料
- `docs/product/T7-3-评测集-50题标注草稿.json`
- `docs/development/T7-3-详细设计与评测集复查清单.md`（A1–A5 剩余复核项）
- `docs/product/backlog.md`（第六节 R2 裁判拍板）
- `docs/collaboration/snapshots/t7-1-11docs-version-health-2026-12-28.json`

## 任务清单
- [ ] **剩余 40 题复核与 10 题拒答查证**：继首批 10 题后完成剩余 40 题逐题审核，补齐 10 道拒答题的 `negative_check`（核验授权范围内确无依据、记录查证版本/查证人/日期，区分 `QG-041` 已知规则与未知到货日）
- [ ] **40 道可答题真实分块映射（US10/US25）**：拿到 T7-1 同代次 170 条子块正文清单后，完成 40 道可答题 `reference_chunk_ids` 绑定（保留 `doc_id`、`generation`、`content_hash` 与证据要点对应关系），确认满足发布门禁并将 `publishable` 更新为 `true` 归档正式版
- [ ] **裁判 Prompt 评审与人工抽查校准**：评审后端 `Faithfulness` / `Relevancy` 提示词与量表（`0 / 0.5 / 1`）；在 R2 试评跑出后抽查低分、拒答与争议样本，输出人工抽查复核表（对比自研裁判 vs RAGAS vs 人工判断，若 `US15` 延期则以此表作交付底线）
- [ ] **R2 范围与看板验收**：核验 R2 前端雷达图/场景分组/缺值展示是否符合业务语义；若工期吃紧，及时书面拍板 `US12`（5 点）或 `US15`（3 点）是否顺延至 R3

## 验收标准
- 50 题正式版评测集通过校验与发布门禁（40 题映射真实 64 位 `chunk_id`、10 题拒答查证闭环、无 `pending` 遗留）
- 有明确的裁判 Prompt 评审结论、人工抽查复核记录及 R2 验收意见留痕

## 协作提醒
- 文档与评测集更新走短期分支（如 `docs/r2-po-dataset-release`），PR 描述写 `Closes #<本Issue号>`
```

---

### Issue 5 · 敏捷教练 / 集成（R2-SM）

**标题**：`[R2][SM] 推进 R1 关单燃尽图更新、催收跨组回件与维护 R2 集成基线`

```markdown
## 目标
完成 R1 收尾关单与燃尽图真实扣点，紧盯跨组最后 3 项外部回件不让 R2 真实联调悬空，维护 R2 看板流转、角色互换交接顺畅与 `develop` / `main` 集成质量。

## 参考资料
- `docs/development/r1-plan.md` 与 `docs/development/r2-plan.md`
- `docs/development/r1-qa-retest.md`
- `docs/collaboration/README.md`、`t7-1-sync-reply.md`、`t7-2-sync-followup.md`
- `docs/development/workflow.md` 与 `AGENTS.md`

## 任务清单
- [ ] **R1 结项与燃尽图更新**：跟进席子家合入 R1 前端最后修复、王天航跑绿 `H01–H10` 后关闭 R1 全部 5 张 Issue；按真实 DoD 完成节点更新 T9 燃尽图（真实反映进度，不编造平滑线），并与团队确认是否将 R1 稳定版本合入 `main`
- [ ] **R2 看板启动与角色交接跟踪**：将本轮 5 张 `[R2]` Issue 挂入 GitHub Project 看板，跟踪 FE（王天航）与 QA（席子家）交接顺畅、无阻塞
- [ ] **跨组回件闭环催收（3 项关键项）**：
  - ① 催收 T7-1 导出与快照同代次的 **170 条子块逐块正文与编号清单**（并同步 `text-embedding-v4` 真实 Key 启用计划）；
  - ② 催收 T7-2 完成切接 T7-1 后回传首题脱敏 **`qa_q5.json` + 关联检索记录**，以及私信补齐 **SSH 密码与 ED25519 指纹**；
  - ③ 跟进 T7-2 确认 R2 后期获取真实 `generation_context`（云端补充或本地完整版 `traces` 脱敏导出）的时间窗口
- [ ] **PR 门禁与课程交付提醒**：把关所有合入 `develop` 的 PR 不含 `.env`、DeepSeek/T7-1/T7-2 密钥或原始 `.docx` 误改，持续提醒全员同步维护个人 T8 详设稿与 Agent 使用记录

## 验收标准
- R1 关单与燃尽图数据有真实 PR/复测链接支撑；R2 看板 5 张卡状态实时准确
- 跨组 3 项回件进展均脱敏同步至 `docs/collaboration/README.md`

## 协作提醒
- 文档与协作记录更新走短期分支（如 `docs/r2-sm-sync`），PR 描述写 `Closes #<本Issue号>`
```

---

### Issue 6 · 产品负责人前端界面专项（R1-收尾 / PO-UI 小单）

**标题**：`[R1][PO] 评审前端界面优化并确认 R1→R2 视觉交接口径`

```markdown
## 目标
在 R1 前端最后修复与界面优化阶段，以 PO 视角完成实机界面走查、给出具体优化意见并完成终验签收，确保美化调整不破坏业务状态语义，同时为 R2-FE（王天航）接手确立统一的视觉与交互基线。

## 参考资料
- `docs/product/dashboard.md` 与 `docs/product/screenshots/`
- `docs/product/backlog.md`（五态及暂不可评状态区分底线）
- `docs/development/r1-qa-retest.md`（H01–H10 联调状态核对）

## 任务清单
- [ ] **实机走查当前 R1 前端界面**：核对汇总页、逐题明细页、原文高亮回查与筛选返回流程，整理一份清晰的 UI/UX 优化建议清单（信息层级、排版密度、中文文案与交互反馈）同步给前端（席子家）
- [ ] **业务底线核验**：确认界面优化后仍清晰区分 `0 分`、`不适用`、`数据缺失`、`评分失败`、`未评分` 以及「待补充上下文」「当前接口暂不支持多轮」，不存在将缺失或失败误渲染为 `0` 的情况
- [ ] **复审优化后的页面与截图**：复核前端修改效果，确认更新后的关键页面截图归档至 `docs/product/screenshots/`，并与 R2-FE（王天航）对齐 R2 雷达图/分组图沿用的视觉风格
- [ ] **签收放行**：在对应 PR 下留存 PO 验收意见，确认放行 R1 关单及后续 `develop → main` 稳定基线发布

## 验收标准
- 前端本轮界面优化项全部有明确的 PO 走查意见与复审确认记录
- 五类核心指标状态与两项暂不可评提示在优化后仍准确、无歧义，且 R1→R2 视觉交接口径清晰可复用

## 协作提醒
- 评审结论可直接记录在本 Issue 与对应前端 PR 评论中；如同步更新 `docs/product/dashboard.md` 或截图，走 `docs/` 短期分支合回 `develop`
```
