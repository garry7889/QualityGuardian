# R1 迭代任务总单与 GitHub Issue 清单

> **适用阶段**：R1（工程初始化、离线最小闭环与首题联调准备）。
>
> **上游依据**：[产品待办列表](../product/backlog.md)、[架构索引](architecture.md)、[离线样例约定](contract.md)、[T7-1 / T7-2 联调进展](../collaboration/README.md)。

---

## 一、本轮目标与三组对接关键结论

本轮（R1）不等待 T7-1 / T7-2 全部能力补齐，先用本地离线样例打通「导入校验 → 模拟跑批 → 检索计算 → 汇总与逐题溯源」，并同步准备首题联调。

已确认的跨组约束（脱敏摘要，详见 [docs/collaboration/README.md](../collaboration/README.md)）：
- **T7-2 为同步 JSON 接口（非流式）**：请求体仅允许 `question`、`kb`、`top_k`（1–8），多传字段返回 `422`；响应通过 `decision`（`ANSWER` / `INSUFFICIENT`）区分正常与拒答，返回 `retrieved_chunk_ids`、`cited_chunk_ids`、`citations`、`trace_id`、`latency_ms`。本轮无需开发 SSE 断流解析，非流式下首字耗时改记总耗时 `latency_ms`。
- **11 份共享文档按三库划分**：`travel`（差旅 1 份）、`people`（员工手册、考勤 2 份）、`it`（含信息安全规范共 8 份），正式评测建议分库指定 `kb`。
- **两项暂不可评状态需单列展示**：T7-2 暂未返回实际入模上下文，忠实度与 RAGAS 标「待补充上下文，暂不可评测」；暂不支持多轮历史，先测 42 道单轮题，8 道指代消解题单列「当前接口暂不支持多轮」。两项均不得计为或绘制为 `0` 分。
- **首题联调靶标**：《客户常见问题解答.md》（D09）Q5「整机质保期是多久？」（`kb: "it"`，`top_k: 3`；若同时命中 D06 第二条质保及顺延条款，一并核对计入有效出处）。

---

## 二、五人任务总览表

| Issue 槽位 | 建议认领人与角色 | GitHub Issue 标题 | 依赖关系 | GitHub Issue 号（建完回填） |
| --- | --- | --- | --- | --- |
| R1-BE | 吴玥呈（架构与后端） | `[R1][BE] 初始化后端工程与 R1 离线评测最小闭环` | 无外部阻塞（先用离线样例） | 待填写 |
| R1-FE | 席子家（前端与交互） | `[R1][FE] 初始化前端工程与 R1 汇总/逐题明细看板` | 先用离线样例并行，后切后端 API | 待填写 |
| R1-QA | 王天航（质量与交付） | `[R1][QA] 编写检索边界单测、环境复测与首题 Q5 联调验算` | 单测可先行；联调待 SSH 密码与指纹 | 待填写 |
| R1-SM | 宫正（Scrum Master / 集成） | `[R1][SM] 跟进三组联调缺口与维护 R1 看板集成基线` | 持续推进 | 待填写 |
| R1-PO | 李子曦（产品负责人） | `[R1][PO] 50 题评测草稿定稿、分库标记与 R1 验收评审` | `reference_chunk_ids` 待分块清单 | 待填写 |

---

## 三、GitHub Issues 与 Project 极简协作用法

1. **先建 5 个 Issue**：在 GitHub 仓库打开 **Issues → New issue**，直接复制下方第四节的标题与正文逐个创建，并分配给对应成员（Assignees）。
2. **后续随时挂载 Project 看板**：由仓库管理员或 SM 创建 1 个 **Board** 视图 Project（仅保留 4 列：`Todo`、`In Progress`、`In Review`、`Done`），用 `Add item` 把这 5 个 Issue 挂进去即可，无需提前配置复杂字段。
3. **PR 自动联动**：提交 PR 合入 `develop` 时，在描述中写上 `Closes #<Issue号>`（部分完成写 `Refs #<Issue号>`），合并后 Issue 与看板卡片自动更新。
4. **安全红线**：API Key、SSH 连接密码、ED25519 私密联调信息及未脱敏日志严禁写入 Issue、PR 描述或 Git 提交记录。

---

## 四、五张 GitHub Issue 正文（直接复制创建）

### Issue 1 · 后端（R1-BE）

**标题**：`[R1][BE] 初始化后端工程与 R1 离线评测最小闭环`

```markdown
## 目标
初始化后端工程骨架并跑通 R1 离线最小评测闭环（不依赖 T7-1 / T7-2 线上服务），同时按 T7-2 真实同步 JSON 协议预留 `adapters/qa` 适配骨架。

## 参考资料
- `docs/product/backlog.md`（P0 用户故事 US-01 至 US-06 与 8 条业务底线）
- `docs/development/architecture.md` 与 `docs/development/T7-3-质量卫士概要设计说明书.docx`
- `docs/development/contract.md` 与 `examples/`（Q1 离线样例）
- `docs/collaboration/README.md`（2026-12-28 跨组接口确认结论）

## 任务清单
- [ ] 初始化后端运行环境（拟定 Python 3.12 + FastAPI + Uvicorn + Tortoise ORM + MySQL），锁定依赖与环境变量示例 `.env.example`
- [ ] 建立 R1 核心数据表与迁移脚本（题集版本、评估题、证据映射、运行批次、尝试记录、指标评分），外部 `chunk_id` 列保持区分大小写
- [ ] 实现 `backend/evaluation/retrieval/` 纯计算模块（`Recall@k`、`Precision@k`，先截断再去重、重复不补位、短列表分母为 `k`，严格区分 `0 分`、`不适用`、`数据缺失`）
- [ ] 实现 `backend/datasets/` 本地导入校验与版本发布（默认有错阻断，人工确认剔除异常行后可仅发布有效子集）
- [ ] 实现 `backend/adapters/mock/` 读取 `examples/` 并打通 `backend/runner/` 离线执行与存储落盘（按 `run → case → attempt → request` 关联，出站入参严格隔离 `ground_truth` 与 `reference_chunk_ids`）
- [ ] 暴露 R1 最小内部 API（导入、发布、启动运行、查询进度与单轮汇总、查询单题明细），为前端提供可联调接口
- [ ] 按 T7-2 同步 JSON 协议（`POST /api/v1/qa/answer`，仅发送 `question`、`kb`、`top_k`）搭建 `backend/adapters/qa/` 骨架（无需实现 SSE 流式解析，总耗时记 `latency_ms`）
- [ ] 将实测可用的安装、建表、启动与单测命令补入 `backend/README.md`

## 验收标准
- 无网络环境下可复算 Q1，得到 `Recall@3 = 0.5`、`Precision@3 = 1/3`，生成指标显式返回 `not_run`（未评分）
- 空排名计有效 `0` 分，缺排名计 `missing` 不入分母，预期无证据拒答空参考计 `not_applicable` 不入分母
- 响应与题目 `index_version` 不一致时拒绝静默合并
- 运行 `pwsh -NoProfile -File ./scripts/check-examples.ps1` 通过

## 协作提醒
- 请从 `develop` 切短期分支开发（如 `feature/r1-be-offline-loop`），提 PR 合回 `develop` 并在描述中写 `Closes #<本Issue号>`
- 严禁提交 `.env`、API Key 或真实凭据
```

---

### Issue 2 · 前端（R1-FE）

**标题**：`[R1][FE] 初始化前端工程与 R1 汇总/逐题明细看板`

```markdown
## 目标
初始化前端工程并完成 R1 离线最小闭环所需的两个核心视图（单轮汇总 + 逐题明细），先用离线样例跑通交互，后端 API 就绪后平滑切换。

## 参考资料
- `frontend/README.md`
- `docs/product/backlog.md`（US-05、US-06 与五态区分要求）
- `docs/development/contract.md` 与 `examples/`（Q1 离线样例）
- `docs/collaboration/README.md`（新增的两项上游暂不可评状态说明）

## 任务清单
- [ ] 整理并确认 R1 看板交互原型文档 `docs/product/dashboard.md`（供 PO 评审）
- [ ] 初始化前端工程（拟定 Vue 3 + ECharts）并补全 `frontend/README.md` 中的安装、启动与构建命令
- [ ] 在 `frontend/src/api/` 隔离本地样例数据源与后续后端 HTTP 接口，确保内部数据模型独立于上游字段名
- [ ] 实现 R1 单轮汇总视图：展示批次号、数据集版本、索引版本、`k` 值、检索均值与有效题数，分列零分、不适用、数据缺失、评分失败与未评分数量
- [ ] 实现 R1 逐题明细页（`frontend/src/views/detail/`）：并列展示问题、标准答案、实际回答、参考块、有序检索排名、生成上下文、检索得分及原文回查
- [ ] 为五类核心状态与联调过渡状态设计清晰视觉区分：`0 分`、`不适用`、`数据缺失`、`评分失败`、`未评分`，以及「待补充上下文（忠实度暂不可评）」「当前接口暂不支持多轮」提示，严禁渲染为 `0` 分

## 验收标准
- 使用 Q1 样例可从汇总进入单题明细，清晰看到 `Recall@3 = 0.5`、`Precision@3 = 1/3`、命中块 `B`、遗漏块 `A` 与对应原文，生成指标显示「未评分」
- 无有效题时显示「无数据」，有有效零分时显示 `0`，二者视觉与文案明确区分
- 从明细返回列表时保留原筛选与批次状态

## 协作提醒
- 请从 `develop` 切短期分支开发（如 `feature/r1-fe-dashboard-r1`），提 PR 合回 `develop` 并在描述中写 `Closes #<本Issue号>`
- 严禁在前端代码中写入任何后端或上游 API Key
```

---

### Issue 3 · 测试与交付（R1-QA）

**标题**：`[R1][QA] 编写检索边界单测、环境复测与首题 Q5 联调验算`

```markdown
## 目标
建立 R1 检索边界与异常状态自动化单测集，在干净环境复验工程启动流程，并在补齐联调凭据后完成 T7-2 通道与首题《FAQ》Q5 的真实联调验算。

## 参考资料
- `docs/development/start.md`（QA-01 验收条件）
- `docs/product/backlog.md`（US-02、US-04、US-05）
- `docs/development/contract.md` 与 `scripts/check-examples.ps1`
- `docs/collaboration/README.md`（T7-2 联调与首题 Q5 约定）

## 任务清单
- [ ] 在 `docs/development/test-cases.md` 建立 F03–F06 核心验收表与独立手算预期值
- [ ] 在 `backend/tests/unit/` 编写覆盖全部检索边界的单元测试：Q1 算例、第 2 合法题、预期无证据空参考（`N/A`）、非空排名零命中（`0` 分）、返回少于 `k` 的短列表（分母仍为 `k`）、重复项截断不补位（如 `["B","C","B","A"]` 取前 3 位）、缺排名数据（`missing`）
- [ ] 验证 Q1 与预期拒答题混合汇总时，检索有效题数仍为 `1`（拒答题不拉低均值）
- [ ] 待前后端工程初始化后，在干净环境中从零复现安装、迁移、启动与单测命令，记录实际输出与遗留问题
- [ ] 待补齐 T7-2 SSH 连接密码与 ED25519 指纹后，使用本组 API Key 在本地跑通通道与首题《FAQ》Q5（`kb: "it"`，`top_k: 3`），核对 `decision`、`retrieved_chunk_ids`、`citations`、`latency_ms` 并留存脱敏验算记录

## 验收标准
- 边界单测全部通过且预期值与手算一致；不拿仅校验 Q1 的 `check-examples.ps1` 替代空参考与缺排名测试
- 干净环境复测记录可复现；首题 Q5 联调验证记录已脱敏，不含任何密钥或完整认证头

## 协作提醒
- 请从 `develop` 切短期分支开发（如 `test/r1-qa-retrieval-cases`），提 PR 合回 `develop` 并在描述中写 `Closes #<本Issue号>`
- 严禁将 API Key、连接密码或含凭证的截图提交进仓库或贴入公开 Issue
```

---

### Issue 4 · 敏捷教练 / 集成（R1-SM）

**标题**：`[R1][SM] 跟进三组联调缺口与维护 R1 看板集成基线`

```markdown
## 目标
跟进 T7-1 / T7-2 剩余关键联调项确保阻塞及时清零，并维护本组 R1 任务看板与 `develop` 集成分支规范。

## 参考资料
- `docs/development/workflow.md`（Git 协作手册初稿）
- `docs/development/r1-plan.md`（R1 总任务单）
- `docs/collaboration/README.md`（三组联调状态与待闭环项）
- `AGENTS.md`（仓库协作与提交红线）

## 任务清单
- [ ] 复核并完善 `docs/development/workflow.md` 初稿（更新当前已存在 `develop` 的状态说明），与仓库管理员协商是否将 `develop` 设为默认分支及配置分支保护
- [ ] 协调仓库管理员创建 GitHub Project 看板（`Todo` / `In Progress` / `In Review` / `Done` 四列），并将本轮 5 个 Issue 全部挂入看板
- [ ] 在三组联调群跟进并闭环当前 3 项急缺信息：① T7-2 确认 `retrieved_chunk_ids` 是否直接沿用 T7-1 的 `chunk_id`；② T7-2 私信补发 SSH 连接密码与 ED25519 指纹；③ 拿到含《FAQ》Q5 的首份分块清单并敲定首次联调时间
- [ ] 跟进本轮 PR 评审与合并进 `develop`，重点把关不混入 `.env` / 密钥 / 原始 `.docx` 意外改动，并提醒成员登记个人 T8 交付与 Agent 使用记录

## 验收标准
- 三组联调的 3 项急缺信息均有明确回复并脱敏同步到 `docs/collaboration/README.md`
- 团队成员均能从 `develop` 顺利切分支、通过 `pwsh -NoProfile -File ./scripts/check-examples.ps1` 并完成 PR 合并

## 协作提醒
- 涉及文档修订请走短期分支（如 `docs/r1-sm-workflow`）提 PR 合回 `develop`，并在描述中写 `Closes #<本Issue号>`
```

---

### Issue 5 · 产品负责人（R1-PO）

**标题**：`[R1][PO] 50 题评测草稿定稿、分库标记与 R1 验收评审`

```markdown
## 目标
完成 50 题正式评测草稿的分库对齐、跨库题拍板与首批试标定标尺，推进最新详设与脱敏资料归档，并负责 R1 前端原型与交付口径评审。

## 参考资料
- `docs/product/backlog.md`
- `docs/collaboration/README.md`（11 份文档三库归属与跨库题提示）
- 本地待归档材料：`T7-3-评测集-50题标注草稿.json`、`T7-3-详细设计与评测集复查清单.md`、详细设计说明书评审稿

## 任务清单
- [ ] 拍板 50 题配额（正向 20 / 多跳 12 / 拒答 10 / 指代 8）与 116 个判定点（107 必答 + 9 补充）的严格判分口径
- [ ] 拍板唯一跨库多跳题 `QG-029`（跨 `people` 与 `travel`）的处理方案：确认 `all` 授权不混测试资料后单独走 `all`，或调整为单库多跳题
- [ ] 为 50 题草稿逐题补充所属知识库字段（`it` / `people` / `travel`），并牵头完成首批 10 题试标复核（`001–004`、`021–022`、`033–034`、`043–044`）统一标尺
- [ ] 将确认后的 50 题标注草稿、复查清单与详设评审稿归档至仓库 `develop`，确保全组对照同一版最新基线
- [ ] 确定 R2 裁判 LLM 模型接口选型、授权与预算上限（含 RAGAS 对照方案）
- [ ] 评审前端 `FE` 提交的 `docs/product/dashboard.md` 原型，确认五态及两项暂不可评状态的展示符合业务意图

## 验收标准
- 50 题草稿具备明确的 `kb` 归属、`QG-029` 处理结论及首批 10 题人工复核记录，待 T7-1 分块清单到位后即可映射 `reference_chunk_ids`
- R2 裁判选型与前端原型均有明确 PO 评审结论留痕

## 协作提醒
- 文档归档请走短期分支（如 `docs/r1-po-dataset-draft`）提 PR 合回 `develop`，并在描述中写 `Closes #<本Issue号>`
- 严禁把包含上游明文 API Key 的对接记录提交进仓库
```
