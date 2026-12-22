import { useEffect, useRef, useState } from "react"
import { createRoot } from "react-dom/client"
import { IconContext } from "@phosphor-icons/react"
import { domAnimation, LazyMotion, MotionConfig } from "motion/react"
import "@fontsource/fira-sans/latin-400.css"
import "@fontsource/fira-sans/latin-500.css"
import "@fontsource/fira-sans/latin-600.css"
import "@fontsource/fira-sans/latin-700.css"
import "@fontsource-variable/fira-code"
import "./layout.css"
import "./tickets.css"
import { useRead, type Session, type Ticket } from "./api"
import { Composer } from "./Composer"
import { Detail } from "./Detail"
import { Inbox } from "./Inbox"
import { ProjectPage } from "./Projects"
import { Join } from "./Sharing"
import { filters, Navigation, readRoute, type Route } from "./navigation"
import { ErrorText, Loading } from "./shared"
import { Tara } from "./Tara"

function title(route: Route, session: Session) {
  if (route.view === "compose") return "Laporan baru"
  if (route.view === "join") return "Undangan ruang kerja"
  if (route.view === "ticket") return route.id
  if (route.view === "inbox") return filters[route.filter].name
  return session.projects.find(project => project.id === route.view)?.name ?? "Aplikasi"
}

function Workspace({ session, onJoined }: { session: Session; onJoined: (value: Session) => void }) {
  const [route, setRoute] = useState(readRoute)
  const [initial, setInitial] = useState<Ticket>()
  const main = useRef<HTMLElement>(null)
  const prior = useRef<Route | null>(null)
  const pageTitle = title(route, session)
  const key = JSON.stringify(route)

  useEffect(() => {
    function navigate() {
      const next = readRoute()
      if (next.view !== "ticket") setInitial(undefined)
      setRoute(next)
    }
    window.addEventListener("hashchange", navigate)
    return () => window.removeEventListener("hashchange", navigate)
  }, [])

  useEffect(() => {
    document.title = pageTitle + " | Tara"
    const previous = prior.current
    prior.current = route
    if (!previous) return
    window.scrollTo(0, 0)
    if (!main.current?.contains(document.activeElement)) main.current?.focus({ preventScroll: true })
    if (previous.view === "ticket" && (route.view === "compose" || route.view === "inbox")) {
      const list = main.current!
      const observer = new MutationObserver(() => {
        const row = list.querySelector<HTMLElement>('[data-testid="ticket-' + previous.id + '"]')
        if (row && document.activeElement === list) row.focus()
        if (row || list.querySelector(".empty,.error")) observer.disconnect()
      })
      observer.observe(list, { childList: true, subtree: true })
      return () => observer.disconnect()
    }
  }, [route, pageTitle])

  function saved(ticket: Ticket) {
    setInitial(ticket)
    window.location.hash = "tiket/" + ticket.id
  }

  function report(reference?: string) {
    history.pushState({ reference }, "", "#baru/" + route.view)
    setRoute(readRoute())
  }

  if (route.view === "join") return (
    <Join key={key} code={route.code} csrf={session.csrf} done={value => {
      history.replaceState(null, "", location.pathname)
      if (value) onJoined(value)
      setRoute(readRoute())
    }} />
  )

  return (
    <div className="layout">
      <a href="#isi" className="skip" onClick={e => { e.preventDefault(); main.current?.focus() }}>Lewati navigasi</a>
      <Navigation projects={session.projects} route={route} csrf={session.csrf} />
      <main ref={main} id="isi" tabIndex={-1}>
        {route.view === "compose" && <Composer key={key} project={route.project} session={session} onSaved={saved}
          reference={route.project === "forms" ? history.state?.reference : undefined} />}
        {route.view === "inbox" && <Inbox key={key} projects={session.projects} filter={route.filter} />}
        {route.view === "ticket" && <Detail key={key} id={route.id} session={session}
          initial={initial?.id === route.id ? initial : undefined} />}
        {(route.view === "reports" || route.view === "forms") && (
          <ProjectPage key={key} session={session} id={route.view} report={report} />
        )}
      </main>
    </div>
  )
}

function App() {
  const { data, error, refresh, setData } = useRead<Session>("session")
  if (!data) return (
    <main className="startup">
      <Tara mood="idle" size={104} />
      <h1>Tara</h1>
      {error ? <ErrorText text={error} retry={refresh} /> : <Loading>Membuka ruang kerja…</Loading>}
    </main>
  )
  return <Workspace session={data} onJoined={value => { setData(value); refresh() }} />
}

createRoot(document.getElementById("root")!).render(
  <IconContext.Provider value={{ size: 20, "aria-hidden": true }}>
    <MotionConfig reducedMotion="user">
      <LazyMotion features={domAnimation} strict><App /></LazyMotion>
    </MotionConfig>
  </IconContext.Provider>
)
