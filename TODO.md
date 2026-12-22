# Tara delivery status

Reviewed on 20 December 2026 UTC. The public practice service contains the portal, two practice applications and the Sela store.

| Outcome | Acceptance evidence |
| --- | --- |
| Recognize software incidents in plain language | [Local rules](reports/tara-mock-r5.json) and [OpenRouter with DeepSeek](reports/tara-live-r5.json) matched the expected result on 40 of 40 cases each. Unfamiliar symptoms can go to IT. |
| Verify a change for the whole affected workspace | The [regression run](reports/tara-regression.json) compared 3,600 new rows after restart. The old CSV writer failed on 3,441. The new writer preserved every field. Thirty groups of four concurrent reports produced thirty changes. |
| Preserve the original submission | An HTTP 422 caused no save. The HTTP 500 after a valid submission left one saved record and an open developer ticket. [Local operator rehearsal](reports/tara-portal-video.json) verified the reviewed candidate, original reference and one new request. |
| Keep the store separate | [25 technical intake cases](reports/sela-technical-openrouter-r4.json) passed on a repeated live inference run. [Seven saved orders](reports/sela-railway-r5.json) showed their committed history. Shopping requests do not enter the technical queue. |
| Block a return of the defect | [Staged runtime](reports/tara-release.json) passed with 36 saved requests across 12 people. [Negative tests](reports/tara-prevention.json) rejected a false ready state, a large-file regression and a defect specific to new submissions. |
| Verify distribution | [396 automated tests](reports/tara-tests.json), the [portal](portal/QA.md) and [Sela](storefront/QA.md) cover behavior, access and browser flows. See [the evaluation procedure](skills/tara-evaluation/SKILL.md). |
| Publish a working practice environment | [Railway check](reports/tara-railway-r5.json) verified two reporters, one shared change, three periods, stale download rejection, a private handoff and rejected cross-user access. The last reviewed deployment is `8321133e-20b2-42b1-8280-05111c5630bd`. |
| Show Tara’s decisions | [Indonesian](launch/TARA-ID.mp4) and [English](launch/TARA-EN.mp4) motion graphics include narration. A separate [local screen recording](launch/TARA-Portal.mp4) demonstrates the reviewed developer procedure. |
| Supply the handover | [User guide](output/pdf/User_Guide.pdf), [architecture](output/pdf/Arsitektur_Tara.pdf), [evaluation](output/pdf/Testing_Evaluation_Report.pdf) and [operator instructions](docs/Jira.md). The separate [Blender setup](docs/Blender-MCP.md) is optional. |

## Boundaries and remaining external work

- **Jira Cloud.** The connector and outbox passed local tests. No authorized live destination is configured. The server retains the developer problem for review. Once a destination is provided, run the read-only preflight. Confirm the intended test project and authorization before publishing a single reviewed problem and checking its receipt.
- **Production use.** Each practice workspace intentionally starts on isolated failing versions. The first release affects only that workspace. Connecting a company’s own application requires an adapter, an owner, grants and tests. The current host trusts its operators. A company rollout needs identity, retention, approval history, monitoring and recovery arrangements.
- **Evidence.** These are synthetic cases and a single service deployment. Report actual recurrence per application version over time before claiming a business benefit. The films and local exercise do not prove autonomous repair of arbitrary code.

Follow [WORKFLOW.md](WORKFLOW.md) for changes. The project owner controls Git operations.
