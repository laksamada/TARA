# Tara architecture

A report belongs to one person. A confirmed problem belongs to one workspace, application, integration release and defect fingerprint. A fix changes the application path that produced the failure.

## Runtime map

```mermaid
flowchart LR
    A[Employee] --> B["/tara/"]
    B --> C[FastAPI intake]
    C --> D[(tara.db)]
    D --> E[Ticket worker]
    E --> F[Bound checks]
    F --> G[Report exporter]
    F --> H[Document form]
    E --> I[Decision policy]
    I -. filtered facts .-> J[OpenRouter]
    I --> K[Approved CSV writer]
    K --> L[Read back and compare]
    L --> D
    I --> M[IT or developer queue]
    M --> N[Trusted operator]
    N --> O[(jira.db)]
    O -. authorized publication .-> P[Jira Cloud]
    S[Sela] --> T[Technical reports]
    T --> M
```

The deployment runs one FastAPI service, one worker loop per queue and one mounted directory. The service serves `portal/dist` before `storefront/out`. An outage in a separately connected application can be reported through the portal. Hosting the sample applications and portal together leaves a common failure domain.

## Decisions

| Step | Implementation | Required evidence |
| --- | --- | --- |
| Intake | `tara/api.py`, `tara/scope.py` | Same-origin session, CSRF on writes, known project, permitted reference and a software symptom. |
| Ownership | `tara/engine.py` | A ticket belongs to both the reporting space and its workspace. A collision on a request ID with different input fails. |
| Inspection | `tara/policy.py`, `workapps/` | The connector must recognize a relevant symptom and hold each read permission. A configured model can defer to IT. |
| Correlation | `Engine.link` | The SQLite uniqueness constraint covers workspace, project, connector release and reproduced fingerprint. Similar wording alone cannot merge tickets. |
| Decision | `Engine.investigate` | The service compares the proposed action with the reviewed operation, assigned team, current profile, evidence and write switch. |
| Verification | `Engine.verify` | A verified result must reference the same operation on the same problem. The application checks the actual output and new inputs. |
| Human handoff | `tara/ops.py` | A trusted operator can inspect a TA ticket or review a PB problem. A developer comparison reads pinned sources. Publication and promotion are separate commands. |

## CSV correction

The writer in `workapps/writers.py` originally joined fields with commas. Some names create extra columns, break records or lose leading quotation marks. A strict parse must reconstruct every source field. A malformed input schema stops the change.

1. `Reports.context` binds the reported release, period and digest of the source. The connector isolates a failing row, neutralizes its CSV characters and checks individual triggers. The ticket shows an example with synthetic values.
2. `workapps/review.py` verifies the approved implementations. The candidate uses `csv.writer`. It must preserve the current rows and pass six regression cases.
3. The worker reserves one operation per problem before applying it. Workers can diagnose concurrently. A short in-process lock serializes reservation and activation. The application transaction checks the active version, snapshot, operation and grants again.
4. The application changes the writer used for future exports in that workspace. The source rows remain unchanged. No stored availability flag exists. Each download regenerates the CSV and checks its content.
5. The worker rereads the file, tests a different period and records verification. After interruption, a reserved operation resumes with verification only. An unverifiable outcome stays with IT. An old browser’s period cannot silently download another period’s bytes.

A report submitted after the fix describes a new symptom. The previous successful change alone cannot close it. The [regression test](scripts/check_regression.py) uses independent reading of 3,600 rows and four concurrent reporters per workspace.

### Before uploading a release

`scripts/release.py` starts a separate Python process with imports bound to the staged application. It runs tests against temporary databases without deployment credentials. A failed test stops the command before it returns an upload path. The [staged test record](reports/tara-release.json) includes the checksum and results. This safeguard applies to the documented release path. Manual uploads can bypass it.

`scripts/check_prevention.py` first checks the untouched build, then creates three disposable copies. The first displays a false availability message, the second corrupts only larger exports and the third uses the old confirmation path on new submissions. Each must fail with its own expected reason. See [the rejection record](reports/tara-prevention.json).

## Confirmation defect

The form records a missing selection as HTTP 422 without a submission. A valid request commits once, then the old confirmation accesses `ticket_id` while the response contains `request_id`. A scoped query confirms the original save. The connector reproduces the failure on synthetic data. The runtime has read permission only.

The CLI can compare the reviewed candidate with the failing function. A human-approved change reference, pinned release and passing tests are required for `release-forms`. The transaction checks saved requests, submission counts and a new reference. A successful handoff alone leaves the ticket open. The demo checks the format of the approval reference and trusts host access. It has no connection to a corporate approval registry.

## Storage and dependencies

| File under `DATA_DIR` | Data and ownership |
| --- | --- |
| `tara.db` | Private spaces, one-use invitations, tickets, leases, problem fingerprints and operations. |
| `reports.db` | One current period per workspace, source rows, selected writer and change receipt. |
| `forms.db` | Form versions, per-person submissions and confirmation events. |
| `sela.db` | Store users, carts, favorites, products, orders and event history. The server blocks contradictory history. |
| `conversations.db` | Private Sela technical threads, observed evidence, follow-up and staff review. |
| `jira.db` | Destination-bound outbox, delivery state and acknowledged issue keys. |
| `usage.db` | Inference reservations, token counts and reported cost. |

The gateway sends filtered symptom words and named facts to DeepSeek through OpenRouter. Raw source, SQL rows, names, order IDs and report text stay outside the prompt. The word filter can lose context. Provider failures go to review. Sela’s model may only ask for one detail or refer a report to IT. The server owns inventory and order evidence.

## Connecting another application

1. Define a `Profile` in `tara/contracts.py` with an application key, owner, release, workflow, checks and minimum grants. Register the server-side adapter with the engine in `tara/api.py`. Add its display metadata to the portal. Map reporter identity to the company’s own authorization system.
2. Implement `provision` for workspace setup, `relevant` for symptom matching and `diagnose` for bounded observations. Bind every read to the authorized target. If a source cannot be read safely, report uncertainty. Use fixed operations with bound parameters.
3. Start with read access. A write path also needs `context`, an approved procedure, idempotency, drift checks and independent `verify`. Exercise a failing release, a successful control, different inputs, a restart, duplicate reports and revoked grants.
4. Add any developer publication template and reviewed comparison explicitly. Keep a general IT route available when evidence is absent. Never grant a model free-form database, repository or shell access.

For a company deployment, add enterprise authentication, retention controls, independent monitoring, backups, an auditable change approval service and workload tests. The public workspace and its single-host concurrency checks do not establish those guarantees.

[Indonesian architecture guide](output/pdf/Arsitektur_Tara.pdf) · [Product scope](PRD.md) · [Jira](docs/Jira.md)
