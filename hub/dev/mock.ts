// Stand-in for the hub API, used by `npm run dev:mock` and check_ui.py. Never part of a build.
import type { Connect } from "vite"
import type { ProblemDetail, Project, Role, Session, TicketDetail, TicketRow } from "../src/api"
import { ago, build, nextProposal, type Problem, type State, type Ticket } from "./data.ts"

type Options = { empty: boolean; fail: string; delay: number; cloud: string; local: boolean; folders: boolean; crowd: number; stopped: boolean; kit: boolean; signup: boolean; triage: string; freshAuth: boolean; diff: string }
const normal: Options = { empty: false, fail: "", delay: 0, cloud: "openrouter-tee", local: false, folders: true, crowd: 0, stopped: false, kit: true, signup: true, triage: "scripted", freshAuth: false, diff: "" }
const STAGES = ["Membaca daftar berkas", "Mencari bagian terkait", "Memeriksa kode", "Menyusun usulan", "Memvalidasi usulan"]

// Only what the mock touches, so the project needs no Node type package.
type Incoming = { url?: string; method?: string; headers: Record<string, string | undefined>; on: (event: string, listener: (chunk: unknown) => void) => void }
type Outgoing = { statusCode: number; setHeader: (name: string, value: string) => void; end: (body: string) => void }

class Refusal extends Error { constructor(readonly status: number, message: string, readonly code?: string) { super(message) } }
const missing = () => new Refusal(404, "Data tidak ditemukan.", "missing")

export function mock(): Connect.NextHandleFunction {
  let options = { ...normal }
  let state: State = build()
  let user: string | null = null
  let reauth = 0
  let checked = 0

  const me = () => {
    const found = state.members.find(member => member.id === user)
    if (!found) throw new Refusal(401, "Masuk dulu untuk melanjutkan.", "session")
    return found
  }
  const need = (...roles: Role[]) => { if (!roles.includes(me().role)) throw new Refusal(403, "Peranmu tidak punya akses ke bagian ini.", "role") }
  const recent = () => { if (reauth < Date.now()) throw new Refusal(403, "Masukkan kata sandimu lagi untuk melanjutkan.", "reauth") }
  const sees = (id: string) => { const { projects } = me(); return projects === null || projects.includes(id) }
  const find = <T extends { id: string }>(list: T[], id: string, project = (item: T) => (item as unknown as { project: string }).project) => {
    const item = list.find(entry => entry.id === id)
    if (!item || !sees(project(item))) throw missing()
    return item
  }
  const site = (id: string) => find(state.projects, id, item => item.id)
  const session = (): Session => ({
    user: { id: me().id, name: me().name, email: me().email }, org: { id: "OR-1", name: "Nusantara Digital" }, role: me().role, csrf: "mock-token",
    orgs: [{ id: "OR-1", name: "Nusantara Digital", role: me().role }, { id: "OR-2", name: "Studio Kecil", role: "owner" }],
    reauth_until: reauth > Date.now() ? new Date(reauth).toISOString() : null, kit: options.kit, intake_origin: "http://127.0.0.1:8080", local_repos: options.folders,
    models: { triage: options.triage, cloud: options.cloud, local: options.local, stopped: options.stopped }, github: { configured: true, install_url: "https://github.com/apps/contoh" },
  })
  const summary = (project: Project) => {
    const own = state.tickets.filter(ticket => ticket.project === project.id)
    return { id: project.id, name: project.name, sample: project.sample, status: project.status, origins: project.origins,
      unread: own.filter(ticket => ticket.unread).length, open: own.filter(ticket => !ticket.test && stage(ticket) !== "done").length,
      proposals: me().role === "it" ? 0 : state.problems.filter(problem => problem.project === project.id && problem.status === "proposed").length,
      last_report_at: own.length ? ago(Math.min(...own.map(ticket => ticket.created))) : null }
  }
  const full = (project: Project): Project => ({ ...project, ...summary(project), repo: me().role === "it" ? null : project.repo })
  const named = (id: string) => { const { name } = state.projects.find(project => project.id === id)!; return { id, name } }
  /** The list a ticket belongs to, as STAGE in tara/hub/views.py. */
  const stage = (ticket: Ticket) => {
    const last = (kinds: string[]) => ticket.timeline.filter(event => kinds.includes(event.kind)).at(-1)
    const turn = last(["reply", "routed", "returned", "still_broken"])
    const { status } = ticket
    if (status === "it" && turn?.kind === "reply" && turn.author === "team") return "waiting"
    if (["it", "code", "fixing"].includes(status)) return "todo"
    if (["released", "unconfirmed", "verified"].includes(status) && last(["reply", "released"])?.author === "reporter") return "todo"
    const problem = state.problems.find(entry => entry.id === ticket.problem)
    if (status === "verified" && problem && ["open", "analysing", "proposed", "fixing"].includes(problem.status)
      && !state.tickets.some(entry => entry.problem === problem.id && ["it", "code", "fixing"].includes(entry.status))) return "todo"
    return ["received", "question", "released"].includes(status) && !ticket.test ? "waiting" : "done"
  }
  const row = (ticket: Ticket): TicketRow => ({
    id: ticket.id, project: named(ticket.project), message: ticket.message, status: ticket.status, unread: ticket.unread, verified_identity: Boolean(ticket.verified),
    page: ticket.page, problem_id: ticket.problem, problem_status: state.problems.find(problem => problem.id === ticket.problem)?.status ?? null, test: Boolean(ticket.test), created_at: ago(ticket.created), updated_at: ticket.timeline.at(-1)!.at,
  })
  const card = (problem: Problem) => ({
    id: problem.id, title: me().role === "it" ? null : problem.title, status: problem.status,
    reports: state.tickets.filter(ticket => ticket.problem === problem.id).length, proposal_id: me().role === "it" ? null : problem.proposal?.id ?? null,
  })
  const ticket = (item: Ticket): TicketDetail => {
    const coder = me().role !== "it"
    const similar = coder && state.problems.find(problem => problem.id === item.similar)
    const problem = state.problems.find(entry => entry.id === item.problem)
    return { ...row(item), masked: item.masked ?? [], reporter: { name: item.name, contact: item.contact ?? null, verified: Boolean(item.verified) },
      signals: item.signals && { ...item.signals, errors: item.signals.errors.map(error => ({ ...error, stack: coder ? error.stack : null })) },
      reason: item.reason ?? null, question: item.question ?? null, similar: similar ? { id: similar.id, title: similar.title } : null,
      timeline: item.timeline, problem: problem ? card(problem) : null, outcome_note: item.outcome ?? null }
  }
  const say = (target: { timeline: Ticket["timeline"] }, kind: string, text: string, open = false) =>
    target.timeline.push({ at: new Date().toISOString(), kind, actor: me().name, author: "team", text, public: open })
  const running = (problem: Problem) => problem.job?.state === "running" || problem.job?.state === "queued"
  const advance = (problem: Problem) => {
    if (!running(problem) || problem.id === "PB-CARI") {
      if (problem.job && running(problem)) problem.job.elapsed = (Date.now() - problem.started!) / 1000
      return
    }
    const elapsed = (Date.now() - problem.started!) / 1000
    const stage = Math.floor(elapsed / 1.6)
    if (stage < STAGES.length) Object.assign(problem.job!, { state: "running", stage: STAGES[stage], elapsed })
    else {
      Object.assign(problem.job!, { state: "done", elapsed })
      problem.proposal = nextProposal(problem.id)
      problem.status = "proposed"
    }
  }
  const blocked = (problem: Problem) => {
    const project = state.projects.find(entry => entry.id === problem.project)!
    if (options.stopped) return "Pembacaan kode sedang dihentikan oleh pengelola server."
    if (!project.repo) return "Repository situs ini belum terhubung. Pemilik bisa menghubungkannya di pengaturan kode."
    if (project.code_access === "off") return "Akses kode situs ini masih mati. Pemilik bisa menyalakannya di pengaturan kode."
    return problem.status === "open" ? null : "Pencarian penyebab sedang berjalan."
  }
  const detail = (problem: Problem): ProblemDetail => {
    advance(problem)
    const reason = blocked(problem)
    return { ...card(problem), title: problem.title, project: named(problem.project), signature: problem.signature, regressions: problem.regressions,
      tickets: state.tickets.filter(entry => entry.problem === problem.id).map(row), traceback: problem.traceback, job: problem.job, proposal: problem.proposal,
      history: problem.history.map(({ id, state, summary, created_at }) => ({ id, state, summary, created_at })), handoff: problem.handoff,
      can_analyse: { ok: !reason, reason }, released: problem.released, closed: problem.closed ?? null, timeline: problem.timeline }
  }
  const page = <T,>(items: T[], before: string | null) => {
    const start = Number(before ?? 0)
    return { items: items.slice(start, start + 50), next: items.length > start + 50 ? String(start + 50) : null }
  }

  type Body = Record<string, any>
  function answer(method: string, path: string[], body: Body, query: URLSearchParams): unknown {
    const [area, id, part, extra] = path
    const verb = method + " " + area
    if (area === "session") return user ? session() : { user: null, signup: options.signup, kit: options.kit }
    if (area === "login") {
      const found = state.members.find(member => member.email === body.email && member.password === body.password)
      if (!found) throw new Refusal(401, "Email atau kata sandi tidak cocok.")
      user = found.id
      reauth = options.freshAuth ? Date.now() + 900_000 : 0
      return session()
    }
    if (area === "signup") { user = "US-RANI"; return session() }
    if (area === "invites") {
      if (id === "kedaluwarsa") throw new Refusal(404, "Tautan ini sudah dipakai atau kedaluwarsa. Minta tautan baru.", "link")
      if (method === "POST") { user ??= "US-SINTA"; return session() }
      return { org: "Nusantara Digital", role: "it", expires_at: ago(-3000) }
    }
    if (area === "resets") { user = "US-RANI"; return session() }
    me()
    if (area === "logout") { user = null; return {} }
    if (area === "reauth") {
      if (body.password !== me().password) throw new Refusal(403, "Kata sandi tidak cocok.", "password")
      reauth = Date.now() + 900_000
      return { until: new Date(reauth).toISOString() }
    }
    if (area === "password") { if (body.current !== me().password) throw new Refusal(403, "Kata sandi tidak cocok.", "password"); return {} }
    if (area === "org") return session()

    if (area === "team") {
      if (method === "GET") {
        const members = state.members.map(({ password: _, ...member }) => ({ ...member, you: member.id === user }))
        return { members, invites: me().role === "owner" ? state.invites : [] }
      }
      need("owner")
      if (id === "invites" && method === "DELETE") { state.invites = state.invites.filter(invite => invite.id !== part); return {} }
      if (id === "invites") {
        state.invites.unshift({ id: "IV-" + state.invites.length + 1, role: body.role, projects: body.projects, expires_at: ago(-4320) })
        return { code: "abc", url: "http://localhost:8080/#/undangan/Qm7uV0xkT3p9", expires_at: ago(-4320) }
      }
      const member = state.members.find(entry => entry.id === id)
      if (!member) throw missing()
      if (part === "reset") return { url: "http://localhost:8080/#/sandi/H2nP8sLw4Qe1", expires_at: ago(-1440) }
      if (method === "DELETE") { state.members = state.members.filter(entry => entry.id !== id); return {} }
      Object.assign(member, body)
      return member
    }

    if (area === "projects" && !id) {
      if (method === "GET") return state.projects.filter(project => sees(project.id)).map(summary)
      need("owner")
      const project: Project = { ...structuredClone(state.projects[1]), id: "PJ-BARU", name: body.name, origins: [body.origin], status: "waiting", created_at: ago(0) }
      state.projects = [...state.projects.filter(entry => entry.id !== "PJ-BARU"), project]
      checked = 0
      return full(project)
    }
    if (area === "projects") {
      const project = site(id)
      if (!part) {
        if (method === "GET") return full(project)
        need("owner")
        if (method === "DELETE") { recent(); if (body.confirm !== project.name) throw new Refusal(422, "Tulis nama situs persis seperti yang tertera.", "confirm"); state.projects = state.projects.filter(entry => entry !== project); state.tickets = state.tickets.filter(entry => entry.project !== id); return {} }
        if (body.code_access && body.code_access !== "off") recent()
        const { contact_id, ...rest } = body
        Object.assign(project, rest)
        if (contact_id) project.contact = { id: contact_id, name: state.members.find(member => member.id === contact_id)!.name }
        return full(project)
      }
      if (part === "install") {
        const pending = project.status === "waiting"
        const seen = !pending || (project.id === "PJ-BARU" && checked > 0 && Date.now() - checked > 1200)
        const step = (ok: boolean) => ({ ok, at: ok ? ago(2) : null })
        return { script: step(seen), origin: step(seen), report: step(!pending), identity: step(project.identity_enabled),
          refused: project.id === "PJ-KOPERASI" ? { origin: "https://www.koperasi-harapan-jaya-sejahtera.test", at: ago(4) } : null, checked_at: checked ? ago((Date.now() - checked) / 60_000) : null }
      }
      if (part === "notes") {
        const notes = state.notes[id] ??= []
        if (method === "GET") return notes
        if (method === "DELETE") { state.notes[id] = notes.filter(note => note.id !== extra); return {} }
        const old = notes.find(note => note.id === extra)
        if (old) return Object.assign(old, body, { updated_at: ago(0) })
        const note = { id: "NT-" + Date.now(), title: body.title, body: body.body, updated_at: ago(0) }
        notes.push(note)
        return note
      }
      need("owner", ...(part === "check" ? ["developer" as Role] : []))
      if (part === "check") { checked = Date.now(); return { url: "/mark.svg?tara_check=k7Q2", code: "k7Q2" } }
      if (part === "origins") { project.origins = method === "POST" ? [...project.origins, body.origin] : project.origins.filter(origin => origin !== body.origin); return project.origins }
      if (part === "key") { recent(); if (body.action !== "rotate") project.status = body.action === "disable" ? "disabled" : "connected"; return full(project) }
      if (part === "identity") { recent(); project.identity_enabled = body.action === "rotate"; return { secret: body.action === "rotate" ? "contoh-rahasia-identitas-tampil-sekali-9f27" : null } }
      if (part === "alert") { if (extra === "test") return { ok: true }; project.alert_host = body.url && new URL(body.url).hostname; return {} }
      if (part === "repo") {
        if (method === "DELETE") { project.repo = null; project.code_access = "off"; return {} }
        if (extra === "choices") return { repos: [{ id: 1, name: "nusantara/portal", branch: "main" }, { id: 2, name: "nusantara/arsip", branch: "master" }] }
        recent()
        if (extra === "github") return { url: "/#/situs/" + id + "/kode?pilih=1" }
        project.repo = { kind: extra === "local" ? "local" : "github", name: extra === "local" ? body.path : "nusantara/portal", branch: body.branch, connected_at: ago(0) }
        return full(project)
      }
    }

    if (area === "tickets" && !id) {
      const [project, status, q] = ["project", "status", "q"].map(name => query.get(name) ?? "")
      return page(state.tickets.filter(entry => sees(entry.project) && (!project || entry.project === project) && (!status || stage(entry) === status)
        && entry.message.toLowerCase().includes(q.toLowerCase())).sort((a, b) => a.created - b.created).map(row), query.get("before"))
    }
    if (area === "tickets") {
      const item = find(state.tickets, id)
      if (method === "GET") { item.unread = false; return ticket(item) }
      if (part === "reply") say(item, "reply", body.body, true)
      if (part === "note") say(item, "note", body.body)
      if (part === "close") { item.status = "closed"; item.outcome = body.reason; say(item, "closed", body.reason, true) }
      if (part === "link" && state.problems.find(problem => problem.id === body.problem_id)!.status === "closed") throw new Refusal(409, "Masalah ini sudah ditutup. Buka lagi dulu.", "state")
      if (part === "link") { item.problem = body.problem_id; item.status = "code" }
      if (part === "route") {
        item.status = body.to
        if (body.to === "explained") { item.outcome = body.body ?? state.notes[item.project].find(note => note.id === body.note_id)!.body; say(item, "explained", "Dijawab langsung oleh petugas.") }
        if (body.to === "it") say(item, "routed", "Diteruskan ke petugas.")
        if (body.to === "code") { item.problem ??= "PB-CUTI"; say(item, "routed", "Ditandai perlu perbaikan kode.") }
      }
      return ticket(item)
    }

    if (area === "problems") {
      need("owner", "developer")
      const problem = find(state.problems, id)
      if (part === "traceback") {
        if (body.text.includes("password=")) throw new Refusal(422, "Traceback berisi sesuatu yang tampak seperti kata sandi atau kunci di baris 1. Hapus bagian itu, lalu kirim lagi.", "secret")
        problem.traceback = body.text
      }
      if (part === "analyse") {
        const reason = blocked(problem)
        if (reason) throw new Refusal(409, reason, "blocked")
        problem.job = { id: "JB-" + problem.id, kind: "analysis", state: "queued", stage: "", started_at: null, elapsed: 0, error: null }
        problem.started = Date.now() + 500
        problem.status = "analysing"
        problem.handoff = null
        return problem.job
      }
      if (part === "take") { problem.status = "fixing"; say(problem, "fixing", "Dikerjakan langsung tanpa usulan Tara.") }
      if (part === "release") {
        problem.status = "released"
        problem.released = { at: ago(0), version: body.version ?? null, by: me().name }
        for (const entry of state.tickets) if (entry.problem === id) entry.status = "released"
      }
      if (part === "verify") problem.status = "verified"
      if (part === "reopen") {
        const before = problem.status
        const shipped = ["released", "verified"]
        if (body.from !== before && !(shipped.includes(body.from) && shipped.includes(before))) throw new Refusal(409, "Status masalah ini baru saja berubah. Lihat status terbarunya.", "state")
        if (!["fixing", "released", "verified", "closed"].includes(before)) throw new Refusal(409, "Masalah ini sudah ada di daftar.", "state")
        if (problem.proposal) problem.history.unshift({ ...problem.proposal, state: "stale" })
        if (before === "released" || before === "verified") problem.regressions++
        const reason = problem.closed?.reason
        Object.assign(problem, { status: "open", proposal: null, released: null, closed: undefined })
        for (const entry of state.tickets) if (entry.problem === id && (["fixing", "released", "unconfirmed"].includes(entry.status)
          || entry.status === "closed" && entry.outcome === reason)) entry.status = "code"
        say(problem, "reopened", body.reason)
      }
      if (part === "close") {
        if (problem.status !== "open") throw new Refusal(409, "Hanya masalah yang belum dikerjakan yang bisa ditutup.", "state")
        problem.status = "closed"
        problem.closed = { at: ago(0), by: me().name, reason: body.reason }
        for (const entry of state.tickets) if (entry.problem === id && ["code", "it"].includes(entry.status)) {
          entry.status = "closed"
          entry.outcome = body.reason
          say(entry, "closed", body.reason, true)
        }
        say(problem, "closed", body.reason)
      }
      return detail(problem)
    }
    if (area === "jobs") {
      const problem = state.problems.find(entry => entry.job?.id === id)!
      problem.job!.state = "cancelled"
      problem.status = "open"
      return problem.job
    }
    if (area === "proposals" && !id) {
      need("owner", "developer")
      return state.problems.filter(problem => state.projects.some(project => project.id === problem.project) && problem.status === "proposed" && problem.proposal && sees(problem.project)).map(problem => ({
        id: problem.proposal!.id, problem_id: problem.id, title: problem.title, summary: problem.proposal!.summary, project: named(problem.project), created_at: problem.proposal!.created_at }))
    }
    if (area === "proposals") {
      need("owner", "developer")
      const problem = state.problems.find(entry => entry.proposal?.id === id)
      if (!problem) throw missing()
      const proposal = problem.proposal!
      if (part === "approve") {
        recent()
        if (problem.staleOnApprove) {
          problem.history.unshift({ ...proposal, state: "stale" })
          problem.proposal = null
          problem.status = "open"
          throw new Refusal(409, "Kode di repository sudah berubah sejak usulan ini dibuat. Jalankan pencarian lagi.", "stale")
        }
        proposal.state = "approved"
        proposal.decided = { by: me().name, at: ago(0), reason: null }
        problem.status = "fixing"
      }
      if (part === "reject") {
        problem.history.unshift({ ...proposal, state: "rejected" })
        problem.proposal = null
        problem.status = "open"
      }
      return part === "patch" ? "# Tara proposal " + id + "\n" + proposal.diff : proposal
    }
    if (verb === "GET activity") { need("owner"); return page(state.audit, query.get("before")) }
    if (area === "kit") {
      need("owner", "developer")
      if (method === "POST") {
        if (body.action === "model_down" || body.action === "model_up") state.kit.model = body.action === "model_down" ? "down" : "up"
        if (body.action === "snippet" && body.html && !String(body.html).startsWith("<script")) throw new Refusal(422, "Tempel satu tag script dari halaman Pasang di Tara. Alamatnya diawali http://127.0.0.1:8080/widget/.", "snippet")
        if (body.action === "snippet") state.kit.sites.find(entry => entry.id === body.site)!.snippet = body.html
      }
      return state.kit
    }
    throw missing()
  }

  const handle = (request: Incoming, response: Outgoing, next: () => void) => {
    const url = new URL(request.url ?? "/", "http://mock")
    if (!url.pathname.startsWith("/api/")) { next(); return }
    let text = ""
    request.on("data", (chunk: unknown) => { text += String(chunk) })
    request.on("end", async () => {
      const send = (status: number, data: unknown) => {
        response.statusCode = status
        response.setHeader("Content-Type", typeof data === "string" ? "text/x-diff" : "application/json")
        response.setHeader("Cache-Control", "no-store")
        response.end(typeof data === "string" ? data : JSON.stringify(data))
      }
      const path = url.pathname.slice(5).split("/").map(decodeURIComponent)
      const body = text ? JSON.parse(text) : {}
      if (path[0] === "mock") {
        options = { ...normal, ...body }
        state = build()
        if (options.empty) { state.projects = state.projects.slice(-1); state.tickets = []; state.problems = []; state.audit = []; state.notes = {} }
        for (let index = 0; index < options.crowd; index++) state.tickets.push({ ...state.tickets[0], id: "TK-RAMAI" + index, created: 20_000 + index })
        if (options.diff) state.problems[0].proposal!.diff = options.diff
        user = body.user ?? null
        reauth = options.freshAuth ? Date.now() + 900_000 : 0
        checked = 0
        send(200, {})
        return
      }
      if (options.delay) await new Promise(resolve => setTimeout(resolve, options.delay))
      try {
        if (options.fail && new RegExp(options.fail).test(request.method + " " + url.pathname)) throw new Refusal(500, "Ada gangguan di Tara. Coba lagi sebentar lagi.")
        if (request.method !== "GET" && user && request.headers["x-csrf-token"] !== "mock-token" && !["login", "invites", "resets"].includes(path[0])) throw new Refusal(403, "Muat ulang halaman, lalu coba lagi.", "csrf")
        send(200, answer(request.method ?? "GET", path, body, url.searchParams))
      } catch (error) {
        if (error instanceof Refusal) send(error.status, { detail: error.message, ...(error.code ? { code: error.code } : {}) })
        else { console.error(error); send(500, { detail: "Mock error" }) }
      }
    })
  }
  return handle as unknown as Connect.NextHandleFunction
}
