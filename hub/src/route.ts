import { useSyncExternalStore } from "react"

export type Route = { path: string[]; query: URLSearchParams }

const decode = (part: string) => {
  try { return decodeURIComponent(part) } catch { return part }
}
let current = read()
function read(): Route {
  const [path, query] = location.hash.replace(/^#\/?/, "").split("?")
  return { path: path.split("/").filter(Boolean).map(decode), query: new URLSearchParams(query ?? "") }
}
export function useRoute() {
  return useSyncExternalStore(callback => {
    const change = () => { current = read(); callback() }
    window.addEventListener("hashchange", change)
    return () => window.removeEventListener("hashchange", change)
  }, () => current)
}

export function link(path: string, query?: Record<string, string | null | undefined>) {
  const pairs = Object.entries(query ?? {}).filter((pair): pair is [string, string] => Boolean(pair[1]))
  return "#/" + path + (pairs.length ? "?" + new URLSearchParams(pairs) : "")
}
export function go(href: string, replace = false) {
  if (replace) location.replace(href)
  else location.hash = href.slice(1)
}
