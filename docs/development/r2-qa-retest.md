# R2 QA 复测记录 · 2026-12-29

[Issue #35](https://github.com/garry7889/QualityGuardian/issues/35) · R2-QA · 分支 `test/r2-qa-judge-e2e` · 基线 `develop` `2bacb8a`

**结论**　R2 后端边界验收、SQLite 与 MySQL 双库迁移及全量回归通过；R1 的 H01–H10 在 R2 后端上复验通过。R2 前端看板自动化（雷达图/场景联动/裁判与 RAGAS 明细/重跑与复核交互）在 [PR #36](https://github.com/garry7889/QualityGuardian/pull/36) 合入前无法在本分支验收，Q5 真实端到端联调仍缺外部回执与凭据；两项均未代签。

## 版本与范围

- 基线：`develop` `2bacb8a`（含 R2 后端 #30、R2 计划 #33、R1 前端 #31）。
- 本分支：`test/r2-qa-judge-e2e`，新增 QA 验收用例、复测记录与一项 R2 QA 集成回归。
- 后端：R2 自动裁判、RAGAS 对照、自动重试、失败题重跑、`pending_check` 核验、人工复核、预算/熔断。
- 前端：R1 回归 H01–H10；R2 看板验收待 PR #36。
- 不包含：真实 DeepSeek 调用、真实 T7-2 上游、真实 Q5、共享数据库、真实密钥。

## 环境

| 组件 | 版本/位置 | 说明 |
| --- | --- | --- |
| Python | 3.13.5 | 独立虚拟环境；R2 锁定 `networkx==3.7` 要求 Python ≥3.12 |
| 依赖 | `backend/requirements.txt` | 含 `ragas==0.4.3`、`langchain-community==0.4.1`；RAGAS 使用真实两步判定，仅替换出站 HTTP |
| SQLite | 测试临时库 | 每个测试独立临时文件 |
| MySQL | 8.0.46，`127.0.0.1:3307` 临时实例 | 全新初始化的独立数据目录与 `qualityguardian_r2qa` 空库；不使用共享 MySQL80 3306 实例 |
| Node/前端 | 现有 R1 前端锁定环境 | R2 前端看板尚未合入本分支 |

## 执行命令

SQLite 全量：

```powershell
python -m backend.storage.migrate
python -m pytest backend/tests -q
```

MySQL 全量（仅专用测试库；`R1_TEST_MYSQL_URL` 指向空库）：

```powershell
$env:R1_TEST_MYSQL_URL = 'mysql://root@127.0.0.1:3307/qualityguardian_r2qa'
python -m pytest backend/tests -q
```

R1 回归（R2 后端、独立 SQLite、18011）：

```powershell
$env:VITE_DATA_SOURCE = 'http'
$env:VITE_API_BASE_URL = 'http://127.0.0.1:18011'
$env:QA_R1_HTTP = '1'
npm run test -- qa/r1-http.spec.js --reporter=verbose
```

## 结果

| 检查 | 结果 |
| --- | --- |
| SQLite 全量 pytest | **99 passed, 65 subtests passed**（基线 98 + QA 新增 1） |
| MySQL 8.0.46 全量 pytest | **99 passed, 65 subtests passed** |
| 迁移 `001_initial.sql` | 已应用 |
| 迁移 `002_r2.sql` | 已应用 |
| 迁移 `003_receipt_resolution.sql` | 已应用 |
| 原始样例校验 | `PASS Q1 Recall@3=0.5 Precision@3=0.333333333333333` |
| R1 前端常规回归 | **44 passed，10 项 QA 默认跳过**；`typecheck`、`build` 通过 |
| R1 HTTP H01–H10 | **10/10 通过**（R2 后端兼容） |
| R2 前端看板自动化 | **未验收**：PR #36 未合入且二次评审仍 `CHANGES_REQUESTED`，本分支无 R2 组件 |
| Q5 真实端到端 | 未执行：无 `qa_q5.json`、关联检索记录与 SSH 凭据 |

### R2 前端候选分支独立复验（未合入）

为确认测试环境可用，QA 另行检出 PR #36 的 `feature/34-r2-dashboard`（最新 `4b92344`）做候选复验，不将其作为 `develop` 验收结果：

- 前端 `npm run typecheck`、`npm run build` 通过；`npm run test` **55 passed，10 项 R1 QA 默认跳过**；含 R2 离线样例 6 项与新增恢复/刷新回归。
- R1 HTTP H01–H10 在该前端候选 + R2 后端上 **10/10 通过**。
- PR #36 第一轮 `CHANGES_REQUESTED` 的 P1/P2 已在 `4b92344` 修复并通过复测；随后 `8585e42` 的第二次评审仍为 `CHANGES_REQUESTED`：重跑 POST 已被后端受理但浏览器未收到回执时，再次提交会生成新的 `operation_id`，需要保存并复用原操作号。候选测试通过不等于验收通过。
- R2 看板的 HTTP 自动化、裁判/RAGAS 明细的 HTTP 复验、雷达图/场景筛选与重跑/复核交互的 R2-F01–R2-F08 仍待 PR #36 合入后执行；本分支不写入 R2 前端代码，也不对其代签。

## 验收矩阵

详细输入、手算与判据见 [test-cases.md](test-cases.md) 第 7–13 节。本轮新增的 `backend/tests/integration/test_r2_api.py::test_qa_ten_cases_one_timeout_and_one_refusal` 将“10 题中 1 题连续 3 次超时、1 题业务拒答、仅重跑失败题”合并到同一验收场景，并断言：

- 首个运行 9 成功（含 1 实际拒答）、1 失败；两次重试退避为 `1s`、`2s`；
- 出站 QA 请求体仅含 `question`、`kb`、`top_k`，不含 `ground_truth`/`reference_chunk_ids`；
- 重跑只选失败题，最终 10 成功、0 失败，`Q0` 共 4 次尝试、4 个请求号、2 个重试组；
- 汇总按最终题型计数，不因重跑重复累计。

其余边界由后端既有回归覆盖并已在本轮重跑：J05–J12、E07–E12、K01–K06、V01–V03 见 [test-cases.md](test-cases.md)。SQLite/MySQL 双库均通过。

## 差异与门禁

- **R2 前端**：`feature/34-r2-dashboard` / PR #36 已存在但未合入；雷达图、场景联动、低分筛选、裁判/RAGAS 明细、重跑/复核交互与 409 提示不能在当前 `develop` 基线上验收。R2-F01–R2-F08 待 PR #36 合入后补 `frontend/qa/r2-http.spec.js` 并重跑。
- **Q5**：外部回执、SSH 凭据和 T7-1 同代次子块清单未到位；合成回包不能替代真实联调，未执行。
- **环境**：MySQL 为临时隔离实例，已应用 001/002/003；测试结束应停止并删除临时实例，不修改共享库。
- **安全**：未写入 API Key、SSH 密码、指纹、完整认证头或真实用户资料；出站请求与回落错误均未带密钥或原始错误正文。

## 待后续

1. PR #36 合入后，基于最新 `develop` 增加 R2 前端 HTTP QA 并复跑 R2-F01–R2-F08。
2. 上游回执与凭据到位后，执行 Q5-01 真实联调，按 [test-cases.md](test-cases.md) 第 13 节留脱敏记录。
3. 由维护者复核本 QA 分支与 PR，不代签人工验收结论。
