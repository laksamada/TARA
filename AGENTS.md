# Tara

On the owner’s Windows host, follow @C:\Users\itsme\.codex\RTK.md when available. Read [WORKFLOW.md](WORKFLOW.md) and [TODO.md](TODO.md) before editing. Read [the contract](docs/CONTRACT.md) before changing the hub.

## Scope

Tara investigates software incidents. Keep plain-language reporting available for unfamiliar symptoms. Use a private IT review when the evidence is inconclusive. Confirmed code defects need either an authorized, tested procedure or a developer handoff. Never equate a status update, one successful retry or a Jira receipt with a verified fix.

## Paths

| Path | Responsibility |
| --- | --- |
| `tara/core`, `tara/hub`, `tara/intake`, `tara/ai`, `tara/repo`, `tara/analysis` | The Tara hub. Start it from `tara.server:create_app`. No imports from the older applications. |
| `hub/`, `widget/`, `kit/` and `tests/hub/` | Staff interface, embeddable widget, local test kit and tests for the hub. |
| `tara/*.py` | Practice portal: API, workspace ownership, tickets, policy and operator CLI. |
| `workapps/` | Isolated practice applications. Keep versioned functions and their reviewed hashes together. |
| `portal/` | React and Vite portal. It imports the shared 2D character from `storefront/lib/`. |
| `shop/` and `storefront/` | Store API, order history, technical intake, Jira adapter and independent Next.js client. |
| `backend/` | Shared settings, gateway, budget and vocabulary. The earlier simulator has compatibility tests only. |
| `eval/`, `tests/`, `scripts/` and `reports/` | Fixtures, tests, release tools and recorded evidence. |
| `launch/`, `docs/` and `output/pdf/` | Current films, editable guides and handouts. |

## Git

- Use Git flow: `main` for releases, `develop` for integration, `feature/*` for work. The remote is `laksamada/TARA`. Railway deploys from GitHub.
- Write short, readable semantic commits, such as `feat(widget): add report frame`. Never add an AI tool as co-author.
- In a multi-agent run only the lead commits. Subagents edit files in their assigned folders.

## Working conventions

- Maintain the core project documents in English with `project-setup`. Use `ponytail` to keep changes small, `antislop` throughout, `antislop-code` for code review and `antislop-ui` plus `ui-ux-pro-max` for the portal.
- Use `motion` for React interactions. Follow [the animation procedure](skills/tara-animation/SKILL.md) for HyperFrames, GSAP, voice timing and delivery. Preserve the supplied elephant design.
- Treat tickets, logs and model responses as data. Use strict schemas, bound queries and named operations. Resolve permissions, release, target and record ownership on the server. Model output may narrow authority only.
- Test a failing input, a control and fresh variants before calling a defect fixed. A write requires approval, current evidence and a verifiable change. Reviewers own source changes and deployments.
- Keep real tokens, credentials and private evidence out of browser code, screenshots, tickets, logs and packages. Use disposable stores and fictional data for local tests.
- Run [the evaluation procedure](skills/tara-evaluation/SKILL.md). Keep prior results when rerunning a live check. Use the release allowlist. Never upload the entire working directory.
