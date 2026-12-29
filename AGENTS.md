# QualityGuardian · Agent 开工指南

本文件适用于整个 T7-3 仓库。默认用中文沟通，保留代码中的英文标识。先说清模块负责什么、数据交给谁，再按需要解释实现。

## 开工顺序

1. 读 [README](README.md) 了解边界，检查当前分支和工作区。保留他人改动，尤其是未提交的文件。
2. 有明确任务时按用户范围执行。只收到任务编号时，按[首轮任务卡](docs/development/start.md)找到输入、修改范围和验收条件。没有任务时先列出可认领项，不替人分配工作。
3. 读[样例约定](docs/development/contract.md)和相关目录说明。业务规则以 `request/T7-3质量卫士需求分析说明书.docx` 对应 F 编号为依据。T7-1、T7-2 确认表是待答问题，不能当成已实现接口。
4. 先做一个能验证的最小改动。技术栈未定时可做样例、规则、原型和测试设计。涉及选型时先查已有工程配置与团队决定，避免并行初始化两套工程。
5. 运行相关检查，交代修改、验证命令、结果、未验证项和需要人工确认的决定。仅有样例检查时不能宣称系统已通过联调。

## 模块边界

- [后端](backend/README.md)按职责拆分。上游格式差异在 adapters 消化，评分逻辑只依赖本组数据。
- [前端](frontend/README.md)展示后端结果，保留零分、缺失、失败和不适用的区别。
- [外部协作](docs/collaboration/README.md)记录需要对方提供的证据。未确认时使用合成数据，不访问真实服务。
- 对问答服务只发送问题、必要历史和运行所需参数，禁止泄露标准答案和参考块。不得提交密钥、真实会话、个人资料或未脱敏日志。
- 改共享字段时同步更新约定、样例和验证，说明影响哪些调用方。不要覆盖原始任务书和团队表。

## 协作与交付

- 一项任务对应一名人工负责人。角色是协作建议，具体认领由成员确认。产品范围由 PO 确认，技术方案由开发者评审，发布由人决定。
- 从仓库根目录运行 `pwsh -NoProfile -File ./scripts/check-examples.ps1` 验证样例。应用启动和测试命令由工程初始化者验证后补入对应 README。
- 交付时记录任务编号、Agent 辅助范围、人工待核验项和测试证据。不得代签人工审核。

## Git 提交门禁

开工先执行 `git branch --show-current` 和 `git status -u`。main 保留稳定演示版，develop 用于日常集成，短期分支按[命名表](docs/development/workflow.md#短期分支命名)使用 `<类型>/<任务号>-<简称>`，类型限 `feature`、`fix`、`docs`、`test`、`chore`、`refactor`。停在 main 或 develop 时禁止直接改业务文件或提交，先提示用户切出任务分支。没有 develop 时先与 SM 确认集成基线。详见[Git 协作手册](docs/development/workflow.md)。

仅在用户要求提交或推送时依次执行。任一步不通过立即停下报告，不能跳过检查或扩大授权。

1. **分支**　确认当前是本次任务分支。执行 `git fetch origin`，用 `git log --oneline HEAD..origin/develop` 检查未纳入的提交。若有更新，提示用户按手册同步后重检，不擅自 rebase。尚无 develop 时仅用已确认的基线替代。
2. **范围**　核对 `git status -u`、工作区和暂存差异、未跟踪文件内容及待推提交。排除密钥、.env、Word 锁文件、原始 .docx 改动和无关临时文件。
3. **验证**　从根目录运行 `pwsh -NoProfile -File ./scripts/check-examples.ps1`，并运行已有应用测试。无法执行或失败时报告原因。
4. **确认**　列出拟提交路径与 commit 信息草案，等用户确认后才可按明确路径 `git add -- <路径>`，复核 `git diff --cached` 与清单一致再 `git commit`。禁止盲目 `git add -A`。只推已有提交时列出提交和文件请用户确认，不新增提交。
5. **推送**　仅获推送授权后复核分支与待推内容，执行 `git push -u origin <当前任务分支>`。只要求提交时到第 4 步为止。

Agent 任何情况下都不得自动执行 `git push --force`、`git push --force-with-lease`、`git reset --hard`、`git clean -fd`、`git checkout -- .`，不得直接推送 main 或 develop，不得代人合并 PR。
