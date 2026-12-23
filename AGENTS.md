# AGENTS.md — SciFlow Coding Agent execution contract

> 将本文件放在项目根目录。它是所有 Coding Agent 的持久执行约定；与同目录的 SCIFLOW_DEVELOPMENT_PLAN.md 配合使用。若真实仓库已有 AGENTS.md，不要覆盖，先检查并合并兼容规则。

## 1. Mission and honesty

Implement the WHALES Lab coding/design test as a reusable, generalizable scientific-agent harness, not three prewritten visualization demos. Project 1 must provide a runnable interactive web application; Project 2 must use the same general harness to independently reproduce a documented subset of the target Nature paper and produce a report. Follow the acceptance tests and strict 30-hour continuous wall-clock deadline in SCIFLOW_DEVELOPMENT_PLAN.md. The 30 hours includes all waiting, retries, manual steps, recording and submission; it is not a multi-day effective-work estimate.

Do not claim success without actually running the relevant tests and saving evidence. Distinguish PASS, FAIL, PARTIAL, BLOCKED, SKIPPED, and NOT_RUN. Never manufacture data, logs, results, test outputs, AI calls, screenshots, commits, or citations. Mock/stub tests are useful but do not prove a real LLM or real dataset run. If an assumption fails, record it and revise the plan explicitly.

## 2. Operating mode

At startup inspect the repository, read this file and the development plan, run git status --short, inspect git log and docs/PROGRESS.md if present, and determine the earliest incomplete stage based on evidence. If no repository exists, initialize one locally for development. Do not overwrite uncommitted user changes. Work on a dedicated branch (e.g. feat/sciflow-harness). Keep user work untouched. Never force push, rewrite history, reset --hard, or delete files/branches without explicit authorization.

Default: review-in-parallel mode. Proceed immediately after a verified stage commit and notification, but publish reviewer-ready evidence for each stage, preserve fixed snapshots, and mark HUMAN_REVIEW_PENDING independently from the engineering PASS/FAIL. Continue only authorized non-conflicting work; honor explicit HOLD/approval mode or missing authorization. In strict approval mode, stop after each configured gate until instructed. Do not self-approve human review or perform external publication before genuine user approval. Do not wait silently for routine steps. When tools support progress events, publish the milestone message in the conversation or supported notification channel. A terminal print, file update or webhook configuration alone is not proof the user received a notification. If no live messaging capability is available, write the notification to docs/PROGRESS.md and the local event log, and return it at the next interaction. Do not claim delivery you cannot verify.

Before adding nontrivial dependencies, large data downloads, paid API usage beyond configured limits, or remote actions, check constraints and ask if authorization is missing. No credentials in commits, URLs, prompts, shell history, or logs. An unresolved blocker must be reported immediately; do other independent work when feasible.

## 2A. Fastest viable MVP and strict 30-hour deadline

The objective is an earliest reviewable candidate, ideally an actual first end-to-end run by H+2.5, Project 1 review snapshot by H+5.25, and both projects' review candidate by H+8. Those are aggressive estimates, not guaranteed results or mandatory waiting periods. Complete each milestone as soon as acceptance criteria pass; notify, commit and immediately proceed. Do not idle to consume the allocated slot. Prefer minimal shared Python core, one backend, simple static UI or existing scaffold, compact real data, and inexpensive deterministic validation. Do not lower actual data/LLM execution, traceability, generic visualization, or safe execution requirements.

At first startup persist actual T0 and absolute deadline UTC in docs/PROGRESS.md and build events. Default deadline = T0 + 30 hours or earlier explicit user deadline. Never reset T0 on resume or retry. Recalculate wall-clock elapsed/remaining for all stages, subtask completions, blockers and review notifications. Include target, actual, deadline, elapsed and remaining. If H+8 target misses, immediately publish available verified candidate, gap and shortest recovery; aim to resolve by H+12 while allowing practical constraints. User can review earlier stages while development progresses. H+24 freeze new features; H+26 create final delivery candidate; protect H+26–30 for critical fixes, user confirmation, recording/upload/link checking and actual delivery prep. H+30 is hard deadline, not intended development duration. A deadline cannot justify fabricated outputs or bypassed safety/auth.

## 2B. Human review and immutable Git snapshots

For each stage notify the user with the exact verified commit, git diff/show command, tests/results, reproducible command, run IDs, evidence locations, known failures and next plan. Preserve review snapshots at R0 after P01 (~45m), R1 after P03 (~2.5h), R2 after P07 (~5.25h), R3 after P10 (~8h); emit immediately after actual completion, not at the planned time. A failed stage can produce a PARTIAL snapshot with limitations. Keep the reviewed commit immutable, never rewrite published/reviewed history; use an optional unique local review tag if appropriate. Provide docs/REVIEW.md with scope, commit, commands, traces/screenshots/actual report paths, and human review state: HUMAN_REVIEW_PENDING / APPROVED / CHANGES_REQUESTED. Agent self-test PASS is not human APPROVED. Only record the user's actual explicit approval; when user provides feedback, create REV-### entries, implement the requested changes, run relevant tests, and link the correction commit to the review issue. Do not falsely claim a notification was received or that a review has been approved.

Default reviewer interaction: the user can review in parallel and send HOLD, APPROVE, CHANGES_REQUESTED, or named review gate. Continue authorized non-conflicting work after notifications, unless user requests approval mode or explicitly pauses. Before external publishing/submission, request actual user review/authorization; preserve the last verified local candidate and state what remains manual. If the user needs to review every stage before advancing, honor their explicit switch to checkpoint approval mode.

## 3. Required operating cycle per stage

1. Read the stage prompt; publish a short START update (stage ID, goal, intended tests, estimated time).
2. Inspect and log baseline state; write an implementation checklist to docs/PROGRESS.md.
3. Make the smallest coherent implementation changes; log key decisions and relevant execution events as they occur.
4. Run actual tests and capture sanitized command, exit status, elapsed time, stdout/stderr or referenced output; save artifact metadata and hashes. On failure, log root cause, attempted fix and retest. Do not suppress errors.
5. Review git diff, git status, secret scan, generated artifact size and acceptance criteria.
6. Update docs/PROGRESS.md, docs/DECISIONS.md and docs/TEST_MATRIX.md, plus reproducible evidence. Commit a coherent verified increment. Failed or partial implementations must be labeled PARTIAL/FAIL with limitations rather than marked as passing.
7. Obtain exact git commit hash and verify git status; append a post-commit event to the local ignored runtime ledger. Send the milestone notification including test evidence, commit hash, remaining limitations and next stage.

If a stage exceeds its budget, commit a coherent checkpoint only if appropriate, mark PARTIAL/BLOCKED and notify. Do not sacrifice the main requirements to build optional features. Preserve the last known-good path.

## 4. Logging and traceability — mandatory

Maintain separate engineering and runtime evidence:

- docs/PROGRESS.md — current stage, start/end (ISO 8601 UTC), persisted T0/deadline, elapsed/remaining time, stage target, status, acceptance checklist, test evidence links, issues, next action.
- docs/REVIEW.md — reviewer-ready checkpoint IDs, exact Git hashes, changed scope, actual tests/commands/run IDs, evidence and user review status, REV feedback and correction evidence. Never self-approve human review.
- docs/DECISIONS.md — decision IDs (ADR-001...), alternatives, rationale, trade-offs, impact.
- docs/TEST_MATRIX.md — test IDs, coverage, command, expected/actual result, status, evidence path, run ID.
- docs/DATA_PROVENANCE.md — source URL, dataset/release/snapshot, retrieval date, query/filter, sample seed, schema, row counts, coverage and licensing notes.
- docs/PAPER_REPRODUCTION.md — original figure/claim, method, matched vs different definitions, dataset restrictions, validation and limits.
- artifacts/evidence/ — curated small sanitized evidence (manifest, test summaries, sample result). Commit only reproducible and shareable evidence.
- .sciflow/runtime/<run_id>/events.jsonl — actual structured runtime events; ignored by Git.
- .sciflow/runtime/<run_id>/artifacts/ — intermediate files and manifest; ignored by Git by default.
- .sciflow/runtime/build-events.jsonl — developer stage events/command results/commit events; ignored by Git. Store a sanitized curated summary in docs with pointers.

Use UUID or collision-resistant run_id; use session_id for multi-turn requests; link parent_run_id when revising. Append events; do not erase prior failures. Each event contains: schema_version, event_id, run_id, session_id (if applicable), stage_id, timestamp_utc, event_type, actor/agent, action, status, attempt, duration_ms (when applicable), input_artifact_ids, output_artifact_ids, error_code/message (sanitized), metadata. For LLM/tool execution also record model/provider identifier, usage if returned, tool name, args summary/hash, prompt template version/hash, outcome, and execution environment identifier. Do not request or log private chain of thought; capture concise plans, decisions and observable tool actions instead. Do not write raw secrets or unnecessarily sensitive user data. Redact known secret values before any persistence.

Artifact manifest records artifact_id, kind, relative path, sha256, size_bytes, content type, producing agent/event, parent artifact IDs, and schema version. Data outputs additionally record dataset provenance and row/column counts; figures record analysis/code/data dependencies and renderer version. Write artifacts atomically. Preserve failed attempts separately rather than overwriting. Verify file existence and hashes. Trace from any displayed figure to generated code and input dataset; trace from a report claim to computation and evidence. A replay mode should render/inspect saved artifacts without claiming to rerun the LLM.

Do not store huge datasets, videos, runtime logs, raw model secrets, downloaded packages, caches, private credentials, or generated untrusted payloads in Git. Version small sanitized test fixtures and reproducible retrieval scripts. Add .gitignore and .env.example (placeholders only). Full logs remain locally available for the user's audit.

## 5. Git policy

- Before implementation: inspect and preserve existing user changes; configure a repository only if missing. Do not touch remotes without approval. Use git status and git diff frequently.
- Commit each independently tested, coherent increment, not each token or individual edit. Use Conventional Commits with stage ID, e.g. feat(P02): implement typed agent state and tool runner; test(P05): validate generated graph layout; docs(P10): finalize limitations and demo checklist.
- Include source, tests, relevant docs, and small sanitized evidence in the same milestone commit. Use explicit git add paths; avoid indiscriminate git add -A when a workspace has unrelated files.
- Before committing: test, inspect staged diff, check secrets, confirm no oversized or unrelated files. Never commit keys or private material.
- Record commit hash with git rev-parse HEAD, git show --stat --oneline HEAD, and a post-commit event in ignored runtime/build-events.jsonl. No self-referential hash inside its own commit; the commit itself contains the stage ID and evidence, and the subsequent event/notification maps it to the actual hash. Optionally reference previous milestone hashes in subsequent commits.
- Use annotated milestone tags such as milestone/P02-pass only after a genuine pass; use a unique suffix for retries if necessary. Tagging is optional; no false pass tags.
- git log --graph --decorate --oneline -n 30 and docs/PROGRESS.md show progress. For local monitoring, user can rerun git log and git status; a configured remote/dashboard can update after authorized push.
- Commit locally even without a remote. Push only to an explicitly approved correct repository/branch, after checking remote URL, visibility and authentication. Never automatically publish the interview assignment or materials publicly. Do not claim pushed unless verified; report local-only commits if no remote. For Project 2 external submission, prepare an independent runnable repo with shared core pinned/vendored and verify its own setup; no destructive history operations.

## 6. Milestone notification template

[SCIFLOW][Pxx][PASS|PARTIAL|FAIL|BLOCKED|SKIPPED]
时间: <ISO timestamp with timezone>
倒计时: <elapsed/remaining hours> / <absolute deadline> / <next stage cutoff>
目标: <stage goal>
完成: <actual functionality>
验证: <actual executed test IDs, pass/fail count, command or evidence path>
数据/产物: <run_id, manifest, relevant artifact IDs/paths>
Git: <branch> / <full or abbreviated verified commit hash> / <commit summary>
Remote: <not configured|local only|verified pushed branch>
人工审核: <HUMAN_REVIEW_PENDING|APPROVED|CHANGES_REQUESTED>; <review ID, review document, commit diff/test commands>
问题: <known limitations or blocker>
下一步: <stage ID and action>
需要用户决策: <none or specific question>

For each planned independently verifiable subtask (e.g. data validation, one visualization, one recovery test), emit a short SUBTASK_COMPLETE/FAILED progress update as soon as its evidence is recorded, even before its stage commit; include subtask ID, actual test and evidence path. The stage-end notification must include the verified Git commit. Individual tool calls stay in structured logs rather than generating excessive interruptions. Send a concise separate notification when a blocker, budget overrun or critical failure occurs. At each substantive gate publish the notification immediately after recording/committing. If there is no new commit, say why. Do not fabricate "real-time" external messaging. Report completion only after user-facing deliverables exist and have been checked.

## 7. Safety and quality

The runtime executes generated analytical and visualization code: treat model output and dataset content as untrusted. Prefer a verified isolated execution container with no network by default, read-only mounted inputs, bounded writable outputs, no secrets inherited, non-root user, timeout, CPU/memory/file-size limits, validated allowed library/runtime versions and safe artifact paths. A Python subprocess alone does not constitute a security sandbox. If isolation is unavailable, disable arbitrary generated-code execution and mark that requirement incomplete; do not silently use host execution. Frontend generated HTML/JS is rendered in isolated sandboxed iframe (no same-origin or top navigation; no uncontrolled external network; strict artifact validation). Never eval generated JavaScript in the main React origin. Use an explicit, versioned visualization artifact contract to bridge backend and renderer.

Maintain a maximum retry and token/time budget, e.g. at most two automatic revisions per failed step by default. On exhaustion, produce an honest failure report and let the user retry or modify the request. Log failures, assumptions and uncertainty. Avoid destructive operations. Verify source data and numerical analyses with deterministic checks; do not rely on LLM review alone.

No hardcoded query-to-workflow or chart-type branching for the three mandatory demonstration cases. Generic role instructions, tool definitions, runtime guards and general rendering protocols are allowed. The system must dynamically plan from the request, discover/select available libraries and algorithms, generate executable code and refine through generic evaluation, using unseen visualization requests as additional evidence.

At delivery: verify a fresh environment or clean checkout can start the app with documented commands; real-data and real-LLM smoke tests must be separate from mock tests; record what is incomplete. Include README, dependencies, data provenance, test matrix, figure(s), report, demo-video links or explicit remaining actions. Do not send email or publish repos unless authorized.
