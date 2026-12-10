[English](README.md) · 中文

<p align="center">
  <img src="./assets/readme/hero.zh-CN.svg" width="100%" alt="oil-dev-skills：给 AI 编程 Agent 用的开发流程。主线上用 oil-explore 探索，外部调研支线用 oil-research 核验一手资料并汇入 oil-plan 写方案；在 worktree 里委托实现、独立审查；通过合并门禁回到主线，最后治理。另有两条专用支线分别处理原因不明的缺陷排查（oil-bug-fix）与外部行为零变化的安全重构（oil-refactor），验证后经合并门禁回到主线。">
</p>

`oil-dev-skills` 是八个配合使用的 Agent Skill，装进 Claude Code、Codex 等支持 Skill 的编程 Agent 后，用自然语言就能调用。它们覆盖一次改动从内外查证到收尾治理的完整路径：先摸清仓内代码（需要外部选型、竞品或一手资料时并行深度调研），再写一份你看得懂的方案，按契约交给 Agent 实现，改完独立审查，阶段结束时整理文档、四层测试、构建与 Worktree。另有两条专用支线，分别处理原因不明的缺陷（`oil-bug-fix`）与外部行为零变化的结构重构（`oil-refactor`）。

每个 Skill 都能单独使用。小改动不用走完整流程，Agent 说清改法后直接改，再跑一次相关的快测。

## 它解决什么问题

项目变大以后，直接让 AI 改代码，常会遇到下面这些情况。每一条都对应流程里的一个具体做法：

- **没看清现有代码就动手，又写了一份重复的工具函数。** `oil-explore` 先只读地查清调用链，并列出能复用的组件和函数。
- **技术选型或竞品调研全靠单路乱搜，混进过时水文和常识套话，漏掉生产级限制。** `oil-research` 先锚定本地现状，再按正交维度并行核验一手源与时效，做口径与反事实校验，长报告固定落盘为 Markdown 文档并把已核实结论交给方案阶段。
- **方案写得太技术，看不出到底要改什么。** `oil-plan` 用“外部有什么变化、复用什么、这次不做什么”来讲方案，把需要你拍板的取舍单独列出来。
- **每改两行就跑一遍全量测试，时间都花在等待上。** 派发契约规定编码途中只跑编译、类型检查和 lint 这类秒级检查，写完再跑和这次改动相关的快测；全量测试和构建留到合并前再跑。
- **改动超出了方案范围，碰了不该碰的目录，或者把新功能直接塞进了几千行的巨文件。** 审查开始前，脚本会先对照方案和项目约定，把越界文件、禁改目录与超上限净增的代码文件单独标出来。
- **快测清单越塞越慢、构建缓存悄悄失效，或 100% Mock 假绿测试掩盖真机卡顿。** `oil-govern` 建立 L0–L3 四层测试模型，拆分日常调试与正式发版路径，排查缓存失效并把提速配置接进默认命令，同时落地多维棘轮、渐进式 Linter、Git Hooks、CI 与真实规模客观指标验收。
- **单文件膨胀到几千行，或核心对象与状态分散到多文件直接读写内部细节，一重构又怕改坏线上业务。** `oil-refactor` 负责在不改变外部行为的前提下拆大文件、解耦耦合状态与清理重复实现：把纯文件搬移与内部等价重构分包隔离，杜绝顺手混入行为改动，用锁定测试与客观等价验收兜底，并在同一 PR 收紧仓库质量基线。
- **修 bug 只挡住了症状，同样的写法在别处还留着。** `oil-bug-fix` 先复现、找到根因，在坏数据产生的地方修；再判断是不是普遍问题，是就全仓排查，并提议自动检查、可观测性补齐或审查重点，防止再犯。
- **`AGENTS.md` 越塞越肿、无用项目内 Skill 占满上下文，旧 Worktree、失效构建缓存与孤儿进程越堆越多。** `oil-govern` 把 `AGENTS.md` 收拢成按任务路由的精简入口，清点冗余 AI 文档与无用项目内 Skill（规则明显膨胀时可按需做盲测消融与对话记录审计），并只读盘点死链、新鲜度、Worktree 合入状态、失效缓存与孤儿进程，逐项确认后再清理。
- **分支越来越乱：以为 Agent 在主分支改，其实在别的工作树；本地 main 和云端对不上；有的改动只在一台电脑上。** `oil-govern` 生成一个分支看板，说清每个分支在哪、推没推、进没进主干、改了什么，并对每条给出建议。

## 审查前，先对一遍范围

下面是在一个示例仓库上的实际运行。仓库的 `AGENTS.md` 写明 `src/storage/` 是高风险目录、`vendor/` 不能手改；已确认的方案只允许改 `src/export/**` 和 `tests/**`。实现完成后，`oil-code-review` 自带的采集脚本在审查开始前，就把三类需要注意的文件列了出来：

<p align="center">
  <img src="./assets/readme/review-check.zh-CN.svg" width="100%" alt="左边是 AGENTS.md 里的开发约定和方案允许改动的范围，右边是 review_helper.py 的输出：src/storage/project_file.py 落在高风险目录，vendor/ffmpeg/wrap.py 落在禁改目录，另有 3 个文件超出方案允许范围。">
</p>

接下来审查会这样处理它们：

- **高风险目录**里的改动，交给一个干净上下文的 Agent 做独立深审。
- **禁改目录**里的改动，除非方案明确允许，否则列为阻塞问题。
- **超出方案范围**的文件逐个确认：确实必要的向你说明，顺手发散的列为阻塞问题。

## 八个 Skill

- **探索 · [`oil-explore`](skills/oil-explore/SKILL.md)**：只读盘点仓库的目录规模、规范文件和真实可用的测试、构建命令；大项目按模块分给几个只读子 Agent 并行查调用链（顺手标出分散到多文件直接读写内部细节的核心对象），并带步数预算、掉队熔断与限次补探控制。
- **调研 · [`oil-research`](skills/oil-research/SKILL.md)**：面向技术选型、竞品与定价评估、一手资料筛选和外部方案拆解的深度调研。去水文核验一手源与时效，按正交维度并行取证（带步数预算、掉队熔断与口径反事实自查），长报告固定落盘到 `docs/research/`（跨项目调研落盘到 `~/.oil-dev/research/`），对话里只留路径与精简结论。
- **方案 · [`oil-plan`](skills/oil-plan/SKILL.md)**：按轻重分三级。小改动直接改；常规需求在对话里对齐方案；跨模块改造写成规格文档，可以拆到多个 Worktree 并行并隔离编译缓存。常规和跨模块的方案在给你看之前，默认先经过独立挑刺，核对单一来源、显式状态机与可观测性约定。实现完成后核验结构化门禁报告，再按清单收尾合并。你要求用子 Agent 模式时，主 Agent 只做决策，执行全部交给子 Agent。
- **委托 · [`oil-delegate`](skills/oil-delegate/SKILL.md)**：把任务交给本机已安装的 Claude Code、Codex、Antigravity 等 CLI Agent，结果带回当前会话，也能接着追问。代码审查、方案挑刺、疑难会诊和实现可以分别记住交给谁。
- **审查 · [`oil-code-review`](skills/oil-code-review/SKILL.md)**：只审代码，在完成功能实现、重构或缺陷修复后准备交付、提交、提 PR 或合并前主动触发。先对照方案查越界、文件膨胀与重构 A/B/C 隔离，再按风险分级：低风险改动走轻量核验；核心逻辑、高风险或文件膨胀改动从五个方面做独立深审，覆盖真实指标测试、SSOT 与结构边界、冗余、运行期错误与稳定错误码、安全与兼容；R2+ 复审优先续接原审查会话只看增量 Diff。
- **重构 · [`oil-refactor`](skills/oil-refactor/SKILL.md)**：负责中大型仓库外部行为零变化的结构解耦与安全重构。帮你将膨胀大文件、分散耦合状态与重复实现拆成可逆小包，将纯搬移（经 `refactor_check.py` 输出非搬移行明细核对）与行为锁定的等价重构严格分包，拒绝混入功能改动或顺手修 Bug，避开计划发版冻结窗口，并在同一 PR 收紧仓库质量基线。
- **修缺陷 · [`oil-bug-fix`](skills/oil-bug-fix/SKILL.md)**：处理原因还不清楚的缺陷。先写失败测试复现，优先利用统一日志、稳定错误码与结构化诊断信息，结合历史二分、往回追错误值或对照实验找到根因并在源头修复；高成本真机/远程测试一次收齐全部失败与日志再成批修。判断是普遍问题或存在可观测性缺口时，提议自动检查、日志/错误码补齐或审查重点。原因清楚的小修补直接走 `oil-plan`。
- **治理 · [`oil-govern`](skills/oil-govern/SKILL.md)**：精简 AI 文档与无用项目内 Skill（规则明显膨胀时按需做盲测消融与对话记录审计），建立 L0–L3 四层测试与构建缓存提速，只读盘点并经逐项确认后清理 Worktree、失效缓存与孤儿进程，用分支看板讲清每条分支状态并给建议，维护 `oil-dev` 开发约定，并落地防退化静态检查、渐进式 Linter、版本化 Git Hooks 与 CI（独占真机多 PR 积压时按需引入 Merge Train）。Agent 能画界面时把看板画出来，不能时用 Markdown 写。

## 安装

把下面这句话发给你的 Agent：

```text
请帮我安装这个 Skill 仓库：https://github.com/oil-oil/oil-dev-skills
```

也可以用命令行安装整套：

```bash
npx skills add oil-oil/oil-dev-skills
```

只想装其中一个，用 `--skill` 指定名称：

```bash
npx skills add oil-oil/oil-dev-skills --skill oil-code-review
```

安装后不需要额外配置：

- `oil-explore`、`oil-research`、`oil-plan`、`oil-code-review`、`oil-govern`、`oil-refactor` 的脚本只读取 Git、文件结构或本机偏好，不需要 API Key，也不限定编程语言（`oil-research` 联网查证复用宿主自带的检索与网页读取能力）。
- `oil-delegate` 第一次使用时，会自动找出本机已安装的 CLI Agent，问你要启用哪些。
- 代码审查、方案挑刺这类用途交给谁，第一次用到时问你一次就记住了，之后也可以直接说“以后 review 都交给 codex”。这些偏好保存在本机 oil-delegate 自己的配置里，不写进项目。
- 如果之前单独装过 [oil-delegate](https://github.com/oil-oil/oil-delegate)，装整套后只保留一份，避免出现两个同名 Skill。

## 怎么用

直接用自然语言告诉 Agent 要做什么。一个跨模块的需求，通常按下面的顺序走：

```text
先用 oil-explore 摸清这个项目里导出视频的完整调用链，看看有哪些现成的组件和函数可以复用。
```

```text
用 oil-research 调研一下我们给这个产品做多语言和海外网页版的机会：核实竞品定价、SEO 切入词和技术改造成本，写一份完整的 Markdown 调研报告。
```

```text
我想给时间轴加上多选批量剪切，用 oil-plan 写一份我能看懂的方案，把需要我拍板的取舍列出来，先别改代码。
```

```text
方案没问题，通过 oil-delegate 交给 codex 按方案实现，写完跑相关的快测就行。
```

```text
用 oil-code-review 审一下当前分支的改动，重点看核心业务和打包后的运行有没有隐患。
```

```text
这个功能用 oil-plan 的子 Agent 模式做：你只做决策，探索、写代码和审查都交给子 Agent。
```

```text
用 oil-govern 给全仓做一次体检，看看文档有没有过期、测试分层合不合理、哪些 Worktree 可以清理。
```

```text
用 oil-govern 给我看一下分支看板：每个分支在哪、改了什么、该怎么处理。
```

审查通过后，`oil-plan` 会按收尾清单跑一次合并门禁，按仓库约定提交合并，再清理已经合入的 Worktree。

遇到原因不明的缺陷，直接描述现象就行：

```text
用 oil-bug-fix 查一下：海外用户说每日报表里有些订单被算到了前一天，我们这边没发现。
```

需要拆分膨胀大文件、梳理缠绕状态或清理重复实现，且保证外部功能表现完全不变时：

```text
用 oil-refactor 把这个过于庞大的导出控制器拆成几个职责清楚的子模块，顺便清理里面堆起来的重复开关逻辑，保证外部功能表现完全不变。
```

## 项目开发约定（推荐）

在目标仓库的 `AGENTS.md` 里加一个标题含 `oil-dev` 的小节，写下 L0–L3 各层检查与测试命令、高风险目录和禁改目录：

```markdown
## 开发约定（oil-dev）

- 静态：`ruff check`
- 快测：`pytest tests/{target} -q`
- 门禁：`make ci`
- 验收：`make acceptance`
- 高风险：`src/storage/**`、`src/auth/**`、`migrations/`
- 禁改：`vendor/`、`src/generated/**`
```

其中 `静态`（L0，5 秒内不重编静态检查）与 `验收`（L3，真实环境/大样本验收）为可选扩展，与必填的 `快测`（L1）、`门禁`（L2）和 `高风险` 共同对应四层测试模型。写好之后，几个 Skill 会直接读取它：`oil-explore` 不用再猜测试命令，`oil-plan` 把各层命令写进派发契约，`oil-code-review` 像上面的例子那样标出高风险和禁改的文件，`oil-refactor` 也会据此核对超限文件拆减并跑通对应验收。没有这一节时，各 Skill 按内置的默认规则判断。

不想手写的话，对 Agent 说“用 oil-govern 帮我生成开发约定”。格式和生成步骤见 [dev-profile.md](skills/oil-govern/references/dev-profile.md)。

## 个人偏好

只跟你自己有关的设置，写在本机的 `~/.oil-dev/preferences.md`。整个系列共用这一个文件，每个 Skill 一节，用自然语言写；紧跟在 Skill 标题下的文字对所有宿主生效，`### 宿主名` 下面的只对那个宿主生效。它不进项目仓库，团队共享的约定仍然写在上面的开发约定里。

目前 `oil-plan` 会读它来决定是否默认用子 Agent 模式，`oil-explore` 和 `oil-research` 会在并行派发子 Agent（以及 `oil-research` 决定长报告默认落盘目录）时读取它。你可以写清楚在不同宿主里怎么派发子 Agent：用哪种机制、什么模型、最多派几个、结束后怎么回收。

```markdown
## oil-plan

用子 Agent 模式：你只做决策。

## oil-explore

探索子 Agent 最多 3 个。

### antigravity

- 用 swarm 派发探索子 Agent，每个 Worker 用 `<模型 ID>`。
- 收齐所有简报后结束 Worker。

### claude-code

- 用 Explore 子 Agent，模型 haiku。

## oil-research

长调研报告统一保存到 ~/.oil-dev/research/。
```

可以直接打开文件改，也可以告诉 Agent，由它整理后保存：

```text
以后在 Claude Code 里用 oil-explore，探索子 Agent 用 haiku，最多派 3 个。
```

没有写的部分按默认做法：选轻量快速的模型，派 2–3 个。`oil-delegate` 的偏好（启用哪些 CLI Agent、各用途交给谁）保存在它自己的配置里，不在这个文件中。

## 权限与适用边界

- `oil-explore` 全程只读。`oil-research` 只做外部查证、本地只读锚定和落盘 Markdown 调研报告（写入 `docs/research/`、`~/.oil-dev/research/` 或用户指定目录），不修改业务代码。`oil-code-review` 和 `oil-govern` 采集事实时也只读；要改规范文档、删测试或移除 Worktree 时，会先给出依据，等你确认。
- `oil-plan` 在需要你拍板的问题确认之前，不会开始跨模块的修改。
- 重要操作之前（合进主干、批量删除文件、删除带有未合入提交的分支或工作树、改写已推送的历史、改数据格式或数据库结构、打包发布、改对外接口），先由一个独立的只读 Agent 检查会影响什么、能不能撤回、有没有漏掉的东西，你看过检查结果再确认。
- `oil-refactor` 严守外部行为零变化，把纯文件搬移与行为锁定的内部重构分包隔离（不顺手混入功能改动或旧缺陷修复）；若项目有计划发版周期，在临近发版的冻结窗口内暂停合入大范围治理与重构 PR；每个小包完成后交接 `oil-code-review` 核验而非擅自合入主干。
- `oil-bug-fix` 找根因期间只加测试和临时日志，不改产品代码；新增自动检查、改 `AGENTS.md` 或 `REVIEW.md` 之前会先问你。
- 通过 `oil-delegate` 做代码审查、方案挑刺和疑难会诊时，自动使用只读模式，结束后检查工作区有没有变化。派发写代码的任务前，要求工作区是干净的，或者使用独立的 Worktree。
- 交给外部 CLI Agent 的任务描述和相关文件，会发送给对应的模型服务商，可能产生费用。不要把密钥或凭据写进任务描述。
- 脚本只依赖 Python 3.10+ 标准库与 Git（`oil-refactor` 的行级搬移识别需 Git 2.19+）。目前在 macOS 上测试过，Linux 和 Windows 还没有实机验证。
- 这套 Skill 不负责打包和发布。签名、公证、部署这些步骤跟具体产品关系很大，建议写成目标仓库自己的脚本。

## 延伸阅读

这套工作流是从日常开发多模块项目里整理出来的。相关做法可以参考 Oil Book 里的三篇记录：

- [《如何使用 AI 长期开发一个复杂项目》](https://book.oiloil.org/articles/agent-long-project-management?utm_source=github&utm_medium=referral&utm_campaign=oil-dev-skills-readme-zh)：Claude 与 Codex 怎么分工、什么时候跑快测和门禁，以及规则、测试与文档怎么日常维护。
- [《怎样用好子 Agent》](https://book.oiloil.org/articles/subagent-workflow?utm_source=github&utm_medium=referral&utm_campaign=oil-dev-skills-readme-zh)：什么任务值得拆给子 Agent、角色怎么划分，以及跨工具调用怎么配合。
- [《如何在复杂项目里用 AI 高效开发与治理》](https://book.oiloil.org/articles/complex-project-ai-efficiency?utm_source=github&utm_medium=referral&utm_campaign=oil-dev-skills-readme-zh)：L0–L3 四层测试与构建缓存提速、真实指标与错误可观测、模块边界与 A/B/C 安全重构、棘轮/钩子/CI 机器防线与 AI 文档消融瘦身，以及多路并行 Worktree 隔离。

<details>
<summary>维护与测试</summary>

运行全部单元测试，不调用任何模型，不到一分钟就能跑完：

```bash
# macOS / Linux
python3 scripts/verify_repo.py

# Windows
py -3 scripts/verify_repo.py
```

装了 [oil-skill-creator](https://github.com/oil-oil/oil-skill-creator) 的话，加上 `--validator <oil-skill-creator 目录>/scripts/validate_skill.py`，还会检查每个 Skill 是否符合公开发布的写法规范。

`skills/oil-delegate` 和独立仓库 [oil-delegate](https://github.com/oil-oil/oil-delegate) 保持一致。同时维护两边时，可以用同步脚本检查：

```bash
python3 scripts/sync_delegate.py --check
```

</details>

## License

[MIT](LICENSE)
