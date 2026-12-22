# Tara hub contract

This file fixes names, shapes and rules shared by the hub, the widget, the model layer and the test kit. Change it before changing code that depends on it.

## 1. Packages and ownership

| Path | Responsibility |
| --- | --- |
| `tara/core/` | SQLite access, migrations, request guards, masking, secret scan, settings, clock. No imports from `shop`, `workapps`, `backend`, `simulator` or the older `tara/*.py` modules. |
| `tara/hub/` | Accounts, organisations, projects, tickets for staff, proposals, audit, alerts and the hub HTTP API under `/api`. |
| `tara/intake/` | Public reporting surface: loader script, frame, hosted report page, receipts, signed identity. |
| `tara/ai/` | Model routes, budgets, triage. |
| `tara/repo/` | Read-only repository snapshots, file policy, search, edit validation and patches. |
| `tara/analysis/` | The slow job that turns a problem into a proposal or a handoff. |
| `tara/server.py` | Entry point: `create_app()`. Combines hub and intake and starts the workers. |
| `hub/` | React and Vite staff interface. Build output `hub/dist`. |
| `widget/` | TypeScript loader and frame. Build output `widget/dist`. |
| `kit/` | One-command local test kit and its sample sites. |
| `tests/hub/` | Tests for everything above. |

`tara/` modules that existed before (`api.py`, `engine.py`, `ops.py`, `policy.py`, `scope.py`, `contracts.py`) belong to the practice portal. New packages must not import them. They stay untouched until the portal retires.

## 2. Settings

`tara.core.settings.Settings` is a frozen dataclass with `load(env=None)`.

| Variable | Default | Meaning |
| --- | --- | --- |
| `TARA_DATA_DIR` | `var/hub` | Holds `hub.db` and the generated `secret.key`. |
| `TARA_HUB_ORIGIN` | `http://localhost:8080` | Staff site. |
| `TARA_INTAKE_ORIGIN` | `http://127.0.0.1:8080` | Widget, frame, report page and receipts. Must differ from the hub origin in production. |
| `TARA_SECRET` | generated file | HMAC key for frame tokens. At least 32 characters when set. |
| `TARA_OPEN_SIGNUP` | `false` | When false, only the first account can sign up. Everyone else needs an invitation. |
| `TARA_TRIAGE_ROUTE` | `off` | `off`, `scripted`, `openrouter` or `local`. |
| `TARA_CLOUD_ROUTE` | `off` | Route used by projects with code access `cloud`: `off`, `scripted`, `tinfoil` or `openrouter-tee`. |
| `TARA_LOCAL_MODEL_URL` | `http://127.0.0.1:8081/v1` | OpenAI-compatible server for `local`. Loopback or private address only. |
| `TARA_LOCAL_MODEL` | `qwen4-35b-a3b` | Model name sent to the local server. |
| `OPENROUTER_API_KEY`, `TINFOIL_API_KEY` | empty | Server only. |
| `TARA_BUDGET_USD` | `2.50` | Total ceiling per UTC day for the whole server. |
| `TARA_LOCAL_REPOS` | empty | Directory. Local repositories must be inside it. Empty disables them. |
| `GITHUB_APP_ID`, `GITHUB_APP_SLUG`, `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET`, `GITHUB_PRIVATE_KEY_FILE` | empty | Read-only GitHub App. |
| `TARA_CLIENT_IP_HEADER` | empty | Header that the hosting proxy overwrites with the visitor address, for per-address limits. Railway: `X-Real-IP`. |
| `TARA_KIT` | `false` | Enables test mode labels and `/api/kit/*`. Refused unless both origins are loopback. |

A file named `STOP` in the data directory stops all model calls and code reads. `settings.stopped` reads it live.

## 3. Database

`tara/core/schema/001.sql` is the source of truth. `tara.core.db.Database(path)` opens it, applies numbered migrations in a transaction and gives `read()` and `write()` context managers. Reads use `query_only`. Times are Unix seconds (`REAL`). JSON columns hold compact UTF-8 JSON.

Rules:

1. Every staff query filters by `org_id` from the session membership **and** by the projects that membership may see. Never trust an id alone.
2. Not found and not allowed return the same 404.
3. `audit` rejects updates and deletes with triggers.
4. Code, file names, diffs and evidence are only in `signals`, `problems`, `jobs`, `proposals` and staff `events`. `tara/intake` never selects from `signals`, `jobs` or `proposals`.

## 4. States

Ticket `status`:

| Value | Reporter label | Meaning |
| --- | --- | --- |
| `received` | Diterima | Saved. Triage not finished. |
| `question` | Perlu satu jawaban | Saved. One optional follow-up question is waiting. |
| `explained` | Dijawab | A project note answers it. |
| `it` | Diperiksa petugas | Waiting for a person. |
| `code` | Perlu perbaikan | Linked problem needs a code change. |
| `fixing` | Sedang diperbaiki | A developer approved a proposal, or took the problem over manually. |
| `released` | Sudah dirilis | Waiting for "Sudah bisa?". |
| `verified` | Selesai | A reporter confirmed after release, or staff recorded a successful check with a note. |
| `unconfirmed` | Dirilis, belum dikonfirmasi | 14 days without an answer. |
| `closed` | Ditutup | Closed by staff with a reason. |

Problem `status`: `open`, `analysing`, `proposed`, `fixing`, `released`, `verified`, `closed`.

- `open -> analysing` when staff press "Cari penyebab di kode". Back to `open` when the job ends without a proposal.
- `proposed -> fixing` on approval. `proposed -> open` on rejection or when the proposal goes stale.
- `open|proposed|fixing -> released` when staff press "Tandai sudah dirilis". All linked tickets in `code|fixing|it` become `released`.
- A reporter "Ya" sets their ticket `verified`. The problem becomes `verified` when at least one linked ticket is verified and none is reopened.
- A reporter "Masih bermasalah", or a new report with the same signature after release, sets the problem back to `open`, increments `regressions`, and returns the affected ticket to `code`.
- An approval, a patch download, a merge or silence never sets `verified`.

Proposal `state`: `ready`, `approved`, `rejected`, `stale`.

Job `state`: `queued`, `running`, `done`, `failed`, `cancelled`. Job `kind`: `triage`, `analysis`.

## 5. Hub API

JSON only. Prefix `/api`. Session cookie `tara_hub`: HttpOnly, SameSite=Lax, Secure on HTTPS, path `/api`. Every non-GET request needs same-origin `Origin`/`Sec-Fetch-Site`, `Content-Type: application/json` and `X-CSRF-Token`. Errors: `{"detail": "<Indonesian sentence>"}`, optionally `"code"`.

Roles: `owner` (everything), `developer` (code routes and tickets), `it` (tickets and replies, no code). Owners can do developer and IT work.

### Session and accounts

| Method and path | Who | Body and result |
| --- | --- | --- |
| `GET /api/session` | anyone | `Session` or `{user: null, signup: bool, kit: bool}` |
| `POST /api/signup` | anyone while allowed | `{email,password,name,org}` -> `Session` |
| `POST /api/login` | anyone | `{email,password}` -> `Session` |
| `POST /api/logout` | user | `{}` |
| `POST /api/reauth` | user | `{password}` -> `{until}` valid 15 minutes |
| `POST /api/password` | user | `{current,password}`; ends other sessions |
| `POST /api/org` | user | `{org_id}` switch organisation -> `Session` |
| `GET /api/invites/{code}` | anyone | `{org,role,expires_at}` |
| `POST /api/invites/{code}/accept` | anyone | `{email,password,name}` or `{}` when signed in -> `Session` |
| `POST /api/resets/{code}` | anyone | `{password}` -> `Session` |

Anonymous `POST` requests use the same origin check and JSON rule but no CSRF token.

```ts
type Session = {
  user: { id: string; name: string; email: string }
  org: { id: string; name: string }
  orgs: { id: string; name: string; role: Role }[]
  role: "owner" | "developer" | "it"
  csrf: string
  reauth_until: string | null
  kit: boolean
  intake_origin: string
  models: { triage: string; cloud: string; local: boolean; stopped: boolean }
  github: { configured: boolean; install_url: string | null }
}
```

### Team

| Method and path | Who | Result |
| --- | --- | --- |
| `GET /api/team` | any | `{members: Member[], invites: Invite[]}` (invites only for owners) |
| `POST /api/team/invites` | owner | `{role, projects: string[] \| null}` -> `{code, url, expires_at}`. Single use, 72 hours. `null` means all projects. |
| `DELETE /api/team/invites/{id}` | owner | `{}` |
| `PATCH /api/team/{user_id}` | owner | `{role?, projects?}`. The last owner cannot be demoted. |
| `DELETE /api/team/{user_id}` | owner | Ends that person's sessions in this organisation. |
| `POST /api/team/{user_id}/reset` | owner | `{url, expires_at}` single use, 24 hours. Refused when the user belongs to another organisation too. |

`Member = {id,name,email,role,projects: string[]|null,you: boolean}`

### Projects

| Method and path | Who | Result |
| --- | --- | --- |
| `GET /api/projects` | any | `ProjectSummary[]` |
| `POST /api/projects` | owner | `{name, origin}` -> `Project` |
| `GET /api/projects/{id}` | any | `Project` (secrets only for owners) |
| `PATCH /api/projects/{id}` | owner | any of `{name, contact_id, ticket_cap, budget_usd, code_access, capture_errors}` |
| `DELETE /api/projects/{id}` | owner, reauth | `{confirm: name}`; removes all its data |
| `POST /api/projects/{id}/origins` | owner | `{origin}` -> `string[]` |
| `DELETE /api/projects/{id}/origins` | owner | `{origin}` -> `string[]` |
| `POST /api/projects/{id}/key` | owner, reauth | `{action:"rotate"\|"disable"\|"enable"}` -> `Project` |
| `POST /api/projects/{id}/identity` | owner, reauth | `{action:"rotate"\|"disable"}` -> `{secret: string \| null}` shown once |
| `POST /api/projects/{id}/check` | owner, developer | `{}` -> `{url, code}`; `url` is the first origin with `?tara_check=<code>` |
| `GET /api/projects/{id}/install` | any | `Install` |
| `GET/POST /api/projects/{id}/notes`, `PATCH/DELETE /api/projects/{id}/notes/{note_id}` | owner, developer, it | `Note = {id,title,body,updated_at}`; at most 30; title 3-120, body 3-800 |
| `POST /api/projects/{id}/alert` | owner | `{url: string\|null}`; only `https://hooks.slack.com/services/...` or `https://discord.com/api/webhooks/...`. Sends nothing by itself. |
| `POST /api/projects/{id}/alert/test` | owner | `{ok}` |

```ts
type ProjectSummary = { id: string; name: string; sample: boolean; status: "waiting" | "connected" | "disabled";
  unread: number; open: number; proposals: number; last_report_at: string | null; origins: string[] }
type Project = ProjectSummary & { site_key: string; snippet: string; report_url: string; contact: {id:string; name:string};
  ticket_cap: number; budget_usd: number; spent_today_usd: number; code_access: "off" | "local" | "cloud";
  capture_errors: boolean; identity_enabled: boolean; alert_host: string | null; repo: Repo | null; created_at: string }
type Install = { script: Step; origin: Step; report: Step; identity: Step; refused: { origin: string; at: string } | null; checked_at: string|null }
type Step = { ok: boolean; at: string | null }
type Repo = { kind: "github" | "local" | "sample"; name: string; branch: string; connected_at: string }
```

`status` is `connected` once the script and an accepted origin were seen.

### Repository connection

| Method and path | Who | Result |
| --- | --- | --- |
| `POST /api/projects/{id}/repo/local` | owner, reauth | `{path, branch}`; `path` relative to `TARA_LOCAL_REPOS` -> `Project` |
| `POST /api/projects/{id}/repo/github` | owner, reauth | `{}` -> `{url}`; starts installation with a one-time `state` bound to the session and project |
| `GET /api/github/callback` | owner session | Verifies `state`, exchanges `code`, confirms the user can access `installation_id`, then redirects to `/#/situs/{id}/kode?pilih=1` |
| `GET /api/projects/{id}/repo/choices` | owner | `{repos: {id:number; name:string; branch:string}[]}` from the verified installation |
| `POST /api/projects/{id}/repo/select` | owner, reauth | `{repo_id, branch}` -> `Project` |
| `DELETE /api/projects/{id}/repo` | owner | Disconnects and sets code access to `off` |

Turning `code_access` on needs a connected repository and a recent reauth.

### Tickets and problems

| Method and path | Who | Result |
| --- | --- | --- |
| `GET /api/tickets?project=&status=&q=&before=` | any | `{items: TicketRow[], next: string \| null}`; 50 per page; `status` is `todo`, `waiting`, `done` or empty |
| `GET /api/tickets/{id}` | any | `TicketDetail`; marks it read |
| `POST /api/tickets/{id}/reply` | any | `{body}` visible to the reporter |
| `POST /api/tickets/{id}/note` | any | `{body}` staff only |
| `POST /api/tickets/{id}/route` | any | `{to:"it"\|"code"\|"explained", note_id?, body?}`; `code` creates or links a problem; `explained` needs `note_id` or `body` |
| `POST /api/tickets/{id}/close` | any | `{reason}` 3-300 characters, visible to the reporter |
| `POST /api/tickets/{id}/link` | owner, developer | `{problem_id}` same project only |
| `GET /api/problems/{id}` | owner, developer | `ProblemDetail` |
| `POST /api/problems/{id}/traceback` | owner, developer | `{text}` up to 20,000 characters; masked and secret-scanned before storage |
| `POST /api/problems/{id}/analyse` | owner, developer | `{instruction?}` up to 500 characters -> `Job` |
| `POST /api/problems/{id}/take` | owner, developer | `{}` manual work without a proposal: `open -> fixing` |
| `POST /api/problems/{id}/release` | owner, developer | `{version?}` up to 60 characters |
| `POST /api/problems/{id}/verify` | owner, developer | `{note}` 10-500 characters, describes a successful check after release |
| `POST /api/jobs/{id}/cancel` | owner, developer | `Job` |
| `GET /api/proposals/{id}` | owner, developer | `Proposal` |
| `POST /api/proposals/{id}/approve` | owner, developer, reauth | `{diff_hash, base_commit}` -> `Proposal`; 409 `stale` when either differs or a touched file changed |
| `POST /api/proposals/{id}/reject` | owner, developer | `{reason}` 3-500 characters |
| `GET /api/proposals/{id}/patch` | owner, developer | `text/x-diff` download. Only after approval. |
| `GET /api/activity?before=` | owner | `{items: Audit[], next}` |

```ts
type TicketRow = { id: string; project: {id:string;name:string}; message: string; status: TicketStatus; unread: boolean;
  verified_identity: boolean; page: string | null; problem_id: string | null; test: boolean; created_at: string; updated_at: string }
type TicketDetail = TicketRow & { masked: string[]; reporter: { name: string | null; contact: string | null; verified: boolean };
  signals: Signals | null; reason: string | null; question: { key: string; answer: string | null } | null;
  similar: { id: string; title: string } | null; timeline: Event[]; problem: ProblemCard | null; outcome_note: string | null }
type Signals = { page: string; title: string | null; browser: string; viewport: string; locale: string; release: string | null;
  errors: { message: string; stack: string | null; at: string }[];
  requests: { method: string; path: string; status: number; at: string }[] }
type Event = { at: string; kind: string; actor: string; text: string; public: boolean }
type ProblemCard = { id: string; title: string; status: ProblemStatus; reports: number; proposal_id: string | null }
type ProblemDetail = ProblemCard & { project: {id:string;name:string}; signature: string | null; regressions: number;
  tickets: TicketRow[]; traceback: string | null; job: Job | null; proposal: Proposal | null; history: ProposalCard[];
  handoff: Handoff | null; can_analyse: { ok: boolean; reason: string | null }; released: { at: string; version: string | null; by: string } | null;
  timeline: Event[] }
type Job = { id: string; kind: string; state: JobState; stage: string; started_at: string | null; elapsed: number; error: string | null }
type Citation = { path: string; line: number; signal: string; snippet: string }
type Proposal = { id: string; problem_id: string; state: ProposalState; summary: string; reason: string; confidence: "low"|"medium"|"high";
  base_commit: string; branch: string; diff: string; diff_hash: string; files: { path: string; added: number; removed: number; sensitive: boolean }[];
  citations: Citation[]; tests: string[]; files_read: string[]; model: string; processor: string; scripted: boolean;
  created_at: string; decided: { by: string; at: string; reason: string | null } | null }
type ProposalCard = { id: string; state: ProposalState; summary: string; created_at: string }
type Handoff = { summary: string; checked: string[]; files_read: string[]; citations: Citation[]; at: string }
type Audit = { at: string; actor: string; action: string; target: string; detail: string }
```

An `it` member receives `TicketDetail` with `problem` limited to `id`, `status` and `reports`; `title`, `proposal_id`, stacks (`errors[].stack`) are null.

## 6. Public intake

Routes on the intake origin. No cookies are read or set. `Referrer-Policy: no-referrer`, `Cache-Control: no-store` except versioned scripts.

| Path | Purpose |
| --- | --- |
| `GET /widget/v1.js`, `GET /widget/<version>.js` | Loader. The versioned file is immutable and has a published integrity hash at `/widget/integrity.json`. |
| `GET /frame/{site_key}` | Form inside an iframe. `frame-ancestors` lists the project's origins. An unlisted `Referer` origin gets a small explanatory page and is recorded as refused. |
| `GET /r/{site_key}` | Hosted report page for when the site is down. |
| `GET /t/` | Receipt page. The receipt is in the URL fragment. |
| `GET /sample/{site_key}` | Built-in sample shop for `sample` projects. |
| `POST /intake/{site_key}/seen` | `{token, check?}` records the script and origin |
| `POST /intake/{site_key}/reports` | `{token, nonce, message, contact?, name?, signals?, identity?, test?}` -> 201 `{receipt, ticket: ReporterTicket}` |
| `POST /intake/{site_key}/mine` | `{token, identity}` -> `ReporterTicket[]` |
| `POST /intake/receipts/read` | `{receipt}` -> `ReporterTicket` |
| `POST /intake/receipts/answer` | `{receipt, answer}` |
| `POST /intake/receipts/confirm` | `{receipt, works: boolean, detail?}` |
| `POST /intake/receipts/reply` | `{receipt, body}` |

```ts
type ReporterTicket = { id: string; site: string; message: string; masked: string[]; status: string; label: string;
  answer: string; contact_name: string; question: { key: string; text: string; options: {value:string;label:string}[] } | null;
  can_confirm: boolean; replies: { from: "you" | "team"; body: string; at: string }[]; test: boolean; created_at: string; updated_at: string }
```

`ReporterTicket` is built by its own function from an explicit column list. `answer` is a server template, a project note quoted verbatim, or a staff message. Model text never reaches it.

**Frame token.** `base64url(json{k,o,e,n}) . base64url(hmac)`; `k` site key, `o` page origin or `hosted`, `e` expiry (2 hours). It ties a submission to the origin the server saw. It is not authentication.

**Identity token.** HS256 JWT signed by the host's server. Header `alg` must be `HS256`. Claims: `aud` = site key, `sub` 1-128 characters, `iat`, `exp` at most 10 minutes after `iat`, optional `name`. 60 seconds of clock tolerance.

**Loader and frame messages.** `{source:"tara", v:1, type, ...}`. Loader to frame: `init {signals, identity?, check?, page_origin}`, `identity {token}`. Frame to loader: `ready`, `need-identity`, `close`, `sent {id}`, `resize {height}`. Both sides check `event.origin` and `event.source`. Neither uses `*` as a target.

**Signals.** At most 5 errors (message 300, stack 2,000 characters) and 10 failed requests (status 0 or at least 400). Query strings and fragments are removed. Path segments that are numeric, longer than 24 characters, contain `@`, or look like an identifier become `:id`. The browser does this first and the server repeats it. Never collected: headers, bodies, cookies, storage, input values, page text, console arguments.

**Limits.** 32 KB body, message 3-2,000 characters. Per key: 30 reports a minute. Per address: 10 a minute. Per project: `ticket_cap` a day (default 200). Above a limit the answer is 429 with a plain sentence. One project's limit never affects another project.

**Masking.** `tara.core.text.mask(text) -> (masked, kinds)`. Kinds: `email`, `tautan`, `nomor`, `rahasia`. A report is masked and accepted. It is refused only when nothing is left.

**Follow-up question.** At most one per ticket, chosen from fixed keys: `what_happened` (Tidak terjadi apa-apa, Muncul pesan error, Datanya salah), `where` (free text, 120), `when` (Baru sekali, Setiap kali, Kadang-kadang). Always skippable.

## 7. Model layer

```python
class Route(Protocol):
    name: str            # "openrouter", "tinfoil", "openrouter-tee", "local", "scripted"
    processor: str       # shown to people, e.g. "Relace melalui OpenRouter"
    external: bool
    def complete(self, task: str, system: str, data: dict, schema: type[BaseModel], *, limits: Limits) -> Reply: ...
```

`tara.ai.models.Models(settings, db)` offers `triage()`, `code(access)` and `run(route, *, project_id, task, system, data, schema)`. `run` checks `STOP`, scans the exact outgoing payload for secrets, reserves cost in `calls`, calls once and settles. Unknown cost keeps the full reservation. There is no fallback to another route. Errors are `ModelError(code)` with `off`, `stopped`, `budget`, `unavailable`, `invalid`, `secret`, `too_long`.

**Triage** (`tara.ai.triage`). Input: masked message, page path, errors without stacks, failed requests, note titles and bodies, open problem titles. Output schema:

```python
class Triage(BaseModel):
    outcome: Literal["explain", "code", "it", "question"]
    note: str | None          # must be one of the supplied note ids when outcome is "explain"
    question: Literal["what_happened", "where", "when"] | None
    title: str                # 5-90 characters, staff only
    reason: str               # up to 300 characters, staff only
    same_as: str | None       # supplied problem id, shown to staff as a suggestion only
```

- `explain` without a valid note becomes `it`. `explain` is also refused, and becomes `it`, when signals contain a 5xx response or an uncaught error.
- `question` is allowed once and only when there are no useful signals.
- Triage finishes in 60 seconds or the ticket goes to `it` with the reason. Every model error goes to `it`.

**Signature.** From signals only: the first failed request with status 5xx or 4xx other than 401, 403, 404, 409, 422 and 429 gives `METHOD path status`; otherwise the first uncaught error gives its normalised message plus top frame path without line numbers. Same project and signature means the same problem. No signature means a new problem. Similar wording is only a suggestion.

## 8. Repository layer

```python
class Snapshot(Protocol):
    commit: str
    branch: str
    def files(self) -> list[Entry]          # path, size, blob; already filtered by policy.readable
    def read(self, path: str) -> str        # utf-8 text only, at most 200 KB
class Source(Protocol):
    def snapshot(self, commit: str | None = None) -> Snapshot
    def blobs(self, paths: list[str]) -> tuple[str, dict[str, str | None]]   # head commit, blob ids now
def open_source(settings, project_id, repo_row) -> Source                    # checks STOP and code_access
```

Read policy (`tara.repo.policy.readable`): never `.env*`, key and certificate files, credential files, dumps, databases, archives, binaries, minified bundles, source maps, `node_modules`, build output, symlinks or submodules. Paths must be normalised, relative and inside the repository.

Change policy (`tara.repo.policy.changeable`): readable **and** not `.github/`, CI and deployment files, dependency manifests, lockfiles, `CODEOWNERS`, git hooks or licence files. At most 5 files and 200 changed lines. New files are not allowed in version 1. Files whose path or content concerns authentication, payment, permissions, cryptography or sessions are marked `sensitive`.

Edits arrive as `{path, find, replace}`. `find` must occur exactly once in the pinned file. The server builds the unified diff and verifies that applying it gives the edited text. Python files must still parse, and JSON files must still load. `diff_hash = sha256(base_commit + "\n" + diff)`.

**Analysis** (`tara.analysis.run`). One repository, one commit, no tools, no network for the model. Steps with visible stages: `Membaca daftar berkas`, `Mencari bagian terkait`, `Memeriksa kode`, `Menyusun usulan`, `Memvalidasi usulan`.

1. Rank files from signals: route path segments, stack file names, error text, the pasted traceback, message words.
2. Model call 1 receives the evidence, a bounded file list and search hits. It returns up to 8 paths to read.
3. The server reads allowed files (90 KB in total) and scans them for secrets. A file with a hit is left out and named in the result without the value.
4. Model call 2 returns `{verdict:"fix"|"cause"|"not_found"|"expected", summary, reason, confidence, citations[], edits[], tests[]}`.
5. Every citation must match a real line. A `fix` needs a citation tied to a supplied signal, otherwise it becomes a handoff. Invalid edits get one retry with the validation error, then become a handoff.

One analysis per problem at a time. At most 3 waiting proposals per project. Leases are renewed between steps. Hard limit: 10 minutes.

Approval checks role, reauth, `diff_hash`, `base_commit` and that every touched file still has the same blob on the branch.

## 9. Wiring

`tara.core.context.Context` carries settings, database, clock, models, `open_source` and the GitHub client.

| Function | Owner | Use |
| --- | --- | --- |
| `tara.hub.api.build(ctx) -> APIRouter` | hub | All `/api` routes |
| `tara.hub.samples.create(db, now, org_id, user_id) -> project_id` | hub | Sample project with one finished example ticket, called in the sign-up transaction |
| `tara.intake.api.build(ctx) -> APIRouter` | intake | All routes in section 6 |
| `tara.ai.models.Models(settings, db, clock)` | ai | Routes and budgets |
| `tara.ai.triage.handle(ctx, job)`, `failed(db, job, message)` | ai | Triage worker |
| `tara.repo.sources.open_source(ctx, project_id) -> Source` | repo | Snapshots |
| `tara.repo.github.GitHub(settings, transport=None)` | repo | `install_url(state)`, `installation_repos(code, installation_id) -> list[dict]`, `source(installation_id, repo_id, branch)` |
| `tara.analysis.run.handle(ctx, job)`, `failed(db, job, message)` | repo | Analysis worker |
| `tara.server.create_app(settings=None, *, clock=time.time, background=None)` | integration | ASGI application that dispatches by `Host` |

**Sample shop.** `tara/repo/sample/repo/` is the sample project's repository. Its `src/checkout.js` contains the bug that the page at `/sample/{site_key}` really runs, from `/sample/{site_key}/checkout.js`. `tara/repo/sample/fixed/checkout.js` is served instead once a problem in that project is `released` or `verified`. The snapshot commit is a hash of the file contents.

**Scripted answers.** `tara/repo/sample/answers.json` and any `answers.json` files in `TARA_SCRIPTS` (a directory list, kit only) hold `[{"id", "find", "select": [paths], "diagnosis": {...}}]`. The scripted route returns the entry whose `find` text occurs in the supplied files.

## 10. Test kit

`kit/start.ps1` starts everything on one computer: hub `http://localhost:8080`, intake `http://127.0.0.1:8080`, shop A `:5101`, office site B `:5102`, unlisted site C `:5103`. Seeded accounts and generated passwords are written to `var/kit/accounts.txt`. `-Reset` recreates only `var/kit`. `/api/kit/state` and `/api/kit/action` drive the test panel: `release_fix`, `change_code`, `model_down` and `model_up`. Every scripted answer is labelled in the interface.
