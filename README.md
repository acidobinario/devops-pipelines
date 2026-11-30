<p align="center">
  <img src="assets/logo.png" alt="Fotomica DevSecOps Cloud" width="360">
</p>

# devops-pipelines

Centralized CI/CD and DevSecOps pipelines for a fleet of **private** service
repositories on a **personal GitHub Free account** — one place to change the
pipeline, every repo inherits it on the next push.

Built with GitHub's native primitives (reusable workflows, no third-party
automation platform, no org tier, $0/month).

## The problem

Microservice repos start with a copy-pasted `.github/workflows/ci.yml`. After
a year of drift, one repo pins actions by SHA and scans images by digest,
another still uses `@v2` actions with a write-everything token, and the newest
repo has no CI at all. Fixing a pipeline bug means N manual commits.

## The architecture

```mermaid
flowchart LR
    subgraph private ["Private service repos (callers)"]
        A["repo A<br/>thin ci.yml"]
        B["repo B<br/>thin ci.yml"]
        C["repo C<br/>thin ci.yml"]
    end
    subgraph public ["devops-pipelines (this repo, public)"]
        S["security.yml"]
        G["ci-go.yml"]
        P["build-push-ghcr.yml"]
        T["ci-selftest.yml"]
    end
    A -->|"workflow_call @v1"| S
    B -->|"workflow_call @v1"| G
    C -->|"workflow_call @v1"| P
    T -->|"self-call"| S
```

Each service repo keeps only a **~20-line caller workflow**: its own triggers
(push/PR branches, schedules) plus `uses:` lines pointing here. All real logic
— tool versions, scanners, permissions, tag strategy — lives in this repo and
is versioned with the `v1` tag.

## Why this works on a personal Free account

| Constraint | How it's handled |
|---|---|
| No organization (no org-level secrets, runners or sharing settings) | A **public** reusable-workflow repo is callable from private repos out of the box — GitHub's documented access matrix: private callers may use public and private reusable workflows |
| 2,000 Actions minutes/month (private repos) | Minutes are always billed to the **caller**; pipelines stay lean (`timeout-minutes` everywhere, concurrency + path filters in callers, stack detection skips inapplicable jobs) |
| No CodeQL/Advanced Security on private repos | gitleaks + gosec + govulncheck + Trivy (fs and image) cover secrets, SAST, deps and containers for free |
| Secrets must live per repo | Shared workflows only reference secret *names* passed by callers; ghcr pushes authenticate with the caller's ephemeral `GITHUB_TOKEN` |
| Billing/cost | The central repo is public, so its own self-test CI is free and unlimited |

## The workflows

| Workflow | Trigger | What it does |
|---|---|---|
| `security.yml` | `workflow_call` | Gitleaks (full history), gosec + govulncheck (Go SAST), Trivy fs scan, Hadolint, **custom Checkov check: every Dockerfile base image pinned by `@sha256:` digest (CKV_DOCKERSEC_1)** — jobs auto-enable from `go.mod`/`package.json`/`Dockerfile` presence |
| `ci-go.yml` | `workflow_call` | templ generation (version from `go.mod`), gofmt/vet, `go test -race` with a Postgres service, build |
| `build-push-ghcr.yml` | `workflow_call` | Docker build → push to ghcr.io (tags via docker/metadata-action) → **Trivy scan of the pushed image by digest**; exposes the digest as output for deploy jobs |
| `ci-selftest.yml` | push/PR | The repo's own CI: actionlint, the custom Checkov check run against a fixture Dockerfile, and a self-call of `security.yml` to prove the wiring — an integration test for the pipelines |

## Security posture

- **Least privilege**: `permissions: {}` at workflow level, job-level minimal
  grants, only downgrades inside called workflows (GitHub enforces this).
  The one exception is documented in `build-push-ghcr.yml`: callers grant
  `packages: write` for push jobs, `packages: read` for the scan job.
- **Pinned supply chain**: every third-party action is pinned to a full SHA
  with its version in a comment; scanners are installed from versioned
  module paths (`gosec@v2.30.0`, `govulncheck@v1.9.0`, `actionlint@v1.7.12`).
- **Scan the artifact, not the intention**: the container scan targets the
  pushed image **by digest**, so it checks exactly what will be deployed
  even when a mutable tag has already moved on.
- **Reproducible base images**: a custom Checkov check (`CKV_DOCKERSEC_1`,
  `checkov/checks/`) fails any `FROM` not pinned by digest — a tag (even
  `node:26-slim`) can be re-pointed upstream, a digest can't. `scratch`,
  stage aliases and `--platform` are handled. Bypass a specific image with a
  comment line above the `FROM`:
  `# checkov:skip=CKV_DOCKERSEC_1: <reason>`
- **Convention over configuration**: stack detection means a new repo opts
  in by existing, not by editing a matrix.

## Adopting a new repo

```yaml
name: CI
on:
  push: { branches: [main] }
  pull_request:
  schedule:
    - cron: "30 4 * * 1"   # weekly security rescan: new CVEs arrive without code changes

concurrency:
  group: ci-${{ github.ref }}
  cancel-in-progress: ${{ github.event_name == 'pull_request' }}

jobs:
  security:
    uses: OWNER/devops-pipelines/.github/workflows/security.yml@v1
  ci:
    needs: security
    uses: OWNER/devops-pipelines/.github/workflows/ci-go.yml@v1
  image:
    needs: ci
    if: github.event_name == 'push'
    uses: OWNER/devops-pipelines/.github/workflows/build-push-ghcr.yml@v1
    permissions: { contents: read, packages: write }
```

Notes for callers:

- Triggers, branch filters and concurrency live in the caller — that's the
  only repo-specific part of the pipeline.
- Caller-level `env:` does **not** propagate into called workflows (GitHub
  behavior); the shared workflows carry their own.
- Caller jobs must grant what the called workflows keep: `packages: write`
  for the push job of `build-push-ghcr.yml`. GitHub fails the run at
  startup otherwise — called workflows can only downgrade permissions,
  never elevate.
- Gitleaks runs as a checksum-pinned binary (not the JS action): no PR
  REST calls, so it works identically on push, PR and schedule events.
- Pin `@v1` for automatic fixes, or a full SHA to freeze.
- A private, scheduled drift-check workflow (in a private infra repo) audits
  that every service repo still points at `@v1` and reports stragglers.
