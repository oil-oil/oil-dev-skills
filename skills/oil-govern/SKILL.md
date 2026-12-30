---
name: oil-govern
description: "长期项目治理：精简 AI 规范与无用项目内 Skill、测试分层与构建提速、防退化静态检查、Worktree 与分支看板。清理无用 Skill、拆慢测、查缓存或看分支时使用；不用于方案（oil-plan）、重构（oil-refactor）、审查（oil-code-review）或排错（oil-bug-fix）。"
license: MIT
compatibility: "脚本仅依赖 Python 3.10+ 标准库与 Git；已在 macOS 验证，Linux 与 Windows 待实机验证。"
metadata:
  version: "0.10.0"
---

# oil-govern

`SKILL_DIR` 指当前 Skill 的绝对目录；`<python>` 指 Python 3.10+（macOS/Linux 通常为 `python3`，Windows 通常为 `py -3`）；`AUDIT_REPO` 是 `<python> "$SKILL_DIR"/scripts/audit_repo.py` 的简写。

## 核心规则

- **先采客观快照，再定向判断**：动手前先运行 `AUDIT_REPO` 获取文档死链、规范与项目内 Skill 体积、Git 演进温差、超大文件、CI 实际命令与 Worktree 状态；再按结果定向读文件，不在通用脚本里堆硬编码正则。
- **AI 规范单源瘦身**：根目录 `AGENTS.md` 控制在 `4–8 KB`（超 `10 KB` 必拆），只留路由表、通用红线、入口命令与 `oil-dev` [开发约定](references/dev-profile.md)；其他宿主入口（如 `CLAUDE.md`）用单行 `@AGENTS.md` 引用。高频失误优先转为自动检查，不再堆文字禁令。
- **测试分层与默认路径提速**：按 `L0（<5s 静态检查）/ L1（<1m 定向快测）/ L2（全量门禁）/ L3（真实环境验收）` 分层，拆分调试与发版构建，并把验证有效的提速配置接进日常默认命令。
- **高风险清理必须先只读排查、再逐项确认**：体检阶段严格只读。删除 Worktree、删除编译缓存目录、终止疑似后台孤儿进程前，必须先列出明细并确认无活跃会话占用，经用户逐项确认后再执行。

## 先选择模式

| 模式 | 适用情况 | 路径 | 默认停止点 |
| --- | --- | --- | --- |
| 全仓体检 | 阶段性维护，盘点文档、测试、构建与 Worktree 现状 | `AUDIT_REPO --scope all` → 定向抽查热点文件 → 输出分级整改清单 | 呈现客观问题清单请用户勾选 |
| 文档与规范治理 | 同步入口规则、精简 AI 文档与无用项目内 Skill、修死链、校准开发约定 | `AUDIT_REPO --scope docs` → 三类清点与事实核查 → 按需裁剪 | 常驻文档准确清爽、零死链且开发约定可用 |
| 测试分层与构建提速 | 日常编译打包慢、快测膨胀、存在全 Mock 假绿或孤儿测试 | `AUDIT_REPO --scope tests` → 梳理 L0–L3 分层与缓存失效原因 | 跑通 L0/L1 入口并确认重测与发版分层 |
| 分支看板 | 看清各分支和工作树位置、推送与合入状态、本地与云端差异 | `AUDIT_REPO --scope board --fetch --json` → 读未合入分支改动给建议 → 输出看板 | 交付看板，等用户选择下一步 |
| Worktree / 机器防线 | 盘点工作树与缓存/孤儿进程，落地防退化检查、Hooks、CI 与预检脚本 | 先只读盘点待确认 / 编写仓库内自动化检查与门禁配置 | 用户确认后执行清理，或接入自动化防线 |

## 工作流

### 1. 采集客观治理快照

动手修改前先运行只读采集脚本（支持 `--scope all|docs|tests|worktrees|board` 与 `--json`）：

```text
AUDIT_REPO --workspace "<项目路径>" --scope all
```

### 2. 文档与面向 AI 规范治理

结合快照的 `docs` 与 `code_and_tests.top_dir_recent_commits`，对照 [文档与 AI 规范瘦身](references/governance-guide.md#1-文档治理与面向-ai-文档瘦身) 执行：

1. **单源路由与去重**：核对其他宿主入口是否为单行 `@AGENTS.md`；`AGENTS.md` 超 `8–10 KB` 时收拢为四块结构并下沉细则，修复全部相对死链。
2. **三类清点与按需深度审计**：日常体检按“复述代码直接删 / 可机器检查先转自动化 / 关键取舍极简留”清理冗余文档与无用项目内 Skill；仅当常驻规则明显膨胀或去留有争议时，再按需启用指南里的盲测消融对比或对话记录（Transcript）审计。
3. **事实保鲜、原则文档与开发约定校准**：优先核查最久未动的 `README.md`、`DESIGN.md` 与架构文档；中大型或涉及外部输入、权限边界的项目可按需沉淀 `docs/PRODUCT.md`（产品原则）与 `docs/SECURITY.md`（威胁模型）并挂入 `AGENTS.md` 路由表；缺少开发约定或高风险目录失配时，按 [开发约定格式与生成指南](references/dev-profile.md) 起草或修订，经用户确认后写入 `AGENTS.md`。

### 3. 测试分层（L0–L3）与构建提速

结合快照的 `test_directories`、`defined_scripts` 与构建脚本，对照 [四层测试与构建提速](references/governance-guide.md#2-四层测试模型构建提速与真实指标验收) 执行：

1. **落定 L0–L3 分层**：检查快测是否带改动过滤且在 1 分钟内跑完，拆出耗时矩阵与孤儿测试。
2. **排查构建缓存与双轨分流**：将日常调试（增量编译、热替换、快速包）与交付前唯一一次正式包拆开，排查缓存失效元凶并把有效提速接入默认命令。
3. **清理全 Mock 假绿**：核查核心链路是否只测空壳假数据，按需建设真实规模只读样本与客观数值指标验收，守住无头无副作用底线。

### 4. 分支看板

阅读 [分支看板](references/branch-board.md)，按其中的分组、说法和版式执行：

1. 运行 `AUDIT_REPO --workspace "<项目路径>" --scope board --fetch --json`。无网络时去掉 `--fetch`，并说明云端状态可能滞后。
2. 对“需要你决定”和“正在进行”里的每条分支，读提交与主要改动，用一句直白的话说明改了什么并给出建议。
3. 宿主支持界面渲染时画出看板，否则输出参考里的 Markdown 模板；推送、合并、删除分支或清理目录均等用户选择后再做。

### 5. Worktree 环境卫生与机器防线落地

对照 [Worktree 环境卫生](references/governance-guide.md#3-并行-git-worktree-与环境卫生) 与 [机器防线落地](references/governance-guide.md#4-机器防线四级纠错阶梯棘轮linterhooks-与-ci) 执行：

1. **只读盘点 Worktree、失效缓存与孤儿进程**：
   - 检查子 Worktree 是否嵌套在主仓库内，按合入状态区分可复用/可清理项、无独立提交项与脏工作区；
   - 只读排查已失效的大型编译缓存目录（列出具体路径与体积）以及已删目录遗留的后台孤儿进程（列出 PID、工作目录与命令行），确认无其他活跃会话占用；
   - **体检阶段绝不自动删除或终止**：将清单交给用户逐项确认后再执行；涉及未合入提交先由独立只读 Agent 核对可恢复性。
2. **按四级纠错阶梯分步落地机器防线**：在目标仓库内按“架构消除 → 类型/带替代指引的 Lint → 行为测试 → 文档”的顺序根治高频重复失误（每条新检查须用历史错题代码反证能抓到失败），按需接入多维坏指标棘轮、渐进式 Linter/Formatter、版本化三段 Git Hooks、云端 CI/自托管 Runner、五段式 L3 运行验收规范与依赖白名单；独占真机 Merge Train 仅在多 PR 积压的高成本场景按需启用。
3. **边界止步**：连修两轮仍卡住的单个顽固缺陷转交 `oil-bug-fix`；用户同意把某类普遍问题写成自动检查后再由本 Skill 落地。

## 输出与后续衔接

体检阶段只输出有确切依据的事实清单与优先级建议；用户确认要改或要清理的项后再落盘执行并验证。

| 下游意图 | 衔接动作 |
| --- | --- |
| 体检识别到单文件膨胀或核心对象分散强耦合，需安全拆分 | 转交 `oil-refactor` 按 A/B/C 隔离与客观等价验收推进重构，并在同 PR 下调棘轮基线 |
| 体检暴露 CI 耗时、构建包体积或响应延迟等可量化瓶颈，需多轮调优或建周期任务 | 转交 `oil-optimize` 按基线采样与单变量实验闭环持续优化 |
| 将硬规矩落地为仓库内静态检查或 Linter 后清理旧审查项 | 配合 `oil-code-review` 删掉重复的人工审查规则 |

## 资源导航

- [references/governance-guide.md](references/governance-guide.md)：包含文档与 AI 规范瘦身（含按需消融与 Transcript 审计）、L0–L3 四层测试与构建提速、Worktree 与缓存/进程清理护栏，以及机器防线落地细则。
- [references/branch-board.md](references/branch-board.md)：生成分支看板时阅读，含字段说明、建议判断依据及界面/Markdown 两种版式。
- [references/dev-profile.md](references/dev-profile.md)：建立或校准 `AGENTS.md` 中 `oil-dev` 开发约定时阅读，含格式、四层测试对应、各 Skill 用法与生成步骤。
- [scripts/audit_repo.py](scripts/audit_repo.py)：零第三方依赖的文档死链与新鲜度、规范体积、Git 演进温差、大文件、CI 命令、Worktree 合入状态与分支看板采集脚本。
- [tests/test_audit_repo.py](tests/test_audit_repo.py)：`audit_repo.py` 的回归测试，仅在修改脚本时运行。
