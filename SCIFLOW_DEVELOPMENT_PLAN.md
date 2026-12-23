# SciFlow — 极速 8 小时审核候选版（30 小时硬截止）实施计划与 Agent Prompt

适用场景：WHALES Lab 第一轮面试 Coding / Design Test；以通用科研分析 Agent Harness 同时实现两个项目，突出可追溯执行、真实代码运行、动态可视化与迭代改进。

## 0. 使用方式

把本文件和配套 AGENTS.md 放到新项目根目录。如果已有仓库，先审查现有规则和未提交改动，不覆盖原文件。将原始 Coding_Design_Test PDF 放到 Coding Agent 可读路径，或将其要求逐字转述。将下面“启动 Prompt”发送给 Codex、Claude Code 或其他具备终端、文件和 Git 能力的 Coding Agent；其余阶段 Prompt 可由 Agent 依次执行，也可以逐个手动发送。

两份文档是开发指令，不代表项目已实现。运行实际 LLM 需要用户提供合适的 API / 已授权的 coding harness；使用本地 .env 或环境变量，禁止泄露 API Key。远程仓库、推送与外部消息通知均取决于用户授权及 Agent 的实际能力。

### 启动 Prompt（复制整段）

```text
你是 SciFlow 项目的 Lead Research Engineer 和 Autonomous Coding Agent。目标是尽可能快完成可运行、可复现、可供我亲自审核的科研系统：积极争取约 2.5 小时内第一个真实端到端最短链路、约 5.25 小时内 Project 1 审核快照、约 8 小时内双项目审核候选版。30 小时为连续墙钟硬截止，不是开发时长目标；上述 8 小时是激进目标而非保证。不得把 30 小时解释为跨多日累计的有效工作时间。启动时记录实际 T0、UTC 时间及绝对截止时间；如用户已提供更早的截止时间，以该时间为准。每次恢复执行读取原始截止时间，绝不重置倒计时。

首先读取本目录 AGENTS.md 与 SCIFLOW_DEVELOPMENT_PLAN.md，检查原始测试 PDF（如果可访问），审查当前仓库、已有代码、未提交文件、工具和环境、实际 LLM API 配置（只检查是否存在，不显示值）、数据可用性。若发现计划与 PDF 冲突，以 PDF 明文要求及用户指示为准，并记录偏差。

采用验收驱动的极速模式，严格依照第 2 节的优先级执行 P00–P10；阶段表中的短时间是目标预算，不是等待时段；一旦实际通过验收，立即汇报、提交、继续。阶段通知报告 elapsed / remaining / deadline / next cutoff。目标 H+8h 产出审核候选版，不为追赶时间假造任何证据。H+24h 冻结新增功能，确保 H+26–30h 专用交付缓冲。Project 1 必须使用真实的、多角色 LLM Agent Harness，动态理解用户问题、规划、查询真实公开数据、生成和执行分析/可视化代码、显示交互图、接受追问，并进行通用校验与修订；三个必做图表只是示例，禁止为它们写专用固定流程、专用提示模板或硬编码分支。Project 2 复用同一 harness，使用 SciSciNet/OpenAlex 的真实数据，对指定 Nature 论文进行可复现的独立子集复现，并生成带证据的报告。设计图选择 Option A，每个实际尝试的项目各一张。

每个阶段开始前先通知我；每个可独立验收的子任务完成或失败后也即时发送一条简短提醒，附实际证据路径；所有重要执行、工具调用、生成代码、数据输入输出、错误、重试、结果、测试、技术决策和依赖关系都要记录有时间戳、唯一 run/event/artifact ID 的脱敏日志。每个阶段做完必须真实测试、保存证据、更新进度文档、审查 git diff、提交独立 Git commit，并把 verified commit hash、通过/失败的测试、产物路径、限制和下一步即时发给我。阶段失败必须标为 PARTIAL/FAIL/BLOCKED；禁止虚构测试、日志、结果、commit 或通知。实际无法发即时消息时，写入进度文档并在可用交互中报告，不得声称已推送消息。

Git 默认用专用开发分支进行本地提交。不擅自覆盖用户代码、公开仓库或推送；若我批准了指定远程仓库与分支，则逐阶段真实 push 并验证。不要在 Git 中记录 API Key、未脱敏日志、下载数据全集或大型视频；采用小型证据摘要、哈希、可复现脚本及忽略的本地运行日志。

默认采用并行人工审核模式：每阶段测试与提交后立即将可审查的 commit、变更 diff、复现命令、实际 run ID、失败项和证据发给我，标注 HUMAN_REVIEW_PENDING，随后继续已授权、互不冲突的工作；不得将 Agent 自检冒充我的审核批准。R0/R1/R2/R3 生成固定 Git 审核快照与审核包。我可以随时发 HOLD 暂停、REVIEW Rn 或指定修改项；发现我要求修改，应记录 REV-xxx、修复、重新测试并提交结果。最终版本必须由我审核确认后才能进行需要批准的远程发布或提交。只有出现核心凭据缺失、需用户决定、付费/大数据操作或不可逆操作时暂停相应步骤。若我明确指定 checkpoint approval mode，阶段完成后等我批准。优先级是：真实端到端 Project 1 > 动态通用性和异常恢复证据 > Project 2 部分真实复现 > UI/额外功能。不可为赶进度伪造事实。

现在执行 P00。先向我报告实际环境检查结果、预计阶段安排、本地 Git 分支与日志路径；随后按里程碑推进，不要只复述计划或停留在伪代码。
```

## 1. 题目解析与交付口径

原题允许在截止时间前完成尽可能多的任务，诚实说明未完成内容、实现状态和关键技术决策。本次以用户确认的剩余 30 小时绝对截止时间为准。每个尝试的 Coding Project 提供 GitHub repo（前后端分开亦可）、源码、安装方法、依赖、README、长度不超过 5 分钟的 demo；邮件提供仓库/视频/Design Test 链接。

- P1 T1：LLM multi-agent + harness；数据理解、预处理、分析/执行、可视化、交付；协调工具、环境、中间产物、异常处理与重试/修订。
- P1 T2：自然语言问题 -> 交互式可视化 -> 用户追问/修改。
- P1 T3：统计图、算法驱动的 node-link 图、复杂高级网络布局（如 hierarchical edge bundling）。这三类必须作为真实示例展示，但禁止案例专用硬编码提示、工作流和可视化逻辑；要求动态选择或发现算法与库、生成执行代码并迭代。
- P2 T1：利用 LLM Agent 复现指定论文的主要发现、分析和图，交付 PDF 或 Word、代码、数据中间产物及复现说明。
- Design Option A（推荐）：每个尝试项目各一张论文风格的系统/算法/工作流图；提供 PDF/PNG/JPG 等链接。
- 数据：SciSciNet 或 OpenAlex；允许文档明确的小型子集。不可编造真实实验数据。
- 原始论文：https://www.nature.com/articles/s41586-019-0941-9
- 公开数据：https://github.com/kellogg-cssi/SciSciNet 与 https://openalex.org/
- 参考验证：SciSciNet 数据论文 https://pmc.ncbi.nlm.nih.gov/articles/PMC10235093/ （Fig. 7(a)(b) 已验证相似关系）。可作为独立对照，不应复制其现成结果冒充本项目 Agent 复现。

## 2. 极速实现与人工审核计划

**目标：尽早提供可运行且可核查的双项目审核候选版，目标 H+8h，而不是用满 30h。** 工程预计受数据获取、LLM API、隔离执行与失败重试影响。快速时间表是目标估计，不是实际执行结果或承诺。30h 包括所有等待、重试、人工审核、休息、录屏、上传和提交。每完成一个阶段立即开始下一阶段；不得为了等待表格中的时间点浪费时间。即使极快完成，也不降低真实数据、实际测试、动态代码、日志与 Git 要求。

启动 P00 时记录：
- T0：实际开始时间（ISO 8601 UTC，同时可显示本地时区）。
- deadline：T0 + 30h；若用户已给出更早的绝对截止时刻，则使用更早者。
- elapsed_hours / remaining_hours：每次阶段开始、子任务完成、阶段完成、阻塞和恢复时更新。
- stage_target：短时间目标；如已落后，以真实证据发布已完成部分并优先排查阻塞；绝不重置 T0。

### 极速 MVP 阶段预算（全部是目标上限/估计，完成即继续）

| Stage | 子目标 | 目标累计时间 | 目标预算 | 优先级 | 验收边界 |
|---|---|---:|---:|---|---|
| P00 | 环境/Git/日志 | H+0:15 | 15m | P0 | 基线、截止时间、key/容器/数据可用性检查 |
| P01 | 小型真实数据与查询 | H+0:45 | 30m | P0 | 可重建真实数据、P2 数据可行性、R0 |
| P02 | 最小动态多 Agent Harness | H+2:00 | 75m | P0 | 实际 LLM、动态计划、受限工具、产物与日志 |
| P03 | 简洁 API 与会话 | H+2:30 | 30m | P0 | 一条真实最短链路、R1 |
| P04 | 最小 Web UI 与统计图 | H+3:15 | 45m | P0 | 浏览器真实运行、交互与证据可见 |
| P05 | Force graph 与 HEB | H+4:15 | 60m | P0 | 两类真实动态生成布局与互动 |
| P06 | 追问、第四种未预设图 | H+4:45 | 30m | P0 | lineage、held-out 真实尝试 |
| P07 | 失败修复、溯源、回放 | H+5:15 | 30m | P0 | 失败/修订证据、P1 审核快照 R2 |
| P08 | Nature 论文快速基础复现 | H+6:45 | 90m | P1 | 真实图/表/报告，明确指标与样本差异 |
| P09 | 两张图、README、限制 | H+7:15 | 30m | P0 | 设计文件、文档、测试矩阵 |
| P10 | 验证、演示资料、候选打包 | H+8:00 | 45m | P0 | 双项目审核候选 R3，清晰视频/仓库状态 |

如果初步候选版在 8 小时内未完成，立即通知实际缺口；继续优先最短真实链路与关键必做项。可使用 H+8–12 解决阻塞，但必须尽早交付当前可核查成果。H+8 不是要求等待的时点，更不是强行宣称完成的时限。

### 快速实现原则（避免过度工程）
- 一套 Python 仓库和一个共享 core；最小 typed Python 状态机+动态计划，不搭微服务、消息队列或向量库。优先复用现有可用依赖，不为框架迁移浪费时间。
- 单一 FastAPI 进程提供端点与静态页面。已有 React/TS scaffold 且能快速复用则用；否则最简 HTML/JS/CSS 与通用 sandboxed iframe/声明式 spec 即可。无需复杂路由、状态库、登录、独立构建或部署；静态页面仍须真实交互。
- 真实小数据集、DuckDB/CSV/Parquet；依据现有权限选择最快合法数据入口；图可用筛选后的可管理节点数。先用最小真实查询做 vertical slice，之后验证复杂布局。不可静默换 synthetic 冒充真实数据。
- 共享提供者、一套通用工具 catalog、结构化 runtime trace、artifact manifests，复用给 P2 CLI。避免重复实现后端、数据层、Agent。
- 不为项目时间表特制图表逻辑；三个展示问题只是测试。必须实际 LLM 调用并生成/执行，而非固定工作流。仍需隔离不可信代码，不能因为赶时间绕过沙箱。
- P2 先真实使用 SciSciNet 的预计算指标并进行独立统计/绘图；独立 D-index 重算和分层回归作为增强项。若真实数据阻塞，早报告，先完善 P1。设计图用简洁纸面风格、可编辑源、真实模块。
- 所有步骤最小化实现不代表跳过测试；每阶段执行针对性测试、关键链路测试，保存实际证据。最终候选需进行 clean-start smoke test。

### 人工审核优先：固定快照 + 非阻塞审核

默认不是等待用户批准每个细节（这样拖慢开发），而是在每个子任务/阶段通知后允许用户并行审核。 4 个集中审核点均在实际完成对应阶段后立即触发，不需等到目标时间：
- R0（P01，目标 45m）：真实数据来源/字段/样本量、可用 LLM/沙箱、架构方案、P2 可行性、初始 commit。
- R1（P03，目标 2h30m）：真实一次端到端 run；plan/tool/output/evaluation trace、实际运行指令/测试和 diff、核心风险。
- R2（P07，目标 5h15m）：Project 1 完整审核快照；浏览器 URL（实际可访问才提供）、三类/额外图实际结果、交互、生成源码、trace、真实测试通过/失败清单及当前限制。
- R3（P10，目标 8h）：双项目候选；P2 报告与实际数据结果、设计图、README、clean-start result、视频/链接准备状态、未完成项。

每次阶段通知包括 stage commit hash、git show/diff 命令、实际 tests/exit status、run_id 与证据路径、用户可复现命令。维护 docs/REVIEW.md，把每次用户审核与开发自检分开；每个 Rn 记录固定 Git hash、review scope、复现步骤、证据、已知局限和 HUMAN_REVIEW_PENDING/APPROVED/CHANGES_REQUESTED。将用户反馈编号 REV-001…，按用户真实指令记录，修复后新 commit、针对性复测，报告新旧 hash 与证据。仅用户能将人工审核标记 APPROVED。Agent 的测试 PASS 不意味着用户审核通过。不要重写已提交快照或把临时分支提交谎称已发布。

默认可继续已授权的独立开发，若用户发 HOLD 或指定阶段批准，则暂停相关阶段；遇到数据/凭证/远程等必需授权立即报告。最终提交/对外发布必须经过用户实际明确批准；不因截止逼近而代替用户审核或自动发送邮件。

### 保留用户审核与交付时间

- H+0–8：目标快速候选；实际完成即通知。若延误，在 H+8 报告 blocker、当前可运行快照与最短修复路线。
- H+8–12：必要补缺或稳定候选；若已经通过，全部时间留给用户审核。
- H+12–24：主要人工审核、可审查的针对性修订、真实结果核验、独立部署、录屏准备。用户无需等到 H+12 才审核；越早越好。拒绝无关新增功能。
- H+24：最终功能冻结，专注复测、文档与交付材料。
- H+26–30：保护性提交缓冲，只做关键修复、人工确认、录屏/上传、链接验证。H+30 硬截止，提供真实最后状态并明确失败/未执行项；不自行延长或未经确认提交。

若时间不足，裁剪复杂界面、额外统计与自动化，随后裁剪 P2 深度而非虚构结论；尽可能保留 P1 真实端到端、动态三类可视化、日志/溯源、用户可复现证据、每个尝试项目图、真实 demo 与文档。不为可选功能牺牲 4 小时缓冲。

## 3. 工程架构（建议，不是固定查询流程）

内部开发使用一个统一 repo，避免重复核心代码。最终按题目要求拆分成两个独立可运行仓库链接（可用共享 package / pinned source、或明确 vendored shared-core；先取得远程授权）。可在准备阶段先保留单仓库两个目录，最终独立验证各自 README 和依赖，不要仅提交两个不独立的空壳。

```text
sciflow/
  AGENTS.md
  SCIFLOW_DEVELOPMENT_PLAN.md
  README.md
  .env.example
  .gitignore
  pyproject.toml
  core/
    agent/             # role adapters, model provider
    harness/           # generic planner, dynamic dispatcher, run state, budgets
    tools/             # dataset/query, isolated execution, inspect, artifact store
    evaluation/        # general deterministic validators + evaluator agent
    observability/     # events, manifests, redaction, trace, replay
  projects/
    explorer/
      backend/         # FastAPI, session/run/artifact API
      frontend/        # minimal static web OR React/TS; generic artifact renderer
    reproduction/
      prompts/         # input paper and research question, not hardcoded results
      cli/             # uses shared harness
  datasets/
    README.md
    scripts/           # fetch/sample/validate scripts
    fixtures/          # tiny clearly labeled synthetic unit fixtures
  tests/
    unit/
    integration/
    real_runs/
  docs/
    PROGRESS.md
    REVIEW.md          # human review checkpoints and corrections
    DECISIONS.md
    TEST_MATRIX.md
    DATA_PROVENANCE.md
    PAPER_REPRODUCTION.md
    design/
    demo/
  artifacts/evidence/  # small sanitized shareable manifests/summaries
  .sciflow/runtime/    # ignored real run artifacts, structured logs, giant raw files
```

Suggested stack: Python + typed state/Pydantic; custom compact dynamic harness or LangGraph for generic transitions; FastAPI/SSE or polling; minimal static HTML/JS/CSS (React/TypeScript if scaffold already available); DuckDB/Parquet; Pandas/NetworkX; Plotly/Vega-Lite/ECharts/D3 as a bounded library catalog accessible to the agent. Use the simplest reliable stack selected after environment check. Avoid unnecessary vector search, Kubernetes, distributed queues and agents pretending to be separate via one fixed prompt.

### 3.1 Agent role contract

Separate role-specific LLM calls (same model allowed, alternate provider adapter optional). Generic prompts only, no prewired chart cases. Planning agent chooses steps and dependencies according to question; scheduler checks DAG, capabilities, budgets, missing inputs, failed steps. Roles suggested:

- Planner: goal, data requirements, candidate methods, constraints, validation goals; outputs structured plan.
- Data Agent: understands schema and source, chooses filtering, builds datasets, documents missingness/provenance; no making up missing edges.
- Analysis Agent: decides statistical/network computation, generates code; records method, assumptions and output artifacts.
- Visualization Agent: interprets requested analytical representation, inspects output schema and library catalog; chooses/designs algorithm and generates code + generic renderer artifact.
- Evaluator Agent: checks intent/method/data consistency, evaluates readability and numerical correctness; combines deterministic check results with concise revisions.
- Reporter Agent: summarizes evidence in user-friendly language and produces report/figure link. May combine this role with Planner in MVP to limit API cost.

Runtime not LLM-only: tool execution, schema validation, hashes, logs, timeout, resource budgets and retry policy implemented in deterministic harness. The planner may select fewer roles, repeat a step, perform independent verification, or issue revised steps. A fixed controller lifecycle (plan -> schedule -> observe -> validate -> revision/finish) is fine; a chart-specific scripted workflow is not.

Suggested structured contracts (adapt as needed):
- TaskRequest: session_id, request, dataset scope, parent_run_id, optional prior artifact refs.
- Plan: goal, steps[{step_id, capability, instructions, depends_on, expected_artifact_types, validation}], constraints, budget.
- TaskState: run_id, session_id, plan version, completed steps, attempts, error summaries, artifact refs, expense/time budgets, status.
- ToolResult: status, exit_code, duration, artifact refs, diagnostic summary.
- EvaluationResult: pass/fail per criterion, evidence refs, revision instructions, uncertainty.
- VisualizationArtifact: schema_version, run_id, artifact_id, title, media_type, entrypoint/path, data_artifact_ids, code_artifact_id, engine, required interactions, provenance, content_hash.
- Record exact prompt template version, model identifier and output usage metadata when supported. Do not log private chain of thought; log observable action/decision summaries.

### 3.2 Generic tools

Provide discoverable capabilities, schemas and bounded help docs. At minimum: list/inspect dataset schema; run validated read-only SQL; execute generated Python in isolated environment; inspect artifact; list allowed visualization libraries/algorithm docs; generate/validate/publish visualization artifact; read relevant PDF/paper method or structured research notes. A generic visualization protocol might accept self-contained HTML/JS in sandboxed iframe or a declarative graphics specification. The renderer must handle arbitrary valid compatible generated artifacts, not inspect the user question to pick a built-in chart. For complex D3 code use a versioned local library catalog rather than uncontrolled online dependencies. Backend-generated visual artifacts should not execute in main origin. Implement hashes, safe paths, content-type check and restricted code execution.

### 3.3 Example API (names may change)

POST /sessions
POST /sessions/{id}/runs         # request + optional parent/artifact refs -> run_id
GET /runs/{run_id}               # state, evaluated result, artifact refs
GET /runs/{run_id}/events        # SSE or polling event stream
GET /runs/{run_id}/artifacts     # manifest
GET /artifacts/{artifact_id}     # authorized artifact resolution, never raw arbitrary paths
POST /runs/{run_id}/cancel      # optional, if user requested
GET /health

Web UI: conversational pane, selected dataset/filters, execution event pane, visualization pane, explanation/evidence and follow-up. Show actual executed steps, not invented progress; chart rendering errors become evaluated error events and revision input. A minimal working UI outranks polished decoration.

### 3.4 Dataset scope and integrity

For P1 prefer a compact real institutional subset (e.g. ECNU) with publications, year, authorships, fields/affiliations, references or citation links. Record exact filters, retrieval date, dataset version, counts, source URLs, missingness, IDs, deterministic seed. Create a local SQLite/DuckDB/parquet view for stable runs. Keep graph size manageable (e.g. 50–200 visible nodes after documented filtering); preserve real edge provenance. Coauthor edges derived from publications, citation edges distinguished and directed when appropriate. HEB requires meaningful real hierarchy (e.g. institution -> field -> author or field -> author where mapping documented); handle multiple membership with explicit primary assignment or separate nodes. Do not substitute fabricated hierarchical labels.

For P2 prefer SciSciNet documented precomputed disruption scores + team size + publication year/field + citation count. Do not download full multi-GB tables blindly; first verify available subset/query access, necessary credentials, field names, license and sample viability. Note that the citation network induced by a university-only sample is not suitable for calculating global CD/Disruption Index; forward and backward citation neighborhoods must be appropriately complete, including external citing works. If precomputed metric only available, call it secondary analysis of precomputed metrics and document definition/window. If same dataset as original unavailable, label partial independent replication. If data cannot be accessed, mark blocked, show methodology code on synthetic fixtures separately, and do not report fake empirical findings.

## 4. Provenance, logs and Git evidence

AGENTS.md is mandatory. Additional example of a real runtime event schema (illustration only, not actual run):

```json
{"schema_version":"1.0","event_id":"<uuid>","run_id":"<uuid>","session_id":"<uuid>","stage_id":"P05","timestamp_utc":"<ISO-8601>","event_type":"tool.execution_finished","actor":"visualization_agent","action":"execute_generated_visualization","status":"PASS","attempt":1,"duration_ms":null,"input_artifact_ids":["<data_id>","<code_id>"],"output_artifact_ids":["<viz_id>"],"error":null,"metadata":{"tool":"isolated_runner","exit_code":0,"environment":"<verified runtime>"}}
```

This placeholder is a schema illustration, never paste it into evidence as an actual run. Logs should have stable schemas, redact credentials, link artifact metadata and preserve failure attempts. Build ledger records start/finish, actual sanitized commands, tests, decisions and commit events. Runtime trace records LLM call start/end, tool action start/end, artifact generation, evaluation/revision, error and task finish. For each final visualization:
user request -> run ID -> plan version -> data source + filter -> data SHA -> generated analysis code SHA -> intermediate analysis result -> generated viz code/spec -> rendered artifact -> evaluator decision -> UI render evidence. For report: claim -> computation -> data + script + log -> figure ID.

Commit small representative evidence and summaries, not raw logs/datasets/secret-bearing content. Use git as source of truth for code history:
```bash
git status --short
git diff --check
git diff --stat
# Run stage tests; update docs and explicit evidence paths
git add <explicit relevant files>
git diff --cached --stat
git commit -m "feat(P02): implement generic dynamic harness"
git rev-parse HEAD
git show --stat --oneline HEAD
git log --graph --decorate --oneline -n 20
```
Commands are examples. Never run literal angle-bracket placeholders. Record actual executed commands, results and generated hash. Only create milestone tags for passed gates. Push only if explicitly authorized, report remote status. To watch local changes while Agent works, separate terminal periodically runs git log --oneline -n 15 and git status --short. No history rewriting.

Progress entry format:
```markdown
## Pxx — <stage> — PASS/PARTIAL/FAIL/BLOCKED
- Started / finished (UTC):
- Deadline / elapsed / remaining / next cutoff:
- Goal:
- Actual changes:
- Acceptance criteria: [x]/[ ]
- Tests executed: <command> -> <exit code, pass/fail, evidence>
- Run / artifact / evidence paths:
- Known limitations:
- Next step:
```
Commit hash is reported after commit in local post-commit ledger and notification; no self-referential hash inside commit.

## 5. 每个阶段的独立实施 Prompt（严格遵守第 2 节倒计时硬闸门）

可单独复制以下 Prompt，均默认继承 AGENTS.md 的启动、日志、验证、Git、通知约定。每阶段先读前置证据，不能跳过前置失败而声称完成。若恢复任务，按 docs/PROGRESS.md 和 Git 实际情况重新确定阶段。

### P00 — Repository, audit baseline and environment

```text
执行 P00。首先阅读原始任务（如可访问）、AGENTS.md、计划，检查现有仓库/未提交更改、Git 身份/分支、Python/Node、可用 LLM provider、网络、数据访问、容器沙箱能力，不显示秘密值。不修改用户原有内容。若新仓库，初始化 Git 和专用分支；若有既有仓库，从安全分支开始，不重置。

搭建最小工程骨架、README、.gitignore、.env.example、配置加载、docs/PROGRESS.md、REVIEW.md、DECISIONS.md、TEST_MATRIX.md、DATA_PROVENANCE.md、PAPER_REPRODUCTION.md。实现结构化日志/JSONL writer 与 artifact SHA256 manifest 最小代码，先写工程阶段事件；验证日志包含 run_id/event_id/UTC/actions/status、去除模拟 secret、append-only、artifact hash 校验和路径限制。生成测试而非仅写占位文件。明确真实 API 配置是否缺失、是否有容器隔离、数据访问风险、阶段预算。若缺核心凭证询问我，但可推进非依赖工作。

Gate P00: 环境实际检查、日志 smoke test 和 secret redaction 测试、git status 与基线提交；docs 明确真实状态，同时持久化 T0、绝对 deadline、分阶段 cutoff、剩余时间。提交 chore(P00): bootstrap repo and audit contract，并发完成/阻塞通知。
```

### P01 — Genuine scientific data acquisition

```text
执行 P01。先探测公开 SciSciNet/OpenAlex 可访问方式；依据实际 schema 选用一个小型真实 P1 子集和适合 P2 的独立分析子集。不要盲目全量下载，不编造论文、作者、引用/层级关系。优先验证 P2 是否能取得论文级 team size、disruption score、年份、学科、引用量；记录数据粒度和时间窗。没有预计算值时查验能否获取完整引用邻域并明确成本；不可用就报告 blocker，不计算错误的诱导子图指标。

编写可重复 fetch/sample/validate scripts；记录数据版本、URL、query、时间戳、样本种子、license、SHA、schema、行数、缺失数据、过滤范围、可能的数据偏差。将真实数据存到本地 ignored 目录并暴露稳定查询接口（DuckDB/Parquet 或等价）。为 P1 验证统计、coauthorship 或 citation graph、真实 hierarchy 数据是否可用；生成数据质量报告与小型脱敏 manifest。单元测试可用 synthetic fixture 但标注来源。禁止把 synthetic 用作真实 demo。

Gate P01: 执行真实 fetch/query（如果网络不可用必须 PARTIAL/BLOCKED），实际验证 rows>0、ID/引用边关系、字段类型、非空条件、样本可重建、hierarchy 来源，以及 P2 所需数据状态。输出 data_manifest、schema、quality report。提交 feat(P01): add reproducible scientific data pipeline。通知我数据范围、样本量、实际可复现的结果和限制。
```

### P02 — Generalizable multi-agent harness

```text
执行 P02。实现实际 LLM 调用的通用 provider abstraction 与 role agents，至少 Planner/Data/Analysis/Visualization/Evaluation 具备独立角色职责、结构化输入输出与工具调用；reporting 可以合并。通过动态计划 DAG / capability scheduling 来编排，不强制每次进入固定分析/图表流程。计划步骤由 LLM 依据用户任务生成，校验依赖、允许工具、预算；失败后根据诊断修订计划或代码；最多两次默认自动修订，可配置超时/资源/调用上限。构建 artifact store、Event trace、safe path、hash、versioning、redaction 与状态持久化。

实现工具：schema inspect、只读数据查询、隔离代码执行、library/algorithm catalog、artifact inspect、generic visualization publication。容器/沙箱默认无网络、不继承 secrets、受限资源和文件权限；无合适隔离时禁用不可信生成代码执行，并清晰记录限制，不在宿主机静默执行。LLM 生成的工具参数与代码不可信。用实际执行错误驱动恢复，不用伪造 successful output。

构建至少一个真实自然语言分析任务，真实 LLM 可用时动态生成计划、真实 tool call、真实计算产物和 evaluator 证据；另用 mock provider 进行确定性单元测试（单独标注）。确保三类必需案例不存在按关键词/图表类型硬编码的流程。
Gate P02: plan schema/invalid dependency/timeout/budget/tool failure/manifest/redaction/test；真实 LLM smoke run ID 或 BLOCKED；可检查实际不同任务生成的不同步骤。提交 feat(P02): implement generic agent harness and tool runner 并通知。
```

### P03 — API and persisted sessions

```text
执行 P03。在通用 harness 上构建最小 Web backend，提供 session/run、状态、事件 SSE 或轮询、artifact manifest、受控 artifact serve、health 等 API。用户问题持久化为 request artifact；run/session/parent reference 清晰。API 通过 harness 运行真实 Agent，不另写固定业务路径。处理非法请求、失败状态、长任务、超时、并发会话隔离；如需要取消功能可先最小实现。

实现 deterministic validators：数据筛选行数核查、聚合独立复算、图数据 schema、文件存在/hash、响应结果与请求约束一致性。Evaluator Agent 使用结果与证据输出 pass/revise/uncertain，不只抽象评分。记录 API 事件、tool/action 流、错误及产物。
Gate P03: 在真实后端启动进程，用真实请求执行至少一个公开数据分析；检查 health、run status、event ordering、artifact serve、错误状态与路径穿越拒绝。保存 curl/API 测试摘要、run_id、manifest。提交 feat(P03): expose traceable scientific run API 并通知。
```

### P04 — Interactive explorer and statistical chart

```text
执行 P04。优先以 FastAPI static pages + 简洁 HTML/JS/CSS 实现前端并连接后端；若已有可靠 React/TS scaffold，可直接复用且不额外搭复杂工程。界面包含自然语言提问、运行状态/真实 agent trace、交互式可视化、数据和方法摘要、可追踪 artifact/source、错误和重试提示。通用 renderer 支持验证过的 visualization artifact（隔离 iframe HTML/JS 或可扩展 declarative spec），不根据 user query 做固定图表选择。避免在主应用 origin eval 代码；禁外链任意执行，确保图表可交互。

用真实用户问题验收： "Show annual publication counts for East China Normal University from 2015 to 2022 and let me inspect the count for each year." 实际数据如范围不足，以真实覆盖范围为准并明确告知。不写此问句的专用代码；由 Agent 自行理解、筛选、计算、选择统计图并生成代码/规范。用独立查询复核图表数字。至少 hover/tooltips 与过滤/选择之一；用户看到真实状态和数据出处。
Gate P04: 从浏览器提交真实 LLM 查询并看到实际图，记录 run_id、chart manifest、真实数值校验、浏览器截图/录屏、交互测试、错误态；不把模拟截图当证据。提交 feat(P04): render dynamic interactive statistical analysis 并通知。
```

### P05 — Standard network and advanced algorithmic layout

```text
执行 P05。扩展通用 algorithm/library catalog 和 render/validation capabilities，而不是加入 force 或 HEB 的一对一业务流程。用两条真实的自然语言请求验证：
A. "Show the co-authorship network for this dataset, arrange authors using a force-directed algorithm, encode research fields and let me click authors."
B. "Reduce visual edge clutter by organizing the same collaboration relationships into a hierarchical edge-bundled view. Explain the hierarchy and compare with the ordinary graph."
Agent 从现有数据/层级来源、库文档与分析需求动态自主生成计算和 visualization code。B 中层级必须真实且有来源；同一可比较节点/边集合，注明采样或筛选；算法实际运行，如 cluster/hierarchy plus bundled paths（等价可接受）。避免把普通圆形曲线冒充层次边捆绑。提供 zoom/hover/select 或高亮，至少一种有效互动。对 node/edge IDs、edges endpoints、层级祖先、layout 坐标与可视化结果执行校验。比较相同图结构下布局表现（节点/边数、视觉可读性或可解释的测量，未测量不得声称改善比例）。
Gate P05: 两个真实运行 ID、生成代码、真实数据/图 artifacts、浏览器截图、交互测试和算法/结构证据；代码审查确认未针对这两条示例新增特定业务分支或手写最终图。如一次失败，用通用 revision 恢复并记录。提交 feat(P05): validate generated network and advanced layouts 并通知。
```

### P06 — Follow-up and held-out generalizability

```text
执行 P06。实现同一 session 下多轮自然语言追问，复用数据/analysis/visualization artifacts 的版本化引用而非假装记忆。Planner 根据新问题判断是否需重新查询/重算/仅修改可视化，生成新 run 并记录 parent_run_id；保留之前版本与 hashes。

用实际用户追问 "Keep the same network, restrict it to the three most active research fields and highlight collaborations between different fields." 校验数据和图真正改变，或者在数据不足时诚实报告。再选择一个未预设的第 4 类可视化任务，例如 topic-by-year heatmap、跨领域 Sankey 或 community summary；冻结当前源码/通用 catalog 版本后运行。不要为该请求修改业务分支、写固定图表代码或专用 prompt 后再宣称 zero-shot。若 Agent 不能完成，记录真实失败或只通过通用能力改进，并重新使用另一个未见问题进行验证。至少测试一个非对应三种输出的自然语言问题。
Gate P06: session lineage、parent/artifact refs、实际用户 follow-up、展示至少一个新类型尝试与真实结果、源代码搜索/审查及 Git diff 证据；如未成功必须 PARTIAL。提交 feat(P06): support follow-up and held-out generalization 并通知。
```

### P07 — Reliability, trace replay and evidence

```text
执行 P07。把用户最相关的可靠性优势变成轻量、可观察、通用的 harness feature：检测执行失败/无效工具调用/超预算；记录简短 progress signals（产物新增、步骤完成），在不确定时不宣称语义进展；使用通用 validator 触发修订。不可把监控替代主要分析需求。加入受控测试错误（如生成代码引用不存在字段或非法 artifact），让正常 revision mechanism 接收诊断、生成修改、验证并保留失败与成功两个 attempt。区分测试注入和自然失败，不编造攻击或模型错误。

实现 evidence export/replay：由展示 figure ID 找到代码、数据和计划哈希及运行 trace；replay 使用真实保存产物进行渲染/核查，不声称重新运行 LLM。实现日志 JSON schema 校验、redaction、artifact path validation、execution timeout/资源预算、fail-closed sandbox、retry exhaustion；拒绝明显不可信输入和外部任意脚本。运行单元/集成/真实数据/真实 LLM checklist；如未能运行某项明确 NOT_RUN。
Gate P07: 实际错误 -> retry -> checked output 或诚实 FAIL 的完整事件序列；run replay/hash 一致；安全/失败边界与测试矩阵。整套 P1 核心真实 demo 可重复运行。提交 test(P07): audit trace recovery and provenance 并通知。
```

### P08 — Project 2, scientific reproduction with the shared harness

```text
执行 P08。读取并引用原论文 "Large teams develop and small teams disrupt science and technology" (Nature 2019, https://www.nature.com/articles/s41586-019-0941-9)，明确主要发现、原数据/指标/统计聚合/时间窗和所选 figure 的真实方法；如果无法访问全文，基于可核实的公开版本，标注未核实部分。把研究问题和论文内容/方法作为 Agent 输入，复用 P02 core，不把最终数字、预期方向或现成图作为生成代码的固定答案。允许用户提供论文的方法定义，动态制定数据计划、生成并执行分析、生成图、评价和报告。

最小复现：使用真实 SciSciNet 论文级预计算 disruption score、team size、citation count（并明确指标时间窗口和样本不同），按实际原图定义尽可能对应地分析 team size vs disruption、team size vs citation impact，展示样本量、统计摘要、必要的不确定性。若有年份、学科，补充分层/回归敏感性检查；样本量小则合并/报告限制。不能因不符合论文方向删掉数据或调整结论。引用作品要真实，避免重用现成分析图作为本项目结果。

如数据允许，在小批 focal papers 上使用充分的前向/后向引用邻域独立计算 D=(Ni-Nj)/(Ni+Nj+Nk)，Ni 是仅引用 focal 的后续作品，Nj 是同时引用 focal 及其至少一条参考文献的作品，Nk 是不引用 focal 但引用其至少一条参考文献的后续作品；作品必须去重、共同观察窗、明确缺失和分母为零处理。用手算玩具测试验证分类（仅单元测试），再对真实充分覆盖样本尝试与预计算指标核查；无法有效覆盖就不报告错误 D 值。报告原指标与本实现差异，统计显著性/相关性不冒充因果结论，不把子集结果声称完整复现论文。

输出 report.pdf 或 report.docx，包含研究问题、来源及样本/筛选、方法/公式/假设、图/表/结果、与原文比较、局限、复现命令与附录证据（run id, script, artifact manifest）。生成脚本、分析中间数据和可复现命令，准备独立 Project 2 repo 的 pinned core。报告中的每个数据主张须能追溯到实际计算；没有数据时可交方法与真实 blocker 但不可交捏造发现。
Gate P08: shared harness 调用证据、real dataset provenance、actual scripts/result tables/figures、报告可打开、与独立复核核对；区分完整/部分/阻塞。提交 feat(P08): reproduce team-size findings through shared harness 并通知。
```

### P09 — Paper figures and professional documentation

```text
执行 P09。选择 Design Test Option A，对每个尝试项目一张独立的论文风格系统图。P1 图：用户请求、动态 Planner、多角色 Agents、Generic Harness/Tools/Artifacts、Evaluator 修订回路、通用交互式浏览器；同时体现 evidence trace。P2 图：论文/问题 -> 方法与数据计划 -> 真实数据 -> 动态执行 -> 独立验证/比较 -> 报告；共享 core 清楚。一切按已实现状态绘图，未完成的模块用虚线或明确 Planned 标记；不要宣传未实现能力。输出 PDF/PNG（最好保留可编辑源）。

将 README 写成面试官可以从 clean checkout 运行的说明：架构图、环境、依赖、获取数据、配置 LLM、启动前后端、demo query、真实样本、如何查日志和回放、实际测试、已知不足、可扩展性、远程/许可/数据说明。每个项目独立 README，核心模块复用和版本清楚。补全 docs/TEST_MATRIX.md 和 PROGRESS.md，核查链接、图表可读性，检查敏感文件。生成报告/图时检查实际打开/渲染。
Gate P09: 每个尝试 project 的图文件、设计源、README 中的 test/demo 指令和证据链接有效；真实功能与计划区分。提交 docs(P09): document architecture evidence and limits 并通知。
```

### P10 — Clean install, demo recordings and submission

```text
执行 P10。按两个项目 README 从干净 checkout 或新环境验证依赖安装、配置步骤、启动和测试；复用 core 应固定版本并各仓库可独立运行，不用未声明开发者路径。真实数据/真实 LLM 演示须独立于 mock. 检查 UI 视觉、关键交互、错误提示、浏览器控制台，确认 report、figure 打开，排查敏感信息和大文件。修复阻塞性问题；对完成的每项记录最终 test/evidence/run id，不隐瞒尚缺功能。

为每个尝试项目准备 <=5 分钟演示，最好有口述：P1 先说明架构，再从实际 query 运行统计图/普通网络/高级网络、展示 follow-up/held-out、trace/失败恢复；P2 从 paper question 到实际计划、运行代码、真实图表分析与报告局限。若有可用录屏能力，真实录制并验证视频可播放和长度；没有能力，提供逐秒演示脚本和明确待用户录制，不能假造录屏或上传链接。生成交付清单：Project 1 repo URL、Project 2 repo URL、两视频链接、Design files、report、限制。只有经过我明确批准、确认目标仓库和可见性后才创建/推送远程审稿 repo 或上传视频，不发送邮件。若无远程授权，仅准备本地独立 repo/材料和提交邮件草稿。

Gate P10: clean setup verification, final test matrix, git status、真实最新 commit hashes、design/report/video 实际状态及提交 checklist。提交 docs(P10): finalize verified interview deliverables，通知我实际完成情况、未完成项、每个 repo 分支/commit、最终路径与待我操作。未经验证不能说完全完成。
```

## 6. Final acceptance matrix

| ID | 要求 | 证据 | 判定 |
|---|---|---|---|
| A01 | 真实多角色 LLM dynamic plan | distinct LLM calls, plan versions, tool actions | actual run, not mock |
| A02 | 通用工具/生成代码运行/异常修订 | sandbox trace, generation, failure/retry | direct logs + tests |
| A03 | 真实数据选择与预处理 | source, filters, manifest, independent query | data provenance |
| A04 | 前端自然语言到互动统计图 | browser evidence + run logs + data check | actual result |
| A05 | 普通网络算法布局 | real graph + generated code + hover/click | actual output |
| A06 | 高级网络/层次边捆绑 | hierarchy/algorithm + generated code + comparison | same-data evidence |
| A07 | 多轮修改 | parent run and artifact lineage | actual different output |
| A08 | 通用性、第四类问题 | frozen source/catalog version and held-out run | no case logic |
| A09 | 可靠性与追溯 | failure/revision, manifests, replay, redaction | actual trace |
| A10 | P2 真实数据复现 | methodology, actual output, comparison, limitations | partial OK when clear |
| A11 | Design Option A | each attempted project's valid figure | verified files |
| A12 | 脚本、依赖、README | clean checkout and setup | tested instructions |
| A13 | 每项目 <=5min demo | playable actual recording/verified link | actual availability |
| A14 | Git 及阶段通知 | coherent commits, stage log, exact hashes, notifications | audit proof |
| A15 | 交付链接及验收 | real repo/report/figure/video links | authorized, verified |

## 7. 演示故事线（建议，不应硬编码为 Agent 逻辑）

P1 4:00–4:45:
- 0:00–0:30：研究痛点与系统架构；
- 0:30–1:20：真实统计任务与 hover/filter；
- 1:20–2:15：真实数据合作网络及互动；
- 2:15–3:00：同样节点边集合的高级布局与层级说明；
- 3:00–3:45：真实追问与未预设分析任务；
- 3:45–4:45：执行日志、生成代码、artifact lineage、错误修复、局限。

P2 3:30–4:30:
- 0:00–0:35：研究问题、数据与原论文；
- 0:35–1:30：Agent 动态计划和脚本执行；
- 1:30–2:50：真实复现图与样本限制；
- 2:50–3:40：证据追溯和输出报告；
- 3:40–4:30：与 P1 复用核心、未完成项。
录制实际成功任务，若过程较长可展示真实保存 trace/replay 并声明是回放，不能假装实时生成。

## 8. Suggested reviewer-facing claims and guardrails

推荐强调：
1. Generalizable scientific agent harness：按用户请求动态选择算法、工具和代码，不局限固定图。
2. Artifact-driven reproducibility：每个分析输出可关联真实输入、代码、生成结果和检查过程。
3. Self-refining execution：可验证失败并触发有限的修订机制，提高科研执行可靠性。

不宜声称：任意任务均支持、任意代码安全、论文已精确复现、所有图都能零样本成功、达到生产级沙箱安全、进行了完整原始数据实验、某个通知已成功送达（若无法验证）、GitHub 已实时更新（若未授权推送）。所有表述以真实验收结果为准。

## 9. User review command suggestions

在项目目录随时查看：
```bash
git status --short
git log --graph --decorate --oneline -n 30
git show --stat HEAD
cat docs/PROGRESS.md
cat docs/REVIEW.md
cat docs/TEST_MATRIX.md
tail -n 20 .sciflow/runtime/build-events.jsonl
```
对阶段测试执行对应 README 真实命令；如果 Agent 尚未实现上述文件，会报不存在，这是未完成而不是成功。真实远程仓库只有获得授权且确实推送后才可通过 GitHub Commits 页面查看；如果希望每个阶段都等待批准，向 Agent 发出 "Switch to checkpoint approval mode. Stop after every milestone notification until I approve the next stage."；若无平台即时通知能力，保留进度文件和本地终端/日志，并由 Agent 在交互中汇报。
