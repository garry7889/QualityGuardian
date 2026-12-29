# Git 协作手册

> **状态**：初稿，待 INT-01（Scrum Master）复核与调整。

**先记住一句话**：不要直接在 `main` 或 `develop` 上改业务代码。每次领任务都从 `develop` 切一条自己的短期分支，写完只推自己的分支，再到 GitHub 网页提 Pull Request（PR）合回 `develop`。

## 一、三条分支分别干什么

```text
docs/be-01-architecture   ← 个人干活的短期分支（一项任务一条，合完就删）
        ↓  在 GitHub 提 PR，至少 1 位同伴复核后 Squash and merge
develop                   ← 5 人日常集成与联调的主线
        ↓  阶段验收通过后，由团队发起发布 PR
main                      ← 随时可演示的稳定版本
```

| 分支 | 用途 | 谁来合入 |
| --- | --- | --- |
| `main` | 阶段验收通过的稳定演示版，平时不直接改动 | 团队验收后由发布 PR 合入 |
| `develop` | 日常开发汇合线，所有任务从这里出发、也合回这里 | 同伴复核后在网页点 **Squash and merge** |
| `<类型>/<任务号>-<简称>` | 个人任务分支，例如 `docs/be-01-architecture` | 本人推送，合并后删除 |

### 短期分支命名

格式为 `<类型>/<任务号>-<简称>`。按主要改动选一个前缀，任务号转小写，英文简称用短横线分词。以下编号仅作示例。

| 前缀 | 什么时候用 | 示例 |
| --- | --- | --- |
| `feature/` | 新增功能 | `feature/fe-01-dashboard` |
| `fix/` | 修复错误 | `fix/be-02-duplicate-score` |
| `docs/` | 编写或更新文档 | `docs/po-01-backlog` |
| `test/` | 单独补充或修改测试 | `test/qa-01-evaluation` |
| `chore/` | 调整工程配置、依赖或构建流程 | `chore/int-01-ci` |
| `refactor/` | 重构代码，保持外部行为不变 | `refactor/be-03-storage` |

> **首次集成基线**　远端 `develop` 已从 `main` 的 `48f9a87` 创建。首个骨架 PR 以 `develop` 为目标，合入前由 SM 复核基线和流程。请 SM 与仓库管理员协商是否将 `develop` 设为默认分支，并为两条主线配置保护规则。普通协作者只需在创建 PR 时核对目标分支。

## 二、日常开发五步（照着做就行）

如果是第一次拉仓库：在 GitHub 仓库页点绿色 **Code** → 复制 HTTPS 地址 → 运行 `git clone <仓库地址>` 并进入 `QualityGuardian` 目录。

以下步骤按 **`develop` 已建立** 编写，以任务 `BE-01` 为例（实操时换成自己的任务号、文件名和说明）。**任何一步报错就先停下来看提示，不要硬往下敲。**

### 第 1 步：把本地 `develop` 更新到最新

```bash
git status -u                     # 确认工作区干净，没有未保存的旧改动
git fetch origin                  # 拉取远端最新记录（不改动本地文件）
git switch develop                # 切到 develop 分支
git pull --ff-only origin develop # 把远端最新 develop 同步到本地
```

- 如果 `git status -u` 显示还有未提交的改动，先把上一个任务收尾，别混到新任务里。
- 如果提示本地还没有 `develop`，先确认远端已有 `origin/develop`，再执行：`git switch -c develop --track origin/develop`。
- 如果 `git pull --ff-only` 失败，保留现场找 SM 协助，不要强行覆盖。

### 第 2 步：切出自己的任务分支

```bash
git switch -c docs/be-01-architecture  # 新建并切到任务分支
git branch --show-current           # 确认当前分支名无误再开始改文件
```

- 下次继续做同一个任务时，直接用 `git switch docs/be-01-architecture`（去掉 `-c`）。

### 第 3 步：开发、自检、本地提交

按[首轮任务卡](start.md)完成任务后，在仓库根目录依次做提交前检查：

```bash
git fetch origin                                     # 检查远端有没有新提交
git log --oneline HEAD..origin/develop               # 有输出说明 develop 更新了，先按第三节（情况 2）同步
git status -u                                        # 核对改了哪些文件、有没有多出垃圾文件
git diff                                             # 检查工作区修改内容
git diff --cached                                    # 检查暂存区是否干净
pwsh -NoProfile -File ./scripts/check-examples.ps1   # 跑离线样例检查（应输出 PASS）
```

确认无误后再提交（**不要盲目用 `git add -A`**，避免把 `.env`、密钥、Word 锁文件、临时文件或误改的原始 `.docx` 带进去；后续有应用测试也要一起跑）：

```bash
git add -- docs/development/architecture.md          # 逐个指定要提交的文件路径
git diff --cached                                    # 再次确认即将提交的内容与预期一致
git commit -m "docs(backend): 补充 BE-01 架构提案"    # 本地提交
```

> **懒得手动检查？直接把下面两句分别发给你的 AI（先检查确认，再决定是否推送）**：
> - 检查并准备提交：`请按 AGENTS.md 检查本次提交：先报告当前分支、develop 是否有更新、拟提交文件清单、验证结果和 commit 信息草案，等我确认后再提交，不要推送。`
> - 确认本地提交没问题后需要推送：`本地提交已确认，请按 AGENTS.md 复核当前任务分支后帮我推送到远端任务分支，不要合并 PR。`

### 第 4 步：只推送自己的任务分支

```bash
git branch --show-current                # 再看一眼，绝不能是 main 或 develop
git push -u origin docs/be-01-architecture  # 两处分支名必须完全一致
```

- 如果推送被拒，**不要强推**，先看远端是否已有同伴的新提交。

### 第 5 步：在 GitHub 网页提 PR 并等待复核

1. 打开仓库的 **Pull requests** → 点击 **New pull request**。
2. 核对顶部两个分支框：**`base` 选 `develop`，`compare` 选你自己的任务分支**。
3. **填写 PR 标题**：统一写成 `<类型>(<任务号>): <简短中文说明>`（例如 `docs(po-01): 归档 T7-1 文档版本快照`、`feature(r1-be): 实现离线评测闭环`），不要直接保留 GitHub 自动生成的分支名。
4. 浏览 **Files changed**，确认没有多余或敏感文件。
5. 正文框会自动加载 [PR 模板](../../.github/PULL_REQUEST_TEMPLATE.md)里的 5 行记录（若未加载可手动复制），补齐后邀请至少 1 位同伴复核：

```text
任务编号：
改动摘要：
Agent 辅助范围：
人工核验项：
验证命令与结果：
```

> **攒着推小技巧**：如果同一项任务还在陆续收资料或分批修改，可以先在创建按钮下拉选择 **Create draft pull request** 挂成草稿 PR，后续继续往同一条任务分支 `git push` 攒齐后再点 **Ready for review**，避免把同一件事拆成多个零碎 PR。

6. 复核通过且必要检查全绿后，由有权限的成员在网页点击 **Squash and merge** 合入 `develop`，再点 **Delete branch** 删掉已合并的远端任务分支（若按钮置灰，请 SM 协调仓库管理员；**不要让 Agent 代为合并 PR**）。
7. 下一项任务回到第 1 步，从最新 `develop` 重新拉分支。

## 三、常见翻车急救包

### 情况 1：忘切分支，直接在 `main` 或 `develop` 上改了文件

- **还没执行 `git commit`**：直接运行 `git switch -c docs/be-01-architecture`，会把你当前修改无损带到新任务分支上；再用 `git status -u` 确认文件都在。如果分支名已存在，先停下来换个名字，别覆盖。
- **已经执行了 `git commit`（还没 push）**：先跑 `git log -1 --oneline` 记下提交号，并从当前提交切出一个新任务分支把改动保住；原本地主线仍留着误提交，**先不要推送**，找 SM 协助把本地主线恢复干净。
- **已经误推到了共享分支**：立刻在群里通知大家，由人工评审决定修复方式，不要自己强推回退。

### 情况 2：PR 提示有冲突，或提交前发现 `develop` 更新了

先确认自己在**任务分支**上且工作区干净（如果有没保存的改动，先在同伴协助下妥善保存）。然后把最新 `develop` 合并进来：

```bash
git fetch origin
git merge origin/develop
```

- **没有冲突**：重新跑一次检查脚本（和应用测试），确认通过后 `git push` 更新原 PR。
- **出现冲突**：
  1. 用 `git status` 找到标为冲突的文件。
  2. 打开文件，和改过同一处的同伴核对两边意图，保留正确内容并删掉 `<<<<<<<` / `=======` / `>>>>>>>` 冲突标记。
  3. 逐个执行 `git add -- <已解决文件>`，检查 `git diff --cached` 并重新跑验证。
  4. 运行 `git merge --continue` 完成合并，再推回原任务分支即可自动更新 PR。
  5. 如果改乱了或拿不准，合并还没结束前可以随时运行 `git merge --abort` 撤销这次合并，回到原样。

> 团队统一用 `git merge origin/develop` 同步最新代码，**不要求大家使用 `git rebase`**。最后在 GitHub 网页点 **Squash and merge** 时，任务分支上的多次提交会自动合成一条干净记录进 `develop`。

### 情况 3：PR 的目标分支（`base`）误选成了 `main`

- **还没合并**：在 PR 页面右上角点 **Edit**，把 `base` 下拉框改成 `develop`，重新核对提交和文件改动，请同伴再看一遍即可。
- **已经误合进 `main`**：立刻通知 SM 处理，不要自行改写共享分支历史。

### 情况 4：三个千万别随手敲的“毁灭命令”

| 不要随手执行 | 会发生什么 |
| --- | --- |
| `git reset --hard` | 直接丢弃已跟踪文件的本地改动；带提交号时还会硬退分支 |
| `git clean -fd` | 永久删除所有未跟踪的新文件和目录，刚写完的代码可能找不回 |
| `git checkout -- .` | 用暂存区内容直接覆盖当前目录下所有未暂存修改 |

另外，**永远不要用 `git push --force` 或 `git push --force-with-lease` 来强行解决冲突**。面向 AI 的完整红线规则见 [AGENTS.md](../../AGENTS.md)。
