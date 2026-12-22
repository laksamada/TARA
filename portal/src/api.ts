import { useCallback, useEffect, useState } from "react"

export type ProjectId = "forms" | "reports" | "other"
export type Project = {
  id: ProjectId
  name: string
  team: string
  release: string
  capabilities: string[]
}
export type Session = { csrf: string; projects: Project[] }
export type Status = "queued" | "investigating" | "verifying" | "resolved" | "explained" | "it" | "developer" | "closed"
export type Step = {
  kind: "context" | "log" | "query" | "code" | "decision" | "action" | "verify" | "handoff" | "human"
  title: string
  detail: string
  at: string
  snippet?: string
  file?: string
  line?: number
  highlight?: number
}
export type Ticket = {
  id: string
  project: ProjectId
  message: string
  status: Status
  created_at: string
  updated_at: string
  answer: string
  team: string
  jira_key: string | null
  steps: Step[]
  handoff: string[]
  verified: boolean
  outcome?: "code_fix" | "restored" | "expected" | "escalated" | null
  problem_id?: string | null
}
export type FormState = {
  name: string
  release: string
  topic: string
  reference: string | null
  error: string | null
  confirmation: string | null
}
export type Report = {
  name: string
  title: string
  release: string
  period: number
  status: "failed" | "ready"
  updated_at: string
  rows: number
  source: [string, string, string][]
}

export function active(ticket: Ticket) {
  return ["queued", "investigating", "verifying"].includes(ticket.status)
}

export function explain(error: unknown) {
  return error instanceof RequestError ? error.message : "Koneksi terputus. Periksa jaringan dan coba lagi."
}

export class RequestError extends Error {
  constructor(public status: number, message: string, public clarification = false, public reference?: string) {
    super(message)
  }
}

async function request(path: string, csrf?: string, body?: object) {
  const response = await fetch("/api/tara/" + path, {
    credentials: "same-origin",
    cache: "no-store",
    signal: AbortSignal.timeout(25000),
    ...(body && {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf ?? "" },
      body: JSON.stringify(body),
    }),
  })
  if (!response.ok) {
    const result = await response.json().catch(() => null)
    throw new RequestError(response.status, typeof result?.detail === "string" ? result.detail : "Permintaan belum berhasil. Coba lagi.",
      result?.clarification === true, typeof result?.reference === "string" ? result.reference : undefined)
  }
  return response
}

export async function api<T>(path: string, csrf?: string, body?: object): Promise<T> {
  const response = await request(path, csrf, body)
  return response.json()
}

export async function downloadReport(period: number) {
  const response = await request("projects/reports/file?period=" + period)
  const file = await response.blob()
  if (!file.size || file.type.includes("text/html")) throw new RequestError(502, "File laporan belum tersedia.")
  const link = document.createElement("a")
  link.href = URL.createObjectURL(file)
  link.download = "laporan-mingguan-" + period + ".csv"
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(link.href), 30000)
}

export function useRead<T>(path: string, pending?: (data: T) => boolean, initial?: T) {
  const [data, setData] = useState<T | undefined>(initial)
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const [version, advance] = useState(0)
  const refresh = useCallback(() => advance(count => count + 1), [])

  useEffect(() => {
    let stopped = false
    let timer: number
    let fetching = false
    async function load() {
      if (fetching || stopped) return
      fetching = true
      window.clearTimeout(timer)
      setBusy(true)
      try {
        const result = await api<T>(path)
        if (stopped) return
        setData(result)
        setError("")
        if (pending?.(result)) timer = window.setTimeout(load, 1150)
      } catch (error) {
        if (!stopped) setError(explain(error))
      } finally {
        fetching = false
        if (!stopped) setBusy(false)
      }
    }
    load()
    window.addEventListener("focus", load)
    return () => {
      stopped = true
      window.clearTimeout(timer)
      window.removeEventListener("focus", load)
    }
  }, [path, version, pending])
  return { data, error, busy, refresh, setData }
}
