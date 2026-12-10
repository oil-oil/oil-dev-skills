---
name: oil-govern
description: "对长期项目执行文档实证瘦身、四层测试与构建提速、棘轮与 CI 机器防线落地，以及 Worktree 卫生与分支看板。需要体检规范文档、拆分慢测试、排查构建缓存、看清分支或把规则脚本化时使用；不用于开发方案（oil-plan）、结构重构（oil-refactor）、代码审查（oil-code-review）或排错（oil-bug-fix）。"
license: MIT
metadata:
  version: "0.8.0"
---

# oil-govern

`SKILL_DIR` 指当前 Skill 的绝对目录；`<python>` 指 Python 3.10+（macOS/Linux 通常为 `python3`，Windows 通常为 `py -3`）；`AUDIT_REPO` 是 `<python> "$SKILL_DIR"/scripts/audit_repo.py` 的简写。

## 核心规则

- **脚本只采客观事实，语义判断交给模型**：先运行轻量脚本 `AUDIT_REPO` 秒级获取文档死链与新鲜度、常驻规范与项目内 Skill 体积、Git 演进温差、超大活跃文件、CI 实际执行的命令与 Worktree 合入状态，不在通用脚本里堆砌生硬的硬编码正则；拿到客观数据后再定向阅读具体文件做准确判断。
- **面向 AI 文档单源瘦身、实证保留**：把 `AGENTS.md` 控制在 `4–8 KB`（超 `10 KB` 必拆），只留路由表、全局红线、入口命令与 `oil-dev` [开发约定](references/dev-profile.md)；其他宿主入口（如 `CLAUDE.md`）用单行 `@AGENTS.md` 引用。定期按三类清点、盲测消融与真实对话记录清理冗余文字，把高频失误转成自动检查而非继续堆文字禁令。
- **四层测试与默认路径提速**：按 `L0（<5s 静态检查）/ L1（<1m 定向快测）/ L2（几分钟全量门禁）/ L3（真实环境验收）` 分层，拆分日常调试与正式发版路径，排查构建缓存失效并把验证有效的提速配置接进默认命令，用真实规模样本与客观数值指标替代全 Mock 假绿。
- **机器防线落地在目标仓库内部**：把文字禁令转化为目标仓库自己的多维棘轮基线、渐进式 Linter/Formatter、本地 Git Hooks、远端 CI 门禁与环境预检脚本，落地后同步删掉常驻文档里的长篇叮嘱。

## 先选择模式

| 模式 | 适用情况 | 路径 | 默认停止点 |
| --- | --- | --- | --- |
| 全仓体检 | 阶段性维护，盘点文档、测试、构建与 Worktree 现状 | `AUDIT_REPO --scope all` → 定向抽查热点文件 → 输出分级整改清单 | 呈现客观问题清单请用户勾选 |
| 文档与规范治理 | 同步入口规则、AI 文档消融瘦身、清理过期描述/死链、校准开发约定 | `AUDIT_REPO --scope docs` → 三类清点与事实核查 → 更新瘦身 | 常驻文档准确清爽、零死链且开发约定可用 |
| 测试分层与构建提速 | 日常编译打包慢、快测膨胀、存在全 Mock 假绿或孤儿测试 | `AUDIT_REPO --scope tests` → 梳理 L0–L3 分层、查缓存失效与双轨分流 | 跑通 L0/L1 入口并确认重测与发版分层 |
| 分支看板 | 看清各分支和工作树位置、推送与合入状态、本地与云端差异 | `AUDIT_REPO --scope board --fetch --json` → 读未合入分支改动给建议 → 输出看板 | 交付看板，等用户选择下一步 |
| Worktree / 机器防线 | 清理工作树与缓存/孤儿进程，落地棘轮、Hooks、CI 与环境脚本 | 盘点环境 / 编写仓库内静态检查与门禁配置 | 完成清理或接入自动化防线 |

## 工作流

### 1. 采集客观治理快照

动手修改前先运行只读采集脚本（支持 `--scope all|docs|tests|worktrees|board` 与 `--json`）：

```text
AUDIT_REPO --workspace "<项目路径>" --scope all
```

### 2. 文档与面向 AI 规范治理

结合快照中的 `docs` 与 `code_and_tests.top_dir_recent_commits`，对照 [治理实操指南](references/governance-guide.md#1-文档治理与面向-ai-文档实证瘦身) 定向处理：

1. **入口单源同步与路由化减负**：核查其他宿主入口（如 `CLAUDE.md`）是否单行 `@AGENTS.md` 引用；`AGENTS.md` 超 `8–10 KB` 时收拢为四块结构，把局部细则下沉到专题文档与项目内 Skill，消除多头重复抄写并修复全部相对死链；跨端共享规范维持单源，确需同步副本时在 L0 核对内容哈希防漂移。
2. **面向 AI 文档四步实证瘦身**：① 三类清点（复述代码/类型直接删、可机器检查先转 Lint/类型/测试再删文字、自动化拦不住的取舍极简保留）；② 对剩余候选按事前删除阈值做盲测消融对比；③ 审计真实对话记录（Transcript）清理从未被读取的僵尸文档或项目内 Skill；④ 高频失误沉淀为测试或 Lint，不再追加文字禁令。
3. **事实保鲜与开发约定校准**：优先核查最久未动的 `README.md`、`DESIGN.md` 与架构文档是否与源码矛盾，清理或归档过期过程快照；快照提示缺少开发约定或高风险目录失配时，按 [开发约定格式与生成指南](references/dev-profile.md) 起草或修订（含可选的 `静态` 与 `验收` 入口），经用户确认后写入 `AGENTS.md`。

### 3. 测试分层（L0–L3）与构建提速

结合快照中的 `test_directories`、`defined_scripts` 与项目构建脚本，对照 [四层测试与构建提速指南](references/governance-guide.md#2-四层测试模型构建提速与真实指标验收) 处理：

1. **建立四层测试与耗时预算**：划分 **L0 静态检查（<5s 不重编）**、**L1 按改动定向快测（<1m）**、**L2 合并前全量门禁（几分钟，输出结构化客观报告）** 与 **L3 真实环境/大样本/正式包验收**；快照提示快测缺过滤参数或实测超预算时，拆分慢用例与截图矩阵。
2. **调试与发版双轨分流、查构建缓存失效**：排查混入日常调试的正式高压缩打包，拆分为调试增量编译/热替换/快速压缩与交付前唯一一次正式包；排查跨目录监听写时间戳、改动即清空构建目录或低并发核数等缓存失效元凶，并将验证有效的提速配置接进日常默认命令（默认路径规律）。
3. **清孤儿测试、破全 Mock 假绿**：对照 `ci_run_steps` 排查从未执行的孤儿测试；识别 100% Mock + 空壳小样本掩盖真实阻塞/掉帧的问题，引导建设真实体量只读样本工程与客观数值指标（响应 ms、帧率、状态码）验收脚本，守住无头无副作用底线。

### 4. 分支看板

阅读 [分支看板](references/branch-board.md)，按其中的分组、说法和版式执行：

1. 运行 `AUDIT_REPO --workspace "<项目路径>" --scope board --fetch --json`。没有网络时去掉 `--fetch`，并说明云端状态可能不是最新的。
2. 对“需要你决定”和“正在进行”里的每条分支，读它的提交和主要改动，用一句用户听得懂的话说清改了什么，再给出建议和理由。
3. 宿主能在对话里渲染界面时把看板画出来，不能时用参考里的 Markdown 模板；两种呈现的内容和顺序相同。
4. 推送、合并、删除分支或清理工作目录，都等用户选择后再做。

### 5. Worktree 环境卫生与机器防线落地

- **并行 Worktree、缓存与孤儿进程清理**：检查子 Worktree 是否嵌套在主仓库内；区分 `merged / squash_merged / rebase_merged`（无未提交改动时可复热缓存或清理）、`no_own_commits`（先问用户）与脏工作区（不清理）；同时定期清理已合入或失效的庞大编译缓存目录，并排查结束已删工作目录遗留的后台孤儿进程。删除前必须列清单征得确认；涉及未合入提交先由独立只读 Agent 核对可恢复性。
- **落地仓库内机器防线**：对照 [机器防线落地指南](references/governance-guide.md#4-机器防线棘轮linterhooks-与-ci) 按项目规模分步接入：多维坏指标棘轮（超限文件、静默吞错、手写重复接口等，重构清减后同 PR 下调基线）、老项目渐进式 Linter/Formatter（基线承接存量 + 分批格式化记入 `.git-blame-ignore-revs`）、仓库版本化的三段 Git Hooks（`pre-commit` L0 / `commit-msg` / `pre-push` L1）、云端 CI 或自托管真机 Runner（输出含 SHA/耗时/通过数的结构化 JSON；高成本独占真机多 PR 积压时可按需引入 Merge Train），以及远程运维、5 秒发版前置预检与依赖白名单脚本。
- **单个顽固缺陷不在这里处理**：连修两轮仍卡住的缺陷转交 `oil-bug-fix`；`oil-bug-fix` 提议把某类普遍问题写成自动检查、用户同意后，由本 Skill 编写。

## 输出与后续衔接

体检阶段只输出有确切依据的事实清单与优先级建议；用户确认要改的项后再落盘修改并验证。

| 下游意图 | 衔接动作 |
| --- | --- |
| 体检识别到单文件膨胀或核心对象跨多文件强耦合，需安全拆分 | 转交 `oil-refactor` 按 A/B/C 隔离与客观等价验收推进重构，并在同 PR 下调棘轮基线 |
| 将硬规矩落地为仓库内静态检查或 Linter 后清理旧审查项 | 配合 `oil-code-review` 删掉重复的人工审查规则 |

## 资源导航

- [references/governance-guide.md](references/governance-guide.md)：包含面向 AI 文档四步实证瘦身、L0–L3 四层测试与构建缓存提速、Worktree 卫生与机器防线（棘轮/Linter/Hooks/CI/Merge Train/环境脚本）实操细则。
- [references/branch-board.md](references/branch-board.md)：生成分支看板时阅读，含字段说明、建议的判断依据、提醒的说法，以及界面和 Markdown 两种版式。
- [references/dev-profile.md](references/dev-profile.md)：建立或校准 `AGENTS.md` 中 `oil-dev` 开发约定时阅读，含格式、四层测试对应、各 Skill 用法与生成步骤。
- [scripts/audit_repo.py](scripts/audit_repo.py)：零第三方依赖的文档死链与新鲜度、规范体积、Git 演进温差、大文件、CI 命令、Worktree 合入状态与分支看板采集脚本。
- [tests/test_audit_repo.py](tests/test_audit_repo.py)：`audit_repo.py` 的回归测试，仅在修改脚本时运行。
