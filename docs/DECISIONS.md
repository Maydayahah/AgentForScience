# Architecture Decision Records (ADR)

## ADR-001 — Single shared Python core, one FastAPI process
- **Status:** Accepted (P00)
- **Context:** Fast-track MVP; both Project 1 (interactive explorer) and Project 2 (paper reproduction CLI) must share agent harness, tools, observability and provenance.
- **Decision:** One repository with `core/` shared by `projects/explorer/` and `projects/reproduction/`; FastAPI serves both API and static UI. No microservices, message queues or vector DB.
- **Trade-off:** Less deployment flexibility, fastest verifiable end-to-end development.

## ADR-002 — Fail-closed arbitrary code execution; bounded declarative spec engine
- **Status:** Accepted (P00)
- **Context:** macOS `sandbox-exec` returns `Operation not permitted`; no Docker/podman/bubblewrap/firejail available. `AGENTS.md` §7 forbids silently executing untrusted generated code on the host and says a Python subprocess alone is not a security sandbox.
- **Decision:** Default `SCIFLOW_SANDBOX_MODE=fail_closed`. Arbitrary generated Python code is **not executed**. Agents emit validated declarative computation/visualization specs interpreted by a fixed allowlisted engine; frontend visualizations render in a sandboxed iframe with no `allow-same-origin`, no top navigation, and CSP blocking external network. Explicit `container_verified` mode is reserved for a future approved isolated runtime.
- **Trade-off:** Constrains arbitrary algorithm discovery to the versioned catalog; honesty and safety preserved. This requirement is marked **PARTIAL/BLOCKED** in the test matrix until an approved isolated runtime is available.

## ADR-003 — Real LLM provider abstraction with explicit BLOCKED state
- **Status:** Accepted (P00)
- **Context:** No real LLM API credentials present at T0; mock tests cannot prove real LLM behavior.
- **Decision:** Implement OpenAI-compatible provider configured via `.env` (`SCIFLOW_LLM_*`). Real runs fail fast with explicit `BLOCKED_LLM_CREDENTIALS` events; deterministic mock provider is used only for unit tests and clearly labeled.
- **Trade-off:** Real LLM-dependent acceptance items remain BLOCKED until user supplies credentials; no fabricated AI calls.

## ADR-004 — Local Git identity for baseline commit
- **Status:** Accepted (P00)
- **Context:** `git config user.name` = `yy`, `user.email` unset in this environment.
- **Decision:** Set repository-local `user.email=sciflow-dev@local` for development commits only; no global git config changed.
