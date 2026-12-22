// Shapes and paths follow docs/CONTRACT.md section 5.
export type Role = "owner" | "developer" | "it"
export type TicketStatus = "received" | "question" | "explained" | "it" | "code" | "fixing" | "released"
  | "verified" | "unconfirmed" | "closed"
export type ProblemStatus = "open" | "analysing" | "proposed" | "fixing" | "released" | "verified" | "closed"
export type JobState = "queued" | "running" | "done" | "failed" | "cancelled"
export type ProposalState = "ready" | "approved" | "rejected" | "stale"
export type CodeAccess = "off" | "local" | "cloud"
export type Named = { id: string; name: string }

export type Session = {
  user: { id: string; name: string; email: string }
  org: Named
  orgs: { id: string; name: string; role: Role }[]
  role: Role
  csrf: string
  reauth_until: string | null
  kit: boolean
  intake_origin: string
  local_repos: boolean
  models: { triage: string; cloud: string; local: boolean; stopped: boolean }
  github: { configured: boolean; install_url: string | null }
}
export type Guest = { user: null; signup: boolean; kit: boolean }

export type Member = { id: string; name: string; email: string; role: Role; projects: string[] | null; you: boolean }
export type Invite = { id: string; role: Role; projects: string[] | null; expires_at: string }
export type Team = { members: Member[]; invites?: Invite[] }

export type ProjectSummary = {
  id: string; name: string; sample: boolean; status: "waiting" | "connected" | "disabled"
  unread: number; open: number; proposals: number; last_report_at: string | null; origins: string[]
}
export type Repo = { kind: "github" | "local" | "sample"; name: string; branch: string; connected_at: string }
export type Project = ProjectSummary & {
  site_key: string; snippet: string; report_url: string; contact: Named
  ticket_cap: number; budget_usd: number; spent_today_usd: number; code_access: CodeAccess
  capture_errors: boolean; identity_enabled: boolean; alert_host: string | null; repo: Repo | null; created_at: string
}
export type Step = { ok: boolean; at: string | null }
export type Install = {
  script: Step; origin: Step; report: Step; identity: Step
  refused: { origin: string; at: string } | null; checked_at: string | null
}
export type Note = { id: string; title: string; body: string; updated_at: string }
export type RepoChoice = { id: number; name: string; branch: string }

export type TicketRow = {
  id: string; project: Named; message: string; status: TicketStatus; unread: boolean; verified_identity: boolean
  page: string | null; problem_id: string | null; problem_status: ProblemStatus | null; test: boolean; created_at: string; updated_at: string
}
export type Signals = {
  page: string; title: string | null; browser: string; viewport: string; locale: string; release: string | null
  errors: { message: string; stack: string | null; at: string }[]
  requests: { method: string; path: string; status: number; at: string }[]
}
export type TimelineEvent = { at: string; kind: string; actor: string; author: "reporter" | "team" | "tara"; text: string; public: boolean }
export type ProblemCard = { id: string; title: string | null; status: ProblemStatus; reports: number; proposal_id: string | null }
export type TicketDetail = TicketRow & {
  masked: string[]; reporter: { name: string | null; contact: string | null; verified: boolean }
  signals: Signals | null; reason: string | null; question: { key: string; answer: string | null } | null
  similar: { id: string; title: string } | null; timeline: TimelineEvent[]; problem: ProblemCard | null
  outcome_note: string | null
}
export type Job = {
  id: string; kind: string; state: JobState; stage: string; started_at: string | null; elapsed: number; error: string | null
}
export type Citation = { path: string; line: number; signal: string; snippet: string }
export type Proposal = {
  id: string; problem_id: string; state: ProposalState; summary: string; reason: string
  confidence: "low" | "medium" | "high"; base_commit: string; branch: string; diff: string; diff_hash: string
  files: { path: string; added: number; removed: number; sensitive: boolean }[]
  citations: Citation[]; tests: string[]; files_read: string[]; model: string; processor: string; scripted: boolean
  created_at: string; decided: { by: string; at: string; reason: string | null } | null
}
export type ProposalCard = { id: string; state: ProposalState; summary: string; created_at: string }
export type Handoff = { summary: string; checked: string[]; files_read: string[]; citations: Citation[]; at: string }
export type ProblemDetail = Omit<ProblemCard, "title"> & {
  title: string; project: Named; signature: string | null; regressions: number; tickets: TicketRow[]
  traceback: string | null; job: Job | null; proposal: Proposal | null; history: ProposalCard[]
  handoff: Handoff | null; can_analyse: { ok: boolean; reason: string | null }
  released: { at: string; version: string | null; by: string } | null
  closed: { at: string; by: string; reason: string } | null; timeline: TimelineEvent[]
}
export type WaitingProposal = { id: string; problem_id: string; title: string; summary: string; project: Named; created_at: string }
export type KitSite = {
  id: "a" | "b" | "c"; name: string; note: string; url: string; running: boolean; snippet: string
  repo: string; file: string; commit: string; approved: string | null; installed: string | null
}
export type KitState = { model: "up" | "down"; sites: KitSite[] }
export type KitAction = "release_fix" | "change_code" | "model_down" | "model_up" | "snippet"
export type Audit = { at: string; actor: string; action: string; target: string; detail: string }
export type Page<T> = { items: T[]; next: string | null }

export class ApiError extends Error {
  constructor(readonly status: number, message: string, readonly code: string | null = null) {
    super(message)
  }
}

let csrf = ""
let signedOut = () => {}
export function setToken(value: string) { csrf = value }
export function onSignedOut(callback: () => void) { signedOut = callback }

async function send(method: string, path: string, body: unknown, signal: AbortSignal | undefined) {
  const headers: Record<string, string> = {}
  if (method !== "GET") {
    headers["Content-Type"] = "application/json"
    if (csrf) headers["X-CSRF-Token"] = csrf
  }
  const timeout = AbortSignal.timeout(20_000)
  let response: Response
  try {
    response = await fetch("/api" + path, {
      method, headers, credentials: "same-origin", cache: "no-store",
      body: method === "GET" ? undefined : JSON.stringify(body ?? {}),
      signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
    })
  } catch (error) {
    if (signal?.aborted) throw error
    throw new ApiError(0, timeout.aborted
      ? "Tara belum menjawab setelah 20 detik. Coba lagi."
      : "Tara tidak bisa dihubungi. Periksa koneksimu, lalu coba lagi.")
  }
  if (response.ok) return response
  const problem = await response.json().catch(() => null) as { detail?: unknown; code?: unknown } | null
  // Before sign-in, 401 means a wrong password. The form shows that message itself.
  if (response.status === 401 && csrf && path !== "/reauth" && path !== "/password") signedOut()
  throw new ApiError(response.status,
    typeof problem?.detail === "string" ? problem.detail : "Tara sedang bermasalah. Coba lagi sebentar lagi.",
    typeof problem?.code === "string" ? problem.code : null)
}

async function call<T>(method: string, path: string, body?: unknown, signal?: AbortSignal) {
  return await (await send(method, path, body, signal)).json() as T
}
const get = <T>(path: string, signal?: AbortSignal) => call<T>("GET", path, undefined, signal)
const post = <T = unknown>(path: string, body: unknown = {}) => call<T>("POST", path, body)
const patch = <T = unknown>(path: string, body: unknown) => call<T>("PATCH", path, body)
const remove = <T = unknown>(path: string, body: unknown = {}) => call<T>("DELETE", path, body)
const at = (...parts: string[]) => "/" + parts.map(encodeURIComponent).join("/")

function query(values: Record<string, string | null | undefined>) {
  const pairs = Object.entries(values).filter((pair): pair is [string, string] => Boolean(pair[1]))
  return pairs.length ? "?" + new URLSearchParams(pairs) : ""
}

export type TicketFilter = { project?: string; status?: string; q?: string }
export type ProjectChange = Partial<{
  name: string; contact_id: string; ticket_cap: number; budget_usd: number; code_access: CodeAccess; capture_errors: boolean
}>

export const api = {
  session: (signal?: AbortSignal) => get<Session | Guest>("/session", signal),
  signup: (body: { email: string; password: string; name: string; org: string }) => post<Session>("/signup", body),
  login: (body: { email: string; password: string }) => post<Session>("/login", body),
  logout: () => post("/logout"),
  reauth: (password: string) => post<{ until: string }>("/reauth", { password }),
  password: (current: string, password: string) => post("/password", { current, password }),
  org: (org_id: string) => post<Session>("/org", { org_id }),
  invite: (code: string, signal?: AbortSignal) =>
    get<{ org: string; role: Role; expires_at: string }>(at("invites", code), signal),
  acceptInvite: (code: string, body: { email: string; password: string; name: string } | Record<string, never>) =>
    post<Session>(at("invites", code, "accept"), body),
  reset: (code: string, password: string) => post<Session>(at("resets", code), { password }),

  team: (signal?: AbortSignal) => get<Team>("/team", signal),
  inviteMember: (role: Role, projects: string[] | null) =>
    post<{ code: string; url: string; expires_at: string }>("/team/invites", { role, projects }),
  revokeInvite: (id: string) => remove(at("team", "invites", id)),
  changeMember: (id: string, change: { role?: Role; projects?: string[] | null }) => patch(at("team", id), change),
  removeMember: (id: string) => remove(at("team", id)),
  resetMember: (id: string) => post<{ url: string; expires_at: string }>(at("team", id, "reset")),

  projects: (signal?: AbortSignal) => get<ProjectSummary[]>("/projects", signal),
  createProject: (name: string, origin: string) => post<Project>("/projects", { name, origin }),
  project: (id: string, signal?: AbortSignal) => get<Project>(at("projects", id), signal),
  changeProject: (id: string, change: ProjectChange) => patch<Project>(at("projects", id), change),
  deleteProject: (id: string, confirm: string) => remove(at("projects", id), { confirm }),
  addOrigin: (id: string, origin: string) => post<string[]>(at("projects", id, "origins"), { origin }),
  removeOrigin: (id: string, origin: string) => remove<string[]>(at("projects", id, "origins"), { origin }),
  siteKey: (id: string, action: "rotate" | "disable" | "enable") => post<Project>(at("projects", id, "key"), { action }),
  identity: (id: string, action: "rotate" | "disable") =>
    post<{ secret: string | null }>(at("projects", id, "identity"), { action }),
  check: (id: string) => post<{ url: string; code: string }>(at("projects", id, "check")),
  install: (id: string, signal?: AbortSignal) => get<Install>(at("projects", id, "install"), signal),
  notes: (id: string, signal?: AbortSignal) => get<Note[]>(at("projects", id, "notes"), signal),
  addNote: (id: string, title: string, body: string) => post<Note>(at("projects", id, "notes"), { title, body }),
  changeNote: (id: string, note: string, title: string, body: string) =>
    patch<Note>(at("projects", id, "notes", note), { title, body }),
  deleteNote: (id: string, note: string) => remove(at("projects", id, "notes", note)),
  alert: (id: string, url: string | null) => post(at("projects", id, "alert"), { url }),
  testAlert: (id: string) => post<{ ok: boolean }>(at("projects", id, "alert", "test")),
  localRepo: (id: string, path: string, branch: string) =>
    post<Project>(at("projects", id, "repo", "local"), { path, branch }),
  githubRepo: (id: string) => post<{ url: string }>(at("projects", id, "repo", "github")),
  repoChoices: (id: string, signal?: AbortSignal) =>
    get<{ repos: RepoChoice[] }>(at("projects", id, "repo", "choices"), signal),
  selectRepo: (id: string, repo_id: number, branch: string) =>
    post<Project>(at("projects", id, "repo", "select"), { repo_id, branch }),
  removeRepo: (id: string) => remove(at("projects", id, "repo")),

  tickets: (filter: TicketFilter, before?: string | null, signal?: AbortSignal) =>
    get<Page<TicketRow>>("/tickets" + query({ ...filter, before }), signal),
  ticket: (id: string, signal?: AbortSignal) => get<TicketDetail>(at("tickets", id), signal),
  reply: (id: string, body: string) => post(at("tickets", id, "reply"), { body }),
  note: (id: string, body: string) => post(at("tickets", id, "note"), { body }),
  routeTicket: (id: string, body: { to: "it" | "code" | "explained"; note_id?: string; body?: string }) =>
    post(at("tickets", id, "route"), body),
  closeTicket: (id: string, reason: string) => post(at("tickets", id, "close"), { reason }),
  linkTicket: (id: string, problem_id: string) => post(at("tickets", id, "link"), { problem_id }),

  problem: (id: string, signal?: AbortSignal) => get<ProblemDetail>(at("problems", id), signal),
  traceback: (id: string, text: string) => post(at("problems", id, "traceback"), { text }),
  analyse: (id: string, instruction?: string) =>
    post<Job>(at("problems", id, "analyse"), instruction ? { instruction } : {}),
  take: (id: string) => post(at("problems", id, "take")),
  release: (id: string, version?: string) => post(at("problems", id, "release"), version ? { version } : {}),
  /** `from` is the status that the person saw, so that an old page cannot undo a newer decision. */
  reopen: (id: string, reason: string, from: ProblemStatus) => post(at("problems", id, "reopen"), { reason, from }),
  closeProblem: (id: string, reason: string) => post(at("problems", id, "close"), { reason }),
  verify: (id: string, note: string) => post(at("problems", id, "verify"), { note }),
  cancelJob: (id: string) => post<Job>(at("jobs", id, "cancel")),
  proposals: (signal?: AbortSignal) => get<WaitingProposal[]>("/proposals", signal),
  approve: (proposal: Proposal) => post<Proposal>(at("proposals", proposal.id, "approve"),
    { diff_hash: proposal.diff_hash, base_commit: proposal.base_commit }),
  reject: (id: string, reason: string) => post(at("proposals", id, "reject"), { reason }),
  patchFile: async (id: string) => (await send("GET", at("proposals", id, "patch"), null, undefined)).blob(),
  activity: (before?: string | null, signal?: AbortSignal) => get<Page<Audit>>("/activity" + query({ before }), signal),

  kitState: (signal?: AbortSignal) => get<KitState>("/kit/state", signal),
  kitAction: (action: KitAction, site?: KitSite["id"], html?: string) => post<KitState>("/kit/action", { action, site, html }),
}
