"use client"

import { useCallback, useEffect, useRef, useState } from "react"
import { IconContext } from "@phosphor-icons/react"
import { MotionConfig } from "motion/react"
import {
  ApiError, explain, getItems, getTicket, getTickets, signIn, updateTicket,
  type Session, type SubmitAction, type Ticket,
} from "@/lib/api"
import { active, teamName } from "@/lib/labels"
import { Header, SessionInfo } from "@/components/header"
import { ErrorMessage, Tara } from "@/components/shared"
import { Work } from "@/components/work"
import { Report } from "@/components/report"
import { OpenTickets, Queue } from "@/components/queue"
import { Detail } from "@/components/detail"

function readRoute(staff: boolean) {
  const [, slug, id] = window.location.hash.match(/^#(app|lapor|tiket)(?:\/([a-zA-Z0-9-]+))?$/) ?? []
  const page = staff ? "tiket" : slug || "app"
  return { page, id: slug === page ? id : undefined }
}

function Workspace({ session, selectUser }: { session: Session; selectUser: (actor: string) => Promise<void> }) {
  const staff = session.user.role === "it" || session.user.role === "developer"
  const [route, setRoute] = useState(() => readRoute(staff))
  const [items, setItems] = useState(session.items)
  const [tickets, setTickets] = useState<Ticket[]>([])
  const [ready, setReady] = useState(false)
  const [pending, setPending] = useState(false)
  const [message, setMessage] = useState("")
  const [error, setError] = useState("")
  const [request, revalidate] = useState(0)
  const firstSubmission = useRef("")
  const lastTicket = useRef("")
  const detail = route.page === "tiket" ? route.id : undefined
  const ticket = tickets.find(value => value.id === detail)
  const selected = route.id ? items.find(item => item.ref === route.id) : items[0]
  const current = { ...session, items }

  const refresh = useCallback(() => {
    setPending(true)
    revalidate(attempt => attempt + 1)
  }, [])

  const accept = useCallback((updated: Ticket) => {
    setTickets(list => list.some(value => value.id === updated.id)
      ? list.map(value => value.id === updated.id && value.version <= updated.version ? updated : value)
      : [updated, ...list])
  }, [])

  useEffect(() => {
    function navigate() {
      const next = readRoute(staff)
      setError("")
      setRoute(next)
      if (next.id !== firstSubmission.current) firstSubmission.current = ""
      if (next.id) setMessage("")
    }
    window.addEventListener("hashchange", navigate)
    return () => window.removeEventListener("hashchange", navigate)
  }, [staff])

  useEffect(() => {
    const title = route.page === "app" ? selected?.title || "Aplikasi"
      : route.page === "lapor" ? "Pusat bantuan"
      : detail || (staff ? "Antrean tiket" : "Tiket saya")
    document.title = title + " | Tara"
  }, [route.page, selected?.title, detail, staff])

  useEffect(() => {
    const previous = lastTicket.current
    lastTicket.current = detail ?? ""
    const frame = requestAnimationFrame(() => {
      const returnTo = previous && route.page === "tiket" && !detail
        ? document.querySelector<HTMLElement>('[data-testid="ticket-' + previous + '"]') : null
      if (returnTo) {
        returnTo.focus()
      } else {
        window.scrollTo(0, 0)
        document.querySelector<HTMLElement>("main")?.focus({ preventScroll: true })
      }
    })
    return () => cancelAnimationFrame(frame)
  }, [route, detail])

  useEffect(() => {
    let stopped = false
    let timer: number
    let fetching = false
    const token = session.token
    async function load() {
      if (fetching || stopped) return
      window.clearTimeout(timer)
      fetching = true
      let delay = 5500
      try {
        if (detail) {
          const updated = await getTicket(token, detail)
          if (stopped) return
          accept(updated)
          if (updated.status === "CLOSED") {
            delay = 0
            if (!staff) {
              const next = await getItems(token)
              if (!stopped) setItems(next)
            }
          } else if (active(updated) || updated.staff?.reconciling) delay = 800
        } else {
          const [all, next] = await Promise.all([
            getTickets(token),
            route.page === "app" ? getItems(token) : null,
          ])
          if (stopped) return
          setTickets(all)
          if (next) setItems(next)
          if (all.some(active)) delay = 1400
          else if (route.page === "app") delay = 12000
        }
        if (!stopped) setError("")
      } catch (err) {
        if (stopped) return
        setError(explain(err))
        if (err instanceof ApiError && [403, 404].includes(err.status)) {
          if (detail) setTickets(list => list.filter(value => value.id !== detail))
          delay = 0
        }
      } finally {
        fetching = false
        if (!stopped) {
          setReady(true)
          setPending(false)
          if (delay) timer = window.setTimeout(() => { if (!document.hidden) load() }, delay)
        }
      }
    }
    function visible() { if (!document.hidden) load() }
    load()
    document.addEventListener("visibilitychange", visible)
    window.addEventListener("online", load)
    return () => {
      stopped = true
      window.clearTimeout(timer)
      document.removeEventListener("visibilitychange", visible)
      window.removeEventListener("online", load)
    }
  }, [session.token, detail, route, staff, request, accept])

  function onSent(created: Ticket) {
    firstSubmission.current = created.id
    accept(created)
    window.location.hash = "tiket/" + created.id
  }

  const submit: SubmitAction = async (action, fields) => {
    if (!ticket) return
    try {
      const result = await updateTicket(session.token, ticket, action, fields)
      if ("transferred" in result) {
        setTickets(list => list.filter(value => value.id !== result.id))
        setMessage("Tiket " + result.id + " sudah dialihkan ke " + teamName[result.team] + ".")
        window.location.hash = "tiket"
      } else {
        accept(result)
      }
      refresh()
    } catch (err) {
      if (err instanceof ApiError && [404, 409].includes(err.status)) refresh()
      throw err
    }
  }

  return (
    <>
      <a className="skip" href="#utama" onClick={event => {
        event.preventDefault()
        document.getElementById("utama")?.focus()
      }}>Langsung ke isi</a>
      <Header session={current} page={route.page} selectUser={selectUser} staff={staff} />
      <main id="utama" className="wrap" tabIndex={-1}>
        {error && <ErrorMessage message={error} retry={pending ? undefined : refresh} />}
        {route.page === "app" && <Work
          key={route.id || "app"} selected={selected} session={current} tickets={tickets} refresh={refresh} pending={pending} onSent={onSent}
        />}
        {route.page === "lapor" && (
          <div className="portal-grid">
            <Report session={current} onSent={onSent} />
            {ready && !error && <OpenTickets tickets={tickets} />}
          </div>
        )}
        {route.page === "tiket" && (
          detail ? ticket
            ? <Detail key={ticket.id} ticket={ticket} session={current} submit={submit} onSent={onSent} fresh={firstSubmission.current === ticket.id} />
            : error
              ? <a href="#tiket" className="text-link">Kembali ke daftar tiket</a>
              : <p role="status">Memuat rincian tiket…</p>
          : ready ? <>
            {message && <div role="status" className="transferred">{message}</div>}
            <Queue tickets={tickets} staff={staff} refresh={refresh} refreshing={pending} />
          </> : <p role="status">Memuat tiket…</p>
        )}
      </main>
      <SessionInfo session={current} />
    </>
  )
}

export default function Home() {
  const [session, setSession] = useState<Session>()
  const [error, setError] = useState("")
  const started = useRef(false)

  async function init() {
    setError("")
    try {
      const actor = sessionStorage.getItem("tara.actor") || undefined
      setSession(await signIn(actor))
    } catch (err) {
      setError(explain(err))
    }
  }

  useEffect(() => {
    if (!started.current) {
      started.current = true
      init()
    }
    function expired() {
      setSession(undefined)
      setError("Sesi habis. Buka kembali ruang simulasi untuk melanjutkan.")
    }
    window.addEventListener("session-expired", expired)
    return () => window.removeEventListener("session-expired", expired)
  }, [])

  async function selectUser(actor: string) {
    const next = await signIn(actor)
    sessionStorage.setItem("tara.actor", actor)
    history.replaceState(null, "", next.user.team ? "#tiket" : "#app")
    setSession(next)
  }

  return (
    <MotionConfig reducedMotion="user">
      <IconContext.Provider value={{ size: 20, "aria-hidden": true }}>
        {session
          ? <Workspace key={session.token} session={session} selectUser={selectUser} />
          : <main className="wrap startup">
              <Tara />
              <h1>Tara</h1>
              {error
                ? <ErrorMessage message={error} retry={init} />
                : <p role="status">Memuat ruang simulasi…</p>}
              <noscript>Aktifkan JavaScript untuk mengirim dan melihat laporan.</noscript>
            </main>}
      </IconContext.Provider>
    </MotionConfig>
  )
}
