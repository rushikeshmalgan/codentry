# Contributing to Codentry (draft)

Codentry is an evidence-first GitHub App for reviewing pull requests: deterministic differential static
analysis (ESLint + a small Semgrep ruleset) with a research harness to measure it. Read
docs/PROJECT_STATUS.md first: it says what exists today and what does not. We keep that honest, so
please do too.

## Ground rules
- Use the status vocabulary: IMPLEMENTED, VERIFIED LOCALLY, NOT VERIFIED IN PRODUCTION. Never claim
  something works that you did not run. Update docs in the same commit as the code.
- Scope is enforced by tests (services/ai-review/tests/test_scope_guards.py): no AI SDK in the service,
  no approving or merging PRs. If your change needs a guard changed, open an issue first.
- Ground-truth labels are made by humans only. No model may label or judge data for evaluation.
- Never commit secrets or .env files. Never paste tokens into issues.
- Free-tier friendly: no new paid service, queue or vector database without a discussion.

## Setup (matches CI: Python 3.13, Node 22)
Service:  cd services/ai-review && pip install -r requirements-dev.txt
          cd analysis/eslint-baseline && npm install
Web:      npm install   (repo root, npm workspaces)
Checks:   ruff check .  and  python -m pytest -v          (in services/ai-review)
          npm run lint|typecheck|test|build --workspace apps/web
Eval:     ruff check evaluation
          PYTHONPATH=services/ai-review python -m pytest evaluation/tests -v
Known: one ESLint test (--parser=.) only runs on Linux/CI, not Windows.
Docker: after p1 merges (branch p1-verifiable-loop), services/ai-review/Dockerfile builds the service
        and runs its tests in a container. It is not on main yet.

## Workflow (proposed)
- Fork, branch from main, one concern per commit, explain why in the commit message.
- Open a PR; CI must be green. Add or update tests for behaviour changes.
- Evaluation changes: do not tune rules against the frozen test cases (see docs/FINAL_RESULTS.md).

## Where help is welcome
See GOOD_FIRST_TASKS.md.
