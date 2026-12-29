# R3 QA 复测记录

Issue #48，任务分支 `test/r3-qa-experiments-delivery`，记录日期为 2026-12-29。

本轮 QA 针对 R3 实验接口、共同有效题交集、四类归因、退步复测和脱敏 Word 导出。真实 T7-2 Q5 联调仍由 Issue #35 跟踪，不用合成数据替代真实联调结论。

## 1. 复测范围

| 范围 | 证据 | 验收口径 |
| --- | --- | --- |
| 趋势与配置 | `GET /experiments/trends`、`GET /experiments/runs/{id}/config` | 无有效题保持 `mean: null`，有效零分进入分母，场景键统一为 `direct`、`multi_hop`、`refusal`、`coreference` |
| 单因素对比 | `POST /experiments`、`GET /experiments/{id}/report` | 四项指标分别取共同有效题，`common_k = min(A.k, B.k)`，多项变化发出警告，锚点不一致排除 |
| 归因 | 报告 `trace` 与逐题明细 | 依次区分 `insufficient_evidence`、`retrieval_miss`、`context_lost`、`generation_omission`，无实际生成上下文不推算忠实度 |
| 退步复测 | `GET /experiments/{id}/regressions`、`POST /experiments/retests` | 同题多指标只执行一次，相同 `operation_id` 幂等，复测不改写基线、实验或原实验快照，三轮返回 `recovered`、`still_regressed` 或 `incomparable` |
| Word 导出 | `GET /experiments/{id}/report.docx` | 报告与 JSON 共用结论、限制和三位小数，压缩包 XML 不得含问题、回答、上下文、凭据、人工备注或明文日志 |
| 前后端 HTTP | `frontend/qa/run_http.py` + `frontend/qa/r3-http.spec.js` | 在隔离 SQLite 和本机 Uvicorn 上覆盖趋势、对比、退步复测幂等和 Word 下载 |

## 2. 自动化证据

后端已有 R3 单元与集成用例，覆盖以下边界。

- `backend/tests/unit/test_r3_comparison.py` 验证四项指标独立交集、共同位置截断、锚点对齐、四类归因和三轮判定。
- `backend/tests/integration/test_r3_api.py` 验证趋势、配置漂移、多因素警告、退步复测幂等、原快照冻结、Word 表格及压缩包脱敏扫描。
- `frontend/qa/r3-http.spec.js` 通过 `run_http.py` 创建两轮合成运行，核对 R3 HTTP 返回、复测运行和报告下载。脚本只使用合成数据，不访问 T7-1、T7-2 或真实模型。

## 3. 复现命令

在 Python 3.12、Node 22 和空数据库环境执行。

```powershell
$env:PYTHONUTF8 = '1'
$env:PYTHON_DOTENV_DISABLED = '1'
uv venv --python 3.12 .venv
$python = (Resolve-Path .\.venv\Scripts\python.exe).Path
uv pip sync --python $python backend/requirements.txt
uv pip check --python $python
pwsh -NoProfile -File ./scripts/check-examples.ps1
& $python -B -m pytest backend/tests -q --tb=short
Push-Location frontend
npm.cmd ci --no-fund --no-audit
npm.cmd run typecheck
npm.cmd run test
npm.cmd run build
Pop-Location
& $python -B -m frontend.qa.run_http
```

`frontend.qa.run_http` 会创建临时 SQLite，启动 `127.0.0.1:18011`，执行 R1、R2、R3 HTTP 套件，并在结束时关闭服务。R3 脚本不接受外部报告正文或凭据作为输入。

## 4. 结果与限制

本分支已补齐 R3 HTTP QA 脚本和本复测记录。当前环境可复核的结果如下。

| 检查 | 结果 | 说明 |
| --- | --- | --- |
| R3 纯计算单元测试 | 17 passed | Python 3.11 隔离环境，覆盖对比、归因和三轮判定 |
| 前端 typecheck | passed | `npm.cmd run typecheck` |
| 前端常规测试 | 58 passed，23 skipped | R1/R2/R3 HTTP 用例默认跳过，需本机服务入口 |
| 前端生产构建 | passed | `npm.cmd run build` |
| `check-examples.ps1` | 未执行 | 环境只有 Windows PowerShell 5.1，没有 PowerShell 7 |
| R3 后端集成与 HTTP 套件 | 未完成 | 当前 Python 3.11 环境中异步集成夹具未在限定时间内结束，需 Python 3.12 干净环境复核 |

后端 R3 测试、Word 导出脱敏断言和 R3 API 契约均已纳入可复现命令。最终交付前必须在 Python 3.12 和 Node 22 的干净环境执行上面的全套命令，并把实际通过数、提交号和失败复现步骤回填本节。不能把当前已通过的静态或纯计算测试表述为全量联调通过。

真实 Q5 仍缺 T7-2 脱敏 `qa_q5.json`、同次关联检索记录和授权通道。缺少这些材料时，不能报告真实链路成功、真实召回率或真实忠实度。

## 5. 脱敏检查清单

- [x] R3 Word 导出自动测试扫描 DOCX 压缩包成员，不只检查可见段落。
- [x] 报告来源为合成题和合成回执，未写入密钥、认证头、SSH 信息或未脱敏日志。
- [x] 报告与 JSON 共用 `limits` 和 `conclusion`，不把缺失上下文折算为零分。
- [ ] 在目标干净环境回填双库迁移、全量 pytest、前端 typecheck/test/build 和 HTTP 套件的实际通过数。
- [ ] 待 #35 提供真实 Q5 脱敏材料后补做真实联调，另行记录，不覆盖本轮离线结论。

## 6. Agent 辅助范围与人工待核验项

Agent 仅补充自动化脚本、复测文档和命令校对。真实服务授权、跨组回执核对、业务结果确认、人工报告验收和 PR 合并仍由成员完成。
