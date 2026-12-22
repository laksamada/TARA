import { useCallback, useEffect, useRef, useSyncExternalStore } from "react"
import { ApiError } from "./api"

const EVERY = 4000
type Entry = { data?: unknown; error?: ApiError; version: number }
const EMPTY: Entry = { version: 0 }
const entries = new Map<string, Entry>()
const watchers = new Set<() => void>()

function set(key: string, entry: Entry) {
  entries.set(key, entry)
  watchers.forEach(watch => watch())
}
function watch(callback: () => void) {
  watchers.add(callback)
  return () => { watchers.delete(callback) }
}

/** Replace what is known about a record, so an older response still in flight cannot win. */
export function put(key: string, data: unknown) {
  set(key, { data, version: (entries.get(key)?.version ?? 0) + 1 })
}
export function peek<T>(key: string) {
  return entries.get(key)?.data as T | undefined
}
export function forget() {
  entries.clear()
  drafts.clear()
  watchers.forEach(watch => watch())
}

export type Loaded<T> = {
  data: T | undefined
  error: ApiError | undefined
  loading: boolean
  refresh: () => Promise<void>
}

/** Shows the last known record at once, refreshes it, and keeps it fresh while `poll` holds and the tab is in view. */
export function useData<T>(key: string | null, load: (signal: AbortSignal) => Promise<T>,
  poll: boolean | ((data: T | undefined) => boolean) = false): Loaded<T> {
  const entry = useSyncExternalStore(watch, () => (key && entries.get(key)) || EMPTY)
  const latest = useRef({ load, poll })
  latest.current = { load, poll }
  const active = useRef<AbortController | null>(null)

  const refresh = useCallback(async () => {
    if (!key) return
    active.current?.abort()
    const control = active.current = new AbortController()
    const version = entries.get(key)?.version ?? 0
    try {
      const data = await latest.current.load(control.signal)
      if (!control.signal.aborted && (entries.get(key)?.version ?? 0) === version) set(key, { data, version })
    } catch (error) {
      if (control.signal.aborted) return
      const problem = error instanceof ApiError ? error : new ApiError(0, "Data tidak bisa dibaca. Muat ulang halaman.")
      // A record that is gone must not stay on screen. Other failures keep the last known data.
      const known = problem.status === 404 || problem.status === 403 ? undefined : entries.get(key)?.data
      set(key, { data: known, error: problem, version })
    }
  }, [key])

  useEffect(() => {
    if (!key) return
    let timer = 0
    let stopped = false
    const wanted = () => {
      const { poll } = latest.current
      return typeof poll === "function" ? poll(entries.get(key)?.data as T | undefined) : poll
    }
    const tick = async () => {
      window.clearTimeout(timer)
      if (document.visibilityState === "visible") await refresh()
      if (!stopped) timer = window.setTimeout(next, EVERY)
    }
    const next = () => {
      if (wanted() && document.visibilityState === "visible") void tick()
      else if (!stopped) timer = window.setTimeout(next, EVERY)
    }
    const seen = () => { if (document.visibilityState === "visible" && wanted()) void tick() }
    void refresh().then(() => { if (!stopped) timer = window.setTimeout(next, EVERY) })
    document.addEventListener("visibilitychange", seen)
    return () => {
      stopped = true
      window.clearTimeout(timer)
      document.removeEventListener("visibilitychange", seen)
      active.current?.abort()
    }
  }, [key, refresh])

  return { data: entry.data as T | undefined, error: entry.error, loading: !entry.data && !entry.error, refresh }
}

/** Unsent text outlives errors, navigation and a repeated sign-in, but never a sign-out. */
export const drafts = new Map<string, string>()
