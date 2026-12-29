English · [中文](README.zh-CN.md)

<p align="center">
  <img src="./assets/readme/hero.svg" width="100%" alt="oil-dev-skills: a development workflow for AI coding agents. Explore on main and run external primary-source research via oil-research into oil-plan; branch into a worktree to delegate implementation and run independent code review; pass the merge gate back to main, then govern. Three dedicated side tracks handle unknown-cause debugging (oil-bug-fix), behavior-preserving structural refactoring (oil-refactor), and metric-driven continuous optimization (oil-optimize) before returning through the merge gate.">
</p>

`oil-dev-skills` is a set of nine Agent Skills that work together. Once installed in a skill-compatible coding agent such as Claude Code or Codex, you can invoke them in plain language. They cover the full path from internal and external fact-finding to post-merge cleanup: map the existing code (and run deep parallel external research when evaluating tools, competitors, or primary sources), write a plan you can actually read, hand off end-to-end implementation under a goal-oriented contract, review the diff in a clean context, and tidy up docs, tests, build pipelines, and worktrees at the end of a milestone. Three dedicated tracks handle unknown-cause bugs and flaky test queues (`oil-bug-fix`), zero-behavior-change structural refactoring and dead code cleanup (`oil-refactor`), and metric-driven continuous optimization and recurring routines (`oil-optimize`).

Each skill also works on its own. Small changes don't need the full workflow—the agent explains the change, edits the code directly, and runs the relevant quick tests.

## What problems it solves

As a project grows, asking an AI agent to edit code directly often runs into the same issues. Each one maps to a specific practice in this workflow:

- **Writing duplicate helpers before understanding the existing code.** `oil-explore` traces call chains in read-only mode first and lists existing components and functions you can reuse.
- **Technical evaluations or competitor research turning into single-threaded web searches packed with stale SEO filler and generic truisms.** `oil-research` anchors on local constraints first, fans out parallel sub-agents across orthogonal angles with primary-source filtering, step budgets, and metric sanity checks, and writes long reports to fixed Markdown files so `oil-plan` can build on verified facts.
- **Plans that read like low-level implementation dumps.** `oil-plan` explains changes in terms of what changes externally, what gets reused, and what is out of scope this time, pulling out the trade-offs that need your call.
- **Running the full test suite after every two lines of code.** The dispatch contract limits mid-coding checks to second-level compile, typecheck, and lint runs, followed by quick tests related to the change once coding is done. Full test suites and builds wait until the merge gate.
- **Diffs that drift beyond the agreed plan, touch restricted directories, or keep piling new features onto mega-files.** Before review starts, a helper script compares the diff against the confirmed plan and project conventions and flags out-of-scope files, do-not-edit paths, and oversized code file growth upfront.
- **Quick tests quietly growing slow, build caches getting busted, or all-mock test suites hiding real-world stalls.** `oil-govern` structures tests into four tiers (L0–L3), separates fast debug builds from release packaging, troubleshoots build cache invalidation so speedups live on the default path, and installs automated guardrails (ratchets, incremental linters, Git hooks, CI, and real-scale metric checks).
- **Files bloating past thousands of lines, core objects scattered with direct access to internals, or dead code piling up while cleanup risks breaking working behavior.** `oil-refactor` breaks down oversized modules, cleans up dead code and duplicate implementations, and decouples tangled state without changing external behavior: it keeps pure file moves separate from logic-preserving refactors, verifies static and dynamic references, enforces objective equivalence with characterization tests, and tightens repo quality baselines in the same PR.
- **CI pipelines drifting slower, bundle sizes creeping up, or key interactions lagging without an objective way to verify real gains.** `oil-optimize` measures a repeatable baseline from real data sources, iterates on single-variable hypotheses while keeping regression tests intact (reverting negative or noisy experiments), stops once the target or diminishing-return threshold is hit, locks in new budgets, and generates host-neutral goal-oriented recurring maintenance (Routine) specs.
- **Patching symptoms while flaky CI tests keep breaking builds or edge inputs hide crashes.** `oil-bug-fix` reproduces failures and traces root causes so fixes land where bad data originates; it can triage flaky test queues directly from CI history and use lightweight fuzzing to shrink edge-case crashes before checking for systemic patterns and proposing automated checks or review rules.
- **`AGENTS.md` growing bloated, drifting out of sync with the code, and stale worktrees or orphan build caches piling up.** `oil-govern` trims `AGENTS.md` into a task-routed entrypoint, cleans redundant AI-facing docs and unused project skills (with optional blind ablation and transcript review when rules are heavily bloated), checks documentation links, freshness, and worktree/cache status, and waits for your explicit confirmation before removing anything.
- **Losing track of branches: an agent editing in another worktree, local `main` drifting from the remote, work that only exists on one machine.** `oil-govern` builds a branch board that shows where every branch lives, whether it is pushed and merged, what it changes, and what to do with it, with its own recommendation for each one.

## Check scope before reviewing

Here is a real run on a sample repository. Its `AGENTS.md` marks `src/storage/` as high-risk and `vendor/` as do-not-edit, while the confirmed plan only allows changes under `src/export/**` and `tests/**`. Once implementation finishes, `oil-code-review`'s helper script flags three groups of files before the review itself begins:

<p align="center">
  <img src="./assets/readme/review-check.svg" width="100%" alt="On the left are the dev profile in AGENTS.md and the allowed scope from the confirmed plan. On the right is the output from review_helper.py: src/storage/project_file.py falls under a high-risk path, vendor/ffmpeg/wrap.py falls under a do-not-edit path, and 3 files fall outside the plan's allowed scope.">
</p>

The review then handles each group differently:

- **High-risk paths** go to an agent with a clean context for an independent deep review.
- **Do-not-edit paths** are treated as blocking issues unless the confirmed plan explicitly allowed them.
- **Files outside the plan scope** are checked one by one: necessary additions are explained to you, while opportunistic drive-by edits are marked as blocking.

## The nine skills

- **Explore · [`oil-explore`](skills/oil-explore/SKILL.md)**: Takes a read-only inventory of directory size, convention files, and working test and build commands. On larger repositories, it dispatches read-only sub-agents by module to trace call chains in parallel (including flagging core objects or state scattered across multiple files without clear encapsulation), with per-worker step budgets, straggler cancellation, and bounded follow-up passes.
- **Research · [`oil-research`](skills/oil-research/SKILL.md)**: Runs decision-oriented external research for technical selection, competitor and pricing analysis, primary-source curation, and external product breakdowns. It filters out SEO filler, checks source recency and metric caveats, fans out orthogonal parallel sub-agents (with step budgets and straggler cutoffs), and saves long reports as Markdown files under `docs/research/` (or `~/.oil-dev/research/` for standalone research), leaving a concise summary and file link in chat.
- **Plan · [`oil-plan`](skills/oil-plan/SKILL.md)**: Scales across three levels. Small edits go straight to code; regular features align on a plan in chat; cross-module changes become a written spec that can fan out across multiple worktrees with isolated build caches. Once approved, L2/L3 work executes end to end with human gates only at architecture, contract, or product trade-off decisions, using goal-oriented dispatch contracts (specifying targets, real data sources, scope, and destructive real-artifact boundary probing rather than micromanaging intermediate steps). Regular and cross-module plans get an independent critique before you see them, checking SSOT, explicit state machines, and observability conventions. After implementation, it verifies structured gate reports and merges through a closing checklist. When you ask for sub-agent mode, the main agent only makes decisions while sub-agents do all the execution.
- **Delegate · [`oil-delegate`](skills/oil-delegate/SKILL.md)**: Hands off a well-bounded task to locally installed CLI agents such as Claude Code, Codex, or Antigravity, returns structured results to your current session, and lets you follow up in the same thread. It can remember which agent you prefer for code review, plan critique, debugging consultations, and implementation.
- **Review · [`oil-code-review`](skills/oil-code-review/SKILL.md)**: Reviews code diffs only, and triggers proactively before delivery, commit, PR, or merge on non-trivial features, refactors, optimizations, and bug fixes. It checks scope drift, oversized file growth, refactor A/B/C isolation, and optimization metric integrity first, then grades by risk: fast lightweight checks for low-risk edits, and a five-part deep review in a clean context for core logic, high-risk, or oversized changes—covering real-metric testing, SSOT/structural boundaries, redundancy, runtime errors and stable error codes, and security (consulting the repo's threat model on demand when security boundaries are touched) and compatibility. Follow-up rounds resume the same review thread on incremental diffs only.
- **Refactor · [`oil-refactor`](skills/oil-refactor/SKILL.md)**: Decouples oversized files, scattered coupled state, dead code, and duplicate implementations in mid-to-large repositories while keeping external behavior strictly unchanged. It ships reversible small PRs that separate pure file moves (verified via `refactor_check.py`'s non-moved line details) from behavior-locked internal refactors and reference-checked dead code removal, refuses to mix behavior changes or drive-by bug fixes, respects planned pre-release freeze windows, and tightens repo baselines in the same PR.
- **Optimize · [`oil-optimize`](skills/oil-optimize/SKILL.md)**: Drives behavior-preserving optimization around measurable metrics—CI duration, bundle size, interaction or API latency, and startup/memory overhead—plus recurring maintenance routines. Uses `metric_bench.py` for multi-run baseline and candidate comparisons, iterates on single-variable hypotheses while keeping tests green (reverting negative or noisy attempts), stops on target or diminishing returns, locks in new budgets, and authors host-neutral goal-oriented Routine specs.
- **Bug Fix · [`oil-bug-fix`](skills/oil-bug-fix/SKILL.md)**: Handles unknown-cause bugs, CI flaky test queues, and fuzzing-discovered crashes. It reproduces failures with a failing test, uses structured logs, stable error codes, and CI failure history (plus lightweight fuzzing and input shrinking for boundary crashes) alongside git bisect, backward value tracing, or controlled experiments to locate the root cause and fix where the bad state starts. For expensive remote or real-device runs, it collects all failures and logs in one complete pass before batch-fixing. If the pattern is systemic—or observability gaps caused guesswork—it proposes an automated check, observability improvement, or review rule. Small fixes with a known cause go straight through `oil-plan`.
- **Govern · [`oil-govern`](skills/oil-govern/SKILL.md)**: Audits and trims AI docs and unused project skills (recommending on-demand `docs/PRODUCT.md` and `docs/SECURITY.md` threat models wired into `AGENTS.md` routing, with optional blind ablation and transcript review when rules grow bloated), structures four-tier testing (L0–L3), real-artifact destructive boundary verification, and build cache speedups, inspects worktrees, stale build caches, and orphan processes (confirming item by item before cleanup), shows a branch board with a recommendation for every unmerged branch, maintains your dev profile, and installs automated static checks, incremental linters, versioned Git hooks, and CI (plus optional Merge Train for scarce real-device runners). The board is drawn as UI when your agent can render it, and as Markdown otherwise.

## Installation

Send this to your agent:

```text
Please install this skill repository for me: https://github.com/oil-oil/oil-dev-skills
```

Or install the full set from the terminal:

```bash
npx skills add oil-oil/oil-dev-skills
```

To install a single skill, pass `--skill`:

```bash
npx skills add oil-oil/oil-dev-skills --skill oil-code-review
```

No extra configuration is required after installation:

- The scripts in `oil-explore`, `oil-research`, `oil-plan`, `oil-code-review`, `oil-govern`, `oil-refactor`, and `oil-optimize` only inspect Git state, file structure, benchmark output, or local preferences. They need no API keys and work with any programming language (`oil-research` uses your host agent's built-in web search and browsing tools for external lookup).
- On first use, `oil-delegate` detects which CLI agents are installed on your machine and asks which ones you want to enable.
- When a task type such as code review or plan critique comes up for the first time, `oil-delegate` asks once which agent should handle it and remembers your choice. You can also say things like "Always use codex for reviews from now on." These preferences live in `oil-delegate`'s local config and are never written into the repository.
- If you previously installed [oil-delegate](https://github.com/oil-oil/oil-delegate) on its own, keep only one copy after installing the full set so you don't end up with duplicate skill names.

## Usage

Tell your agent what you want in plain language. A cross-module feature typically follows this order:

```text
Use oil-explore to trace the full video export call chain in this repo and list existing components and helpers we can reuse.
```

```text
Use oil-research to evaluate adding multi-language support and a web version for this product: verify competitor pricing, SEO entry terms, and engineering effort, and save a full Markdown report.
```

```text
I want to add multi-select batch splitting to the timeline. Use oil-plan to write a plan I can easily follow and list the trade-offs that need my decision. Don't change any code yet.
```

```text
The plan looks good. Use oil-delegate to have codex implement it according to the plan and run the relevant quick tests when done.
```

```text
Use oil-code-review to review the changes on the current branch, focusing on core logic and packaged runtime behavior.
```

```text
Use oil-plan in sub-agent mode for this feature: you only make decisions, and sub-agents do the exploring, coding, and review.
```

```text
Use oil-govern to audit the repository—check for stale docs, review the test tiering, and see which worktrees can be cleaned up.
```

```text
Use oil-govern to show me the branch board: where each branch is, what it changes, and what I should do with it.
```

Once review passes, `oil-plan` runs the merge gate from its closing checklist, commits and merges according to the repo's conventions, and cleans up the merged worktree.

When you run into a bug whose cause isn't clear, describe the symptom directly:

```text
Use oil-bug-fix to investigate: overseas users report that some orders in the daily report are counted under the previous day, and we haven't been able to reproduce it locally.
```

When a core module has grown too large or tangled, or dead code has accumulated, and you want to clean it up without changing how it behaves:

```text
Use oil-refactor to break down this oversized export controller into focused sub-modules and remove unreachable legacy helpers without changing any external behavior.
```

When you want to drive down a measurable metric—such as CI duration, bundle size, or response latency—without breaking business behavior (or define a weekly maintenance routine):

```text
Use oil-optimize to bring main-branch CI P90 duration under 5 minutes: baseline the last 30 real CI runs, iterate on bottlenecks while keeping tests green, and draft a weekly Routine spec once the target is met.
```

## Project dev profile (recommended)

Add a section whose heading contains `oil-dev` to the target repository's `AGENTS.md` to record your L0–L3 test/check commands, high-risk paths, and do-not-edit paths:

```markdown
## Dev profile (oil-dev)

- static-check: `ruff check`
- quick-test: `pytest tests/{target} -q`
- merge-gate: `make ci`
- acceptance: `make acceptance`
- high-risk: `src/storage/**`, `src/auth/**`, `migrations/`
- do-not-edit: `vendor/`, `src/generated/**`
```

`static-check` (L0, <5s) and `acceptance` (L3, real-environment/large-sample) are optional alongside the required `quick-test` (L1), `merge-gate` (L2), and `high-risk` entries. Once added, the skills read it directly: `oil-explore` stops guessing test commands, `oil-plan` copies them into the dispatch contract, `oil-code-review` flags changes in `high-risk` and `do-not-edit` paths as shown above, and `oil-refactor` uses it to verify shrunk oversized files and run the matching checks. Without this section, each skill falls back to its built-in defaults.

If you'd rather not write it by hand, tell your agent: "Use oil-govern to generate a dev profile for this repo." See [dev-profile.md](skills/oil-govern/references/dev-profile.md) for the format and generation steps.

## Personal preferences

Settings that apply only to you live in `~/.oil-dev/preferences.md` on your machine. All skills in this collection share that single file, with one section per skill written in plain language. Notes directly under a skill heading apply across all host agents, while notes under `### <host-name>` apply only to that host. This file stays out of project repositories; team-wide conventions still belong in the dev profile above.

Currently, `oil-plan` reads it to decide whether sub-agent mode is on by default, and `oil-explore` and `oil-research` read it when fanning out parallel sub-agents (and when `oil-research` chooses the default directory for long reports). You can specify how each host should dispatch sub-agents: which mechanism to use, which model to pick, the maximum number of sub-agents, and how to clean them up afterward.

```markdown
## oil-plan

Use sub-agent mode: you only make decisions.

## oil-explore

At most 3 exploration sub-agents.

### antigravity

- Dispatch exploration sub-agents with swarm, using `<model-id>` for each worker.
- Kill the workers once all briefs are collected.

### claude-code

- Use the Explore sub-agent with the haiku model.

## oil-research

Save long research reports to ~/.oil-dev/research/.
```

You can edit the file directly or tell your agent to save a preference for you:

```text
From now on, when using oil-explore in Claude Code, run exploration sub-agents on haiku and dispatch at most 3 of them.
```

Anything left unspecified uses the default: 2–3 sub-agents on a fast, lightweight model. Preferences for `oil-delegate` (which CLI agents are enabled and which agent handles each task type) are stored in its own config file rather than here.

## Permissions, privacy, and boundaries

- `oil-explore` is strictly read-only. `oil-research` only performs external lookup, read-only local anchoring, and saving Markdown research reports (under `docs/research/`, `~/.oil-dev/research/`, or a user-specified directory) without modifying application code. `oil-code-review` and `oil-govern` are also read-only while gathering facts; before editing docs, deleting tests, or removing worktrees, they show the evidence and wait for your confirmation.
- `oil-plan` does not start cross-module code edits until open trade-offs have your sign-off.
- Before important operations—merging into the main branch, bulk deletes, deleting branches or worktrees with unmerged commits, rewriting pushed history, changing data formats or database schemas, releasing, or changing public interfaces—an independent read-only agent checks what will be affected, whether it can be undone, and what might be missing. You then confirm with that check in front of you.
- `oil-refactor` keeps external behavior unchanged, separates pure file moves from behavior-locked internal refactors and dead code cleanup, refuses to mix behavior changes or incidental bug fixes into refactor PRs, pauses large refactors during planned pre-release freeze windows, and hands off to `oil-code-review` rather than merging directly.
- `oil-optimize` optimizes measurable metrics without weakening behavior or test assertions, reverts negative or noisy experiments immediately, asks before modifying CI budgets or repo ratchets, and hands non-trivial edits off to `oil-code-review`.
- While isolating a root cause, `oil-bug-fix` only adds tests and temporary diagnostic logs without altering production behavior; it asks before adding automated checks or updating `AGENTS.md` or `REVIEW.md`.
- When `oil-delegate` runs code reviews, plan critiques, or debugging consultations, it uses read-only mode automatically and verifies afterward that the working tree is untouched. Before dispatching a task that writes code, it requires a clean working tree or an isolated worktree.
- Prompts and files handed to external CLI agents are sent to their respective model providers and may incur usage costs. Do not include secrets or credentials in task prompts.
- All helper scripts rely only on the Python 3.10+ standard library and Git (`oil-refactor`'s line-level move detection requires Git 2.19+). They have been tested on macOS; Linux and Windows have not yet been verified on physical machines.
- This collection does not handle packaging or release publishing. Signing, notarization, and deployment are product-specific and are best kept as scripts in the target repository.

## Further reading

This workflow is distilled from maintaining multi-module software long-term with AI agents. Related write-ups on Oil Book (in Chinese):

- [Managing Complex Projects with AI Long-Term](https://book.oiloil.org/articles/agent-long-project-management?utm_source=github&utm_medium=referral&utm_campaign=oil-dev-skills-readme-en): Model division of labor, test tiering, and ongoing rule and doc maintenance.
- [Getting the Most Out of Sub-Agents](https://book.oiloil.org/articles/subagent-workflow?utm_source=github&utm_medium=referral&utm_campaign=oil-dev-skills-readme-en): When to split work across sub-agents, role boundaries, and cross-tool delegation.
- [Efficient AI Development and Governance in Complex Projects](https://book.oiloil.org/articles/complex-project-ai-efficiency?utm_source=github&utm_medium=referral&utm_campaign=oil-dev-skills-readme-en): Four-tier testing and build cache optimization, real-scale metric verification and observability, safe A/B/C refactoring with module boundaries, automated guardrails and AI-doc ablation, and isolated parallel worktrees.

<details>
<summary>Maintenance and testing</summary>

Run all unit tests without calling any models (finishes in under a minute):

```bash
# macOS / Linux
python3 scripts/verify_repo.py

# Windows
py -3 scripts/verify_repo.py
```

If you have [oil-skill-creator](https://github.com/oil-oil/oil-skill-creator) installed, pass `--validator <path-to-oil-skill-creator>/scripts/validate_skill.py` to also check each skill against public authoring guidelines.

`skills/oil-delegate` stays in sync with the standalone [oil-delegate](https://github.com/oil-oil/oil-delegate) repository. When maintaining both, verify they match with:

```bash
python3 scripts/sync_delegate.py --check
```

</details>

## License

[MIT](LICENSE)
