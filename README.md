# Codentry

**Codentry — GitHub Code Review Assistant (static analysis today; AI review planned)**

Codentry is a GitHub App that reviews pull requests with deterministic differential static analysis (ESLint + Semgrep). AI review is planned and will be measured before it is trusted.

The planned design combines **deterministic static analysis** with **AI-based semantic reasoning** to identify bugs, security issues, code-quality problems, and potential improvements while keeping the review process native to GitHub. Today only the static-analysis half is built.

> **Current MVP focus:** JavaScript / TypeScript repositories.

> **Current state (read this first).** The repository implements **deterministic,
> differential static analysis** of GitHub pull requests (ESLint + a small
> hand-written Semgrep ruleset), a durable webhook/job pipeline, and security
> hardening of that pipeline. **There is no AI reviewer yet** — no Claude/LLM
> code exists in this repository — and Codentry does **not** post comments to
> pull requests yet. The AI layer described below is the *planned* direction,
> deliberately gated on an evaluation harness that can measure whether it helps.
> Where this README's vision and the code disagree, trust
> [`docs/architecture.md`](docs/architecture.md), which describes what exists,
> and [`docs/research-design.md`](docs/research-design.md) for the
> evidence-first framing (an *optional* AI signal, evaluated for accuracy,
> overlap, and noise — not a claim that AI review is the product).
>
> **Start here:** [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md) (what exists today) ·
> [docs/WHAT_CHANGED.md](docs/WHAT_CHANGED.md) ·
> [docs/FINAL_PRODUCT_AND_PRICING.md](docs/FINAL_PRODUCT_AND_PRICING.md) ·
> [docs/NO_COST_ALTERNATIVES.md](docs/NO_COST_ALTERNATIVES.md) ·
> [docs/8_DAY_IMPLEMENTATION_PLAN.md](docs/8_DAY_IMPLEMENTATION_PLAN.md) ·
> [updated literature survey](docs/literature-survey-updated-2026-09-24.pdf).

**Project files:** [Contributing](CONTRIBUTING.md) · [Security policy](SECURITY.md) ·
[Code of conduct](CODE_OF_CONDUCT.md) · [Third-party notices](evaluation/THIRD_PARTY_NOTICES.md) ·
[NOTICE](NOTICE) · License: **[LICENSE: not chosen yet; there is no LICENSE file]**

---

## 🚀 Why Codentry?

Traditional static analysis tools are excellent at detecting deterministic issues, but they can struggle with problems that require understanding the intent and context of the code.

AI code reviewers can reason about these higher-level issues, but may produce false positives or overlook deterministic violations.

Codentry combines both approaches:

```text
                    GitHub Pull Request
                           │
                           ▼
                    GitHub Webhook
                           │
                           ▼
                    Codentry Backend
                           │
              ┌────────────┴────────────┐
              ▼                         ▼
       Static Analysis              AI Review
       ESLint / Semgrep    (planned, not implemented)
              │                         │
              └────────────┬────────────┘
                           ▼
                    Finding Normalization
                           │
                           ▼
             GitHub PR Comments (planned)
```

This allows Codentry to study the effectiveness of:

* Static analysis alone
* AI review alone
* Combined static + AI review

---

## ✨ Key Features

### GitHub-Native Reviews

Codentry works as a GitHub App and reacts to Pull Request events.

Developers receive review feedback directly in the PR instead of having to switch to another dashboard.

### Deterministic Static Analysis

The MVP uses:

* **ESLint** for JavaScript/TypeScript code-quality and correctness rules
* **Semgrep** for security and pattern-based analysis

These tools provide reproducible findings that can be independently evaluated.

### Planned: AI-Powered Reasoning

The planned AI layer is designed to use an LLM to analyze issues that may require:

* Semantic understanding
* Code context
* Correctness reasoning
* Security reasoning
* Understanding developer intent
* Repository conventions

The AI layer is designed to complement static analysis rather than simply repeat it.

**Not implemented in the service.** Claude is the intended model for the AI arm when it is
evaluated, as a reviewer being measured and never as the labeler or judge (see
[docs/research-design.md](docs/research-design.md)). A local Ollama demo exists on branch `demo/ai-arm`.

### Repository Context

A later phase introduces repository-level context using retrieval and **pgvector**.

Rather than sending an entire repository to the model, Codentry can retrieve relevant files and code based on the Pull Request.

### Planned: Security-Aware AI Review

_The prompt-injection defences below describe the design for the future AI step, not shipped code.
Webhook spoofing and replay protection are implemented today (see the Security section below)._

Repository code, comments, commit messages, and PR descriptions are treated as **untrusted input**.

Codentry is designed to defend against:

* Prompt injection
* Malicious repository content
* Unauthorized actions
* Webhook spoofing
* Replay attacks

The AI does **not** have authority to:

* Modify repository code
* Approve Pull Requests
* Merge Pull Requests

---

# 🏗️ Architecture

Codentry uses a monorepo architecture.

```text
codentry/
│
├── apps/
│   └── web/                  # Next.js application
│
├── services/
│   └── ai-review/            # FastAPI review service
│
├── packages/
│   └── schemas/              # Shared review contracts
│
├── supabase/
│   └── migrations/           # Database migrations
│
├── docs/                     # Architecture & deployment docs
│
└── .github/
    └── workflows/            # CI/CD
```

### Current stack

| Layer               | Technology            |
| ------------------- | --------------------- |
| Frontend / Webhooks | Next.js               |
| Frontend Language   | TypeScript            |
| Backend             | FastAPI               |
| Backend Language    | Python                |
| Database            | PostgreSQL / Supabase |
| Vector Search       | pgvector (extension enabled, unused) |
| Static Analysis     | ESLint, Semgrep       |
| AI                  | none yet (planned: Claude API; Ollama demo on `demo/ai-arm`) |
| GitHub Integration  | GitHub App            |
| Frontend Hosting    | Vercel                |
| Backend Hosting     | Render                |
| Testing             | Vitest/Jest + Pytest  |
| CI                  | GitHub Actions        |

---

# 🔄 Review Pipeline

The planned review pipeline is:

```text
1. Developer creates Pull Request
                │
                ▼
2. GitHub sends webhook
                │
                ▼
3. Codentry verifies webhook
                │
                ▼
4. Review run is created
                │
                ▼
5. Pull Request diff is collected
                │
                ├───────────────┐
                ▼               ▼
          ESLint            Semgrep
                │               │
                └───────┬───────┘
                        ▼
                 Static Findings
                        │
                        ▼
      AI review (planned, not implemented)
                        │
                        ▼
                Finding Normalizer
                        │
                        ▼
          GitHub PR Comments (planned)
```

The static and AI findings remain independently identifiable so that their performance can be evaluated separately.

---

# 🧪 Research Component

Codentry is not only an engineering project; it is also designed as an experimental platform for evaluating AI-assisted code review.

The project investigates questions such as:

### Static vs AI vs Combined

How does review quality differ between:

```text
Static-only
     vs
AI-only
     vs
Static + AI
```

### Diff-only vs Context-aware Review

Does providing relevant repository context improve AI review quality?

### Retrieval

How does retrieval quality and `top-k` selection affect review performance?

### Finding Independence

How much overlap exists between deterministic static-analysis findings and AI-generated findings?

### Human vs AI-Generated Pull Requests

How do review results differ when evaluating human-authored and AI-generated code?

---

# 📊 Evaluation

Codentry does not rely on a single "accuracy" number.

The evaluation framework is intended to measure metrics such as:

* Precision
* Recall
* False-positive rate
* Issue coverage
* Finding location accuracy
* Confidence calibration
* Finding overlap
* Finding independence

This allows the project to evaluate whether combining static analysis and AI actually improves Pull Request review.

---

# 🔐 Security

Security is a core design requirement.

### GitHub Webhook Security

Incoming GitHub webhooks are verified using:

```text
HMAC-SHA256
```

with constant-time signature comparison.

### Replay Protection

GitHub delivery IDs are tracked so previously processed webhook requests cannot simply be replayed.

### Secrets

Secrets are stored through environment variables and deployment-platform secret management.

Sensitive values are never committed to Git or logged.

### AI Prompt Injection

Repository content is considered untrusted.

Codentry separates:

```text
System Instructions
        ↓
Review Instructions
        ↓
Untrusted Repository Content
        ↓
AI Output
```

Static analysis such as Semgrep can also help identify suspicious prompt-injection patterns.

---

# 📁 Project Status

### How the phase numbers fit together

Several numbering schemes appear in this repository. This README keeps the original build-phase
numbers, because code comments and migrations use them too. This table maps the rest.

| Label | Where you will see it | What it means | Status |
|---|---|---|---|
| Phase 0 | this README, [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md), [docs/phase0-hardening-report.md](docs/phase0-hardening-report.md) | Foundation hardening, done after Phases 1–3 | Done, verified locally |
| Phases 1–3 | this README, code comments, `supabase/migrations/0001`–`0003` | Original build plan: foundation, GitHub integration, static analysis | Done in code |
| Phase 4 | this README, `packages/schemas`, migration `0003` comment | Original build plan: AI review | Planned, not built |
| Phase 5 | code comments, migration `0003` comment, `docs/staging-test-phase2.md` | Original build plan: posting findings as PR comments | Not built |
| Phase 7 | [docs/deployment.md](docs/deployment.md), `services/ai-review/tests/test_analysis_performance.py` | Original build plan: real-PR latency measured on real infrastructure | Not done (no real deployment yet) |
| Phases 9–10 | migration `0001` comment, `.env.example`, `services/ai-review/app/config.py`, `supabase/README.md` | Original build plan: repository-level RAG (pgvector) and evaluation tables | Deferred; the `vector` extension is enabled but unused |
| Days 1–8 | [docs/8_DAY_IMPLEMENTATION_PLAN.md](docs/8_DAY_IMPLEMENTATION_PLAN.md), [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md) | Current plan: offline evaluation harness first, then a gated AI arm | Days 1–6 done per PROJECT_STATUS; the Day 5 AI-arm gate was checked and not opened |
| "Phase 4" (RAG), "Phase 6" (evaluation harness) | the original literature survey; see [docs/WHAT_CHANGED.md](docs/WHAT_CHANGED.md) | Superseded roadmap | Replaced by the 8-day plan |

The other files still use their own labels; renaming them is not done yet.

### Phase 0 — Foundation hardening ✅ (code, locally verified) / ⚠️ (not verified against real GitHub, Supabase, or a deployment)

Completed (details and honest limits in [`docs/architecture.md`](docs/architecture.md)):

* Repository-controlled config no longer executes: a PR's `.eslintrc.*` / parser / extends are never loaded; analysis uses Codentry's baseline plus an optional *sanitized* overlay from the trusted **base** commit (this removes the Phase 3 "honor the repo's own config" behavior on security grounds)
* Subprocesses get a scrubbed environment (no server secrets), `./`-prefixed paths after `--`, path/symlink/control-file protections, resource ceilings, and process-tree kill on timeout
* Durable webhook events (`processing → succeeded | failed | retryable`, payload stored, idempotent, swept) and a durable DB-backed job queue with leases, fencing, backoff, and a single polling worker — no new infrastructure
* Reviews pinned to exact head/base/merge-base SHAs, paginated file listing (never a silent partial result), deterministic superseding of stale runs
* **Differential analysis** (merge base → head): findings are `new` / `existing` (`moved`) / `fixed`, with line-number-independent finding identity
* Production fails closed (no in-memory fallback, no FastAPI docs, internal pages gated), secret redaction, and honest `partial` run status
* Evaluation scaffold + research design recorded (`evaluation/`, `docs/research-design.md`) — **no experiment had been run** at the end of Phase 0 (the first full Arm A run came later, on Day 4 of the 8-day plan)

Not done / known gaps: no Vercel-side webhook inbox (an event that never reaches the backend is lost until manually redelivered), not a real sandbox, `SupabaseReviewStore` and migration `0004` never run against a live Postgres, and **no real GitHub end-to-end run** (USER ACTION REQUIRED — see `docs/first-deployment-runbook.md`).


### Phase 1 — Foundation ✅

Completed:

* Next.js application
* FastAPI service
* TypeScript strict mode
* Python configuration
* Structured JSON logging
* Shared review schema
* Supabase / pgvector infrastructure
* Health endpoints
* Automated tests
* CI pipeline
* Build verification
* Deployment configuration
* Vercel → Render network path
* Environment variable configuration

### Phase 2 — GitHub Integration ✅ (code) / ⚠️ (App registration pending)

Completed:

* Public webhook receiver with raw-body HMAC-SHA256 verification (constant-time compare)
* Durable, DB-backed replay protection (`webhook_deliveries`, unique on `delivery_id`)
* Authenticated Vercel → Render internal handoff (`X-Codentry-Internal-Secret`, distinct from the GitHub webhook secret)
* Installation / repository / pull-request bookkeeping, with repository activation (`is_active`)
* Async pipeline: originally FastAPI `BackgroundTasks` with a 0-findings placeholder; replaced in Phase 3 by static analysis and in Phase 0 by a durable, DB-backed job queue (see Phase 0)
* GitHub App JWT + installation-token authentication module (implemented, unit-tested; used since Phase 3 to fetch PR file content)
* Internal review-run status endpoint, internal installations debug view, public setup/info page
* 39 backend tests + 26 frontend tests, all green; verified end-to-end locally with real HMAC signatures against both services actually running

Not yet done — **USER ACTION REQUIRED**: no real GitHub App has been
registered (needs an account with GitHub admin access). See
`docs/github-app-setup.md` for the exact configuration and
`docs/staging-test-phase2.md` for the staging verification procedure once
it exists.

### Phase 3 — Static Analysis ✅

Completed:

* Standalone pipeline (`services/ai-review/analysis/`) — zero AI/GitHub/Supabase calls, structurally verified by a subprocess test that blocks those imports and asserts the CLI still works
* Real ESLint (pinned baseline install; a repository's own config is **not** honored — changed in Phase 0 for security) and Semgrep (local ruleset, no network) execution
* Finding normalization into the shared `Finding` schema (`packages/schemas/review.schema.json`, fixed the `file`→`file_path` naming mismatch left over from Phase 1)
* `findings` table (Phase 3 migration), wired into the review-run lifecycle (`app/review_runner.py::execute_review_run`, worker-driven since Phase 0)
* Standalone CLI: `python -m analysis.run <repo> <files>` — see `docs/static-analysis.md`
* 90+ backend tests total, including golden-output, timeout, partial-failure, and performance-baseline tests

Not yet done: `analysis/changed_files.py` (GitHub content fetching) is
tested only against mocked HTTP — no live GitHub App exists yet to verify
it against a real PR (same USER ACTION REQUIRED as Phase 2).

### Phase 4 — AI Review (planned, not built)

Nothing in this section exists in `services/ai-review`: the scope-guard tests
(`services/ai-review/tests/test_scope_guards.py`) fail if an AI SDK is added there. In the 8-day
plan, the Day 5 AI-arm gate was checked and not opened. A local Ollama demo exists on branch `demo/ai-arm`.

Planned:

* Claude API integration
* Structured AI output
* Semantic review
* Correctness analysis
* Security reasoning
* Context-aware review

### Future work (not numbered)

* Repository-level RAG
* pgvector retrieval
* Human vs AI-generated PR experiments
* Retrieval experiments
* Optional multi-agent architecture

The evaluation harness and benchmark datasets, once listed here, now exist (8-day plan, Days 1–3;
see [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md)).

---

# 🌐 Language Support

The **MVP focuses on JavaScript and TypeScript**.

However, the internal architecture is intended to remain language-agnostic.

Future analyzers could follow an adapter model:

```text
                 Codentry
                    │
             Language Detector
                    │
        ┌───────────┼───────────┐
        ▼           ▼           ▼
   JavaScript     Python       Java
        │           │           │
     ESLint       Ruff       Checkstyle
     Semgrep      Semgrep      Semgrep
        │           │           │
        └───────────┼───────────┘
                    ▼
             Unified Findings
                    │
                    ▼
           AI review (planned)
```

The goal is to avoid making the core review pipeline dependent on a single programming language.

---

# 🛠️ Development

## Prerequisites

Install:

* Node.js
* npm
* Python 3.x
* Git

You will also need credentials for the services used by the project when running the complete system.

---

## Clone

```bash
git clone https://github.com/rushikeshmalgan/codentry.git
cd codentry
```

---

## Frontend

```bash
cd apps/web
npm install
npm run dev
```

The Next.js application runs locally using the development server.

---

## Backend

```bash
cd services/ai-review

python -m venv .venv
```

### Windows

```powershell
.venv\Scripts\Activate.ps1
```

Then:

```bash
pip install -r requirements.txt
uvicorn app.main:app --reload
```

---

# 🧪 Testing

Frontend checks:

```bash
npm run lint
npm run typecheck
npm test
npm run build
```

Backend checks:

```bash
ruff check .
pytest
```

All checks are also executed through GitHub Actions for Pull Requests.

---

# 🔧 Environment Variables

Environment variables should be configured using the appropriate `.env` files locally and deployment-platform secrets in production.

An `.env.example` file is provided as a reference.

**Never commit real credentials or private keys.**

---

# 📌 Project Principles

Codentry follows several important architectural principles:

### 1. GitHub-native

The developer should be able to use Codentry primarily from the Pull Request itself.

### 2. Deterministic + AI

AI should complement static analysis rather than replace it.

### 3. Evidence-based evaluation

Every review finding should be traceable to its source and evaluated independently.

### 4. Minimal AI authority

The planned AI step (Claude) would provide review reasoning only. It never modifies, approves, or
merges code: this is a design boundary, and the scope-guard tests already forbid approve/merge calls
in the service.

### 5. Security first

Repository content is untrusted input.

### 6. Research-ready architecture

The system should make it possible to compare different review strategies experimentally.

### 7. Avoid premature complexity

RAG, multi-agent systems, advanced retrieval, and other research features are introduced only after the MVP pipeline is stable.

---

# 👥 Team

**Codentry** is being developed as a final-year engineering project.

The project combines:

* Full-stack development
* Backend engineering
* GitHub API integration
* Static code analysis
* Generative AI
* Information retrieval
* Software security
* Empirical evaluation

---

# 🎯 Vision

Codentry aims to explore a practical question:

> **Can combining deterministic static analysis with context-aware AI reasoning produce more useful and reliable GitHub Pull Request reviews than either approach alone?**

The goal is not to replace developers or human code reviewers.

Instead, Codentry aims to provide developers with **fast, contextual, actionable feedback directly where code changes are reviewed — the GitHub Pull Request.**
