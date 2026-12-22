export type User = {
  id: string
  name: string
  department: string
  role: "employee" | "customer" | "it" | "developer"
  team: string
}

export type Site = "niaga" | "people" | "expense"
export type Day = { day: string; visits: number; orders: number }

export type Item = {
  ref: string
  site: Site
  kind: "export" | "order" | "directory" | "login" | "leave" | "checkout" | "expense"
  title: string
  subtitle: string
  detail: string
  period: string
  status: "FAILED" | "READY" | "RUNNING" | "UNAVAILABLE" | "AVAILABLE" | "STALE"
  value: string
  downloadable: boolean
  performance?: Day[]
  purchase?: { product: string; quantity: number; price: number; shipping: string; date: string }
  leave?: { type: string; period: string; duration: string }
}

export type Session = {
  token: string
  user: User
  profiles: User[]
  items: Item[]
  provider: "mock" | "openrouter"
  writes: boolean
}

export type Team = "it" | "dev_niaga" | "dev_people"
export type Status = "RECEIVED" | "DIAGNOSING" | "NEEDS_INFO" | "EXECUTING" | "VERIFYING" | "ESCALATED" | "CLOSED"

export type Staff = {
  reporter: User
  reason: string
  service: string
  before: Record<string, unknown>
  after: Record<string, unknown>
  operation_id: string | null
  procedure: string | null
  functional_check: string | null
  write_attempts: number
  verify_attempts: number
  llm_calls: number
  model: string
  notes: { at: string; author: string; text: string }[]
  can_repair: boolean
  reconciling: boolean
  plan: { intent?: string; checks?: string[] }
  proposal: { decision?: string; reason_code?: string; evidence_ids?: string[] }
  profile_revision: string
}

export type Ticket = {
  id: string
  message: string
  site: string | null
  ref: string | null
  title: string
  status: Status
  summary: string
  question: string | null
  created_at: string
  updated_at: string
  closed_at: string | null
  version: number
  team: Team | null
  owner: User | null
  related_id: string | null
  resolution_mode: "AUTONOMOUS" | "MANUAL" | null
  events: { at: string; status: string; text: string }[]
  staff?: Staff
}

export type Action = "reply" | "claim" | "note" | "assign" | "resolve" | "repair"
export type SubmitAction = (action: Action, fields?: Record<string, string>) => Promise<void>

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message)
  }
}

export function explain(error: unknown) {
  return error instanceof ApiError
    ? error.message
    : "Koneksi terputus. Periksa jaringan, lalu coba lagi."
}

async function request(path: string, token?: string, body?: object, key?: string) {
  const response = await fetch("/api" + path, {
    method: body ? "POST" : "GET",
    credentials: "same-origin",
    cache: "no-store",
    headers: {
      ...(body && { "Content-Type": "application/json" }),
      ...(token && { Authorization: "Bearer " + token }),
      ...(key && { "Idempotency-Key": key }),
    },
    body: body && JSON.stringify(body),
    signal: AbortSignal.timeout(25000),
  })
  if (!response.ok) {
    const data = await response.json().catch(() => null)
    if (response.status === 401) window.dispatchEvent(new Event("session-expired"))
    const message = typeof data?.detail === "string" ? data.detail : "Permintaan gagal. Coba lagi sebentar."
    throw new ApiError(response.status, message)
  }
  return response
}

export async function signIn(actor?: string): Promise<Session> {
  return (await request("/session", undefined, actor ? { actor } : {})).json()
}

export async function getItems(token: string): Promise<Item[]> {
  return (await request("/items", token)).json()
}

export async function getTickets(token: string): Promise<Ticket[]> {
  return (await request("/tickets", token)).json()
}

export async function getTicket(token: string, id: string): Promise<Ticket> {
  return (await request("/tickets/" + encodeURIComponent(id), token)).json()
}

export async function submitTicket(token: string, key: string, input: {
  message: string
  ref?: string
  site?: string
  related_id?: string
}): Promise<Ticket> {
  return (await request("/tickets", token, input, key)).json()
}

export async function updateTicket(token: string, ticket: Ticket, action: Action, fields?: Record<string, string>): Promise<Ticket | { transferred: true; id: string; team: Team }> {
  const path = "/tickets/" + encodeURIComponent(ticket.id) + "/" + action
  return (await request(path, token, { ...fields, version: ticket.version })).json()
}

export async function download(token: string, ref: string) {
  const response = await request("/items/" + encodeURIComponent(ref) + "/output", token)
  const blob = await response.blob()
  const url = URL.createObjectURL(blob)
  const link = document.createElement("a")
  link.href = url
  link.download = ref + ".csv"
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 5000)
}
