# Tara architecture

One Python service, one SQLite file and two web origins. The staff site and the public reporting surface are deliberately separate.

```mermaid
flowchart LR
    R[Reporter] --> S[Customer website]
    S --> L[Loader script]
    L --> F[Frame on the intake origin]
    R -. site is down .-> H[Hosted report page]
    F --> I[Intake API]
    H --> I
    I --> D[(hub.db)]
    D --> T[Triage worker]
    T -. masked text .-> M[Triage route]
    P[Owner, IT, developer] --> U[Hub on the staff origin]
    U --> A[Hub API]
    A --> D
    A -- staff start --> C[Analysis worker]
    C --> G[Read-only repository at one commit]
    C -. scanned source .-> K[Code route chosen per project]
    C --> D
    A --> X[Approved patch download]
```

## Boundaries

| Boundary | Rule |
| --- | --- |
| Customer page to frame | The loader draws a button and opens an iframe. It holds no secret and makes no request itself. |
| Intake to hub | Different origins. Intake reads no cookies and cannot read evidence, jobs or proposals. |
| Hub to data | Organisation and visible projects come from the session membership on every query. |
| Server to model | The exact payload is scanned for secrets. Cost is reserved first. No fallback to another provider. |
| Model to repository | None. The server chooses the repository and commit, reads allowed files and validates returned edits. |
| Proposal to production | A person approves a diff hash, downloads the patch and applies it with their own process. |

## Flow of one report

1. The loader keeps the last few errors and failed requests in memory, without bodies, headers or query strings.
2. The frame submits the message and those signals. Intake masks and stores them, returns a receipt and queues triage.
3. Triage computes a signature, asks the model for one of four outcomes and applies server rules. Failure sends the ticket to the project contact.
4. A developer opens the problem and starts the code analysis. The worker selects files, checks them for secrets, asks for a cause with edits, and validates citations and edits against the pinned commit.
5. Approval re-checks role, recent password, diff hash and the current state of every touched file.
6. After release, reporters are asked whether it works. A no, or the same signature again, reopens the problem.

`tara/core/flow.py` owns every status change. `tara/core/jobs.py` owns leases and cancellation. Exact names, states and shapes are in [the contract](docs/CONTRACT.md).

## Model routes

| Route | Use | Who can read the content |
| --- | --- | --- |
| `openrouter` | Triage of masked text | OpenRouter and Relace, under no-retention and no-training terms |
| `openrouter-tee` | Code | OpenRouter in transit and an attested Tinfoil enclave |
| `tinfoil` | Code | The attested Tinfoil enclave |
| `local` | Triage or code | Nobody outside the owner's network. See [the setup](docs/Local_Model.md) |
| `scripted` | Local tests only | Nobody. Answers are fixed and labelled |

## Storage and operation

`hub.db` uses WAL, foreign keys and numbered migrations. The service runs as one process because workers and SQLite share it. Back up the data directory with SQLite's backup command. A `STOP` file in that directory halts model calls and code reads while reports continue to arrive.

The practice portal (`tara/api.py`, `workapps/`, `portal/`) and the Sela shop remain a separate application started from `shop.main`. Sela can load the Tara widget like any other website.
