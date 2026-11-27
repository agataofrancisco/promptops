# PromptOps

**Prompts treated as software artefacts: immutable versions, environment aliases, offline
evaluation on frozen datasets, non-regression gates, A/B tests with stable assignment, and a CI
check that blocks a bad prompt in the pull request.**

Changing a prompt is a deployment. PromptOps freezes each prompt version together with its
template, typed variables, model and settings. It promotes a version to `production` only when the
gates pass, keeps an audited rollback path, and runs A/B experiments with conservative statistics.
The evaluation and gates use the
[RegressionGuard](https://github.com/agataofrancisco/regressionguard) library.

> The demo uses a synthetic dataset and a deterministic mock model. No number here measures a real
> LLM.

## Highlights

- **Immutable versions and aliases.** Every version has a content hash. `staging` and `production`
  are aliases moved with optimistic locking, so concurrent promotions can't silently overwrite each
  other.
- **Gated promotion.** "Evaluate and promote" runs the candidate on a frozen dataset, stores the
  evaluation, and moves `production` only if no critical gate fails. Rollback is instant and audited.
- **Prompt CI.** A GitHub Actions job finds the prompt files changed in a pull request, evaluates
  base against head, and fails the check on a regression. The summary deliberately leaves out case
  IDs and model outputs, which could contain customer data.
- **A/B testing done carefully:**
  - stable hash-based assignment, with idempotent exposures,
  - consent and a kill switch,
  - Wilson and Newcombe intervals, bootstrap and MDE,
  - `insufficient_sample_size` instead of a premature winner.
- **Sandboxed templates.** Jinja2 runs in a sandbox, variables are typed, and PII overrides are
  audited.
- **A full audit timeline** for prompt creation, versions, blocked and accepted promotions, and
  rollbacks.

## Results (mock model, 80 synthetic cases)

The real `ci-check` output for two example pull requests is in
[`docs/learn/07-ci-de-prompts.md`](docs/learn/07-ci-de-prompts.md):

| Example PR | Change | Pass rate | Critical gate | Exit |
|---|---|---|---|---|
| Bad | removes the "always cite the FAQ source" instruction | 1.000 → **0.625** | `no_new_citation_failures`: **30 new failures** | **1, blocked** |
| Good | small wording change | 1.000 → 1.000 | all pass | 0, approved |

Verified in the dashboard on 2026-11-27:

- **Blocked promotion:** the bad version was blocked by the gates, and `production` didn't move.
- **Accepted promotion:** the good version was promoted, with the run ID kept in the audit log.
- **Rollback:** returned `production` to v1, recorded as audited.
- **Offline comparison:** an experiment over v1, v2 and v3 showed the pass rate, p95 latency and
  cost per case for each version.

**Honest caveat:** the mock is deterministic, latency is synthetic, and cost is near zero. These
results validate the mechanics, not a model. Real-model quality and an A/B test on real traffic are
`TODO: measure`.

## Architecture

```mermaid
flowchart LR
    GIT[prompts/*.yaml<br/>in Git] -->|pull request| CI[ci-check<br/>base vs head]
    CI --> RG[RegressionGuard<br/>gates]
    UI[React dashboard] --> API[FastAPI]
    API --> REG[(Registry<br/>versions, aliases, audit)]
    API --> OFF[Offline experiment<br/>frozen dataset]
    OFF --> RG
    RG -->|pass| PROMO[Move production alias]
    RG -->|fail| BLOCK[Blocked + audited]
    API --> AB[Online A/B<br/>hash assignment, stats]
    REG --> RENDER[Sandboxed Jinja2 render] --> PROV[Provider]
```

## Tech stack

Python 3.12 · FastAPI · SQLAlchemy + Alembic (SQLite / PostgreSQL) · Jinja2 sandbox · RegressionGuard ·
numpy statistics · React + Vite · Nginx · pytest · Ruff · Docker Compose · GitHub Actions

## Run it locally (no Docker, no API keys)

```bash
python -m venv .venv && .venv/Scripts/python.exe -m pip install -e ".[dev]"
export PROMPTOPS_DEMO_MODE=true PROMPTOPS_DEMO_VIEWER_TOKEN=<viewer> PROMPTOPS_DEMO_MAINTAINER_TOKEN=<maintainer>
python -m promptops.cli seed-demo            # prompt, 80-case dataset, production = v1
python -m promptops.cli serve --port 18080
cd frontend && npm ci && npm run dev          # http://localhost:15273; paste the maintainer token
```

**Docker** (verified on 2026-11-27: the API is healthy, and the Nginx dashboard on port 15273 answers `/` and
`/health` with 200):

```bash
docker compose up --build
docker compose exec api python -m promptops.cli seed-demo
```

The compose file ships public demo-only tokens (`promptops-maintainer-demo-only`). Override them for
anything beyond local use.

**The CI gate locally:**

```bash
python -m promptops.cli ci-check --base-dir <base-checkout> --head-dir <pr-checkout> --summary-file summary.md
```

## Quality checks

```bash
python -m ruff check . && python -m ruff format --check .
python -m pytest -q                 # 96 tests
cd frontend && npm run build
```

## Known limitations

- **Mock provider:** synthetic data only, with no real model or traffic.
- **Demo auth only:** bearer tokens, with no identity provider and no data-retention policy.
- **Not run on GitHub:** the CI workflow was validated locally (YAML plus every step), not on
  GitHub.

## Documentation

- [`docs/architecture.md`](docs/architecture.md), [`docs/decisions.md`](docs/decisions.md),
  [`docs/case-study.md`](docs/case-study.md),
  [`docs/security-review-independent.md`](docs/security-review-independent.md)
- [`docs/learn/`](docs/learn/) (Portuguese): prompts as code, immutability and aliases, optimistic
  locking, hash-based A/B assignment, A/B statistics and peeking, gates and rollback, and prompt
  CI, plus interview questions.
