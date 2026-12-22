import { StrictMode, useCallback, useEffect, useRef, useState } from "react"
import { flushSync } from "react-dom"
import { createRoot } from "react-dom/client"
import { domAnimation, LazyMotion, MotionConfig } from "motion/react"
import "@fontsource/fira-sans/400.css"
import "@fontsource/fira-sans/500.css"
import "@fontsource/fira-sans/600.css"
import "@fontsource-variable/fira-code/index.css"
import "./css/base.css"
import "./css/shell.css"
import "./css/inbox.css"
import "./css/problem.css"
import "./css/pages.css"
import { api, ApiError, onSignedOut, setToken, type Guest, type Session } from "./api"
import { forget, peek, useData } from "./data"
import { link, go, useRoute } from "./route"
import { AuthProvider, Button, can, Empty, Toasts, useAuth } from "./ui"
import { Shell } from "./shell"
import { InvitePage, LoginPage, ResetPage, SignupPage } from "./auth"
import { Overview } from "./overview"
import { Inbox } from "./inbox"
import { ProblemPage } from "./problem"
import { NewSite } from "./newsite"
import { SitePage } from "./site"
import { TeamPage } from "./team"
import { ActivityPage } from "./activity"
import { AccountPage, watchInstall } from "./account"
import { KitPage } from "./kit"

watchInstall()
const PUBLIC = ["masuk", "daftar", "undangan", "sandi"]

function App() {
  const route = useRoute()
  const [state, setState] = useState<Session | Guest | null>(null)
  const [failure, setFailure] = useState<ApiError | null>(null)
  const [expired, setExpired] = useState(false)
  const session = state?.user ? state : null

  const last = useRef("")
  const enter = useCallback((next: Session) => {
    const who = next.user.id + next.org.id
    // Another person or organisation must never see records kept from the previous one.
    if (last.current && last.current !== who) forget()
    last.current = who
    setToken(next.csrf)
    setExpired(false)
    setState(next)
  }, [])
  const load = useCallback(async () => {
    setFailure(null)
    try {
      const next = await api.session()
      if (next.user) enter(next)
      else { setToken(""); setState(next) }
    } catch (error) {
      setFailure(error instanceof ApiError ? error : new ApiError(0, "Tara tidak bisa dibuka."))
    }
  }, [enter])
  const leave = useCallback(async () => {
    setToken("")
    // The workspace must be gone first, or it would ask for data once more and report an expired session.
    flushSync(() => setState({ user: null, signup: false, kit: false }))
    forget()
    go("#/masuk", true)
    await load()
  }, [load])

  useEffect(() => {
    void load()
    // Drafts and the address stay, so the person can continue after signing in again.
    onSignedOut(() => {
      setToken("")
      setExpired(true)
      setState({ user: null, signup: false, kit: false })
      void api.session().then(next => { if (!next.user) setState(next) }).catch(() => {})
    })
  }, [load])

  if (failure) {
    return (
      <main className="startup" id="isi">
        <h1>Tara belum bisa dibuka</h1>
        <p>{failure.message}</p>
        <Button type="button" onClick={() => void load()}>Coba lagi</Button>
      </main>
    )
  }
  if (!state) return <main className="startup" id="isi"><h1 className="visually-hidden">Tara</h1><p role="status" className="loading muted">Membuka Tara</p></main>

  const page = route.path[0]
  if (page === "undangan" && route.path[1]) return <InvitePage code={route.path[1]} session={session} enter={enter} />
  if (page === "sandi" && route.path[1]) return <ResetPage code={route.path[1]} enter={enter} />
  if (!session) {
    return page === "daftar"
      ? <SignupPage open={(state as Guest).signup} enter={enter} />
      : <LoginPage signup={(state as Guest).signup} expired={expired} enter={enter} />
  }
  return (
    <AuthProvider key={session.user.id + session.org.id} session={session} setSession={enter}>
      <Workspace leave={leave} />
    </AuthProvider>
  )
}

function Workspace({ leave }: { leave: () => Promise<void> }) {
  const { session } = useAuth()
  const route = useRoute()
  const [page = "", id, section] = route.path
  const projects = useData("projects", api.projects, true)
  const unread = projects.data?.reduce((sum, project) => sum + project.unread, 0) ?? 0
  const main = useRef<HTMLElement>(null)
  const place = page + (page === "situs" || page === "masalah" ? "/" + id : "")
  const previous = useRef(place)

  useEffect(() => {
    // An invitation or reset link opens its own page. This screen may hear about the new address first.
    if (PUBLIC.includes(page) && !(id && (page === "undangan" || page === "sandi"))) go("#/", true)
  }, [page, id])
  useEffect(() => {
    if (previous.current === place) return
    previous.current = place
    window.scrollTo(0, 0)
    main.current?.focus({ preventScroll: true })
  }, [place])
  useEffect(() => {
    const site = id ? peek<{ name: string }>("project/" + id)?.name : undefined
    const names: Record<string, string> = {
      "": "Ringkasan", tiket: "Tiket", masalah: "Masalah " + (id ?? ""), tim: "Tim", aktivitas: "Aktivitas", akun: "Akun", uji: "Panel uji",
      situs: id === "baru" ? "Tambah situs" : site ?? "Situs",
    }
    document.title = (unread ? `(${unread}) ` : "") + (names[page] ?? "Tidak ditemukan") + " | Tara"
  })

  const owner = can(session.role, "owner")
  let content
  if (page === "") content = <Overview projects={projects} />
  else if (page === "tiket") content = <Inbox id={id} query={route.query} projects={projects} />
  else if (page === "masalah" && id && can(session.role, "owner", "developer")) content = <ProblemPage key={id} id={id} />
  else if (page === "situs" && id === "baru" && owner) content = <NewSite query={route.query} projects={projects} />
  else if (page === "situs" && id) content = <SitePage key={id} id={id} section={section ?? "umum"} query={route.query} projects={projects} />
  else if (page === "tim") content = <TeamPage projects={projects.data ?? []} />
  else if (page === "aktivitas" && owner) content = <ActivityPage />
  else if (page === "akun") content = <AccountPage leave={leave} />
  else if (page === "uji" && session.kit && session.role !== "it") content = <KitPage />
  else {
    content = (
      <div className="page"><h1 className="visually-hidden">Tidak ditemukan</h1>
        <Empty title="Halaman ini tidak ada" action={<a className="button main" href={link("")}>Buka ringkasan</a>}>
          Alamatnya mungkin salah, atau peranmu tidak punya akses ke halaman ini.
        </Empty>
      </div>
    )
  }
  return (
    <Shell page={page} site={page === "situs" ? id : route.query.get("situs")} projects={projects} unread={unread}>
      <main ref={main} id="isi" tabIndex={-1}>{content}</main>
    </Shell>
  )
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <LazyMotion features={domAnimation} strict>
      <MotionConfig reducedMotion="user">
        <App />
        <Toasts />
      </MotionConfig>
    </LazyMotion>
  </StrictMode>,
)
