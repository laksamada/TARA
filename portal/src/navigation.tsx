import { useEffect, useState } from "react"
import {
  ArrowUpRightIcon, CheckCircleIcon, ListIcon, LockSimpleIcon,
  NotePencilIcon, TicketIcon, TrayIcon, UserPlusIcon, UsersIcon,
} from "@phosphor-icons/react"
import type { Project, ProjectId } from "./api"
import { Dialog, ProjectIcon } from "./shared"
import { Invite } from "./Sharing"

export type Filter = "all" | "handoff" | "done"
export type Route =
  | { view: "compose"; project?: ProjectId }
  | { view: "inbox"; filter: Filter }
  | { view: "ticket"; id: string }
  | { view: "join"; code: string }
  | { view: "forms" }
  | { view: "reports" }

export function readRoute(): Route {
  const [name, arg] = window.location.hash.slice(1).split("/")
  if (name === "gabung") return { view: "join", code: arg ?? "" }
  if (name === "app" && arg === "forms") return { view: "forms" }
  if (name === "app" && arg === "reports") return { view: "reports" }
  if (name === "tiket") {
    if (arg === "lanjutan") return { view: "inbox", filter: "handoff" }
    if (arg === "selesai") return { view: "inbox", filter: "done" }
    if (/^TA-[\w-]{1,56}$/i.test(arg)) return { view: "ticket", id: arg }
    return { view: "inbox", filter: "all" }
  }
  const project = name === "baru" && (arg === "forms" || arg === "reports" || arg === "other") ? arg : undefined
  return { view: "compose", project }
}

export const filters = {
  all: { name: "Kotak masuk", icon: TrayIcon, url: "#tiket" },
  handoff: { name: "Perlu tindak lanjut", icon: UsersIcon, url: "#tiket/lanjutan" },
  done: { name: "Selesai", icon: CheckCircleIcon, url: "#tiket/selesai" },
}

export function Brand() {
  return (
    <a href="#baru" className="brand" aria-label="Tara, buat laporan">
      <TicketIcon weight="fill" size={37} />
      <span>Tara</span>
    </a>
  )
}

function Links({ projects, route, close, invite }: {
  projects: Project[]; route: Route; close: () => void; invite: () => void
}) {
  const selected = route.view === "inbox" ? route.filter : route.view === "ticket" ? "all" : null
  return (
    <>
      <nav className="navigation" aria-label="Tiket">
        <a href="#baru" onClick={close} aria-current={route.view === "compose" ? "page" : undefined} data-testid="compose">
          <NotePencilIcon /> Laporan baru
        </a>
        {Object.entries(filters).map(([id, { name, url, icon: Icon }]) => (
          <a key={id} href={url} onClick={close} aria-current={selected === id ? "page" : undefined} data-testid={"inbox-" + id}>
            <Icon /> {name}
          </a>
        ))}
      </nav>
      <nav className="navigation projects" aria-label="Aplikasi terhubung">
        <p>Aplikasi terhubung</p>
        {projects.filter(p => p.id !== "other").map(project => (
          <a key={project.id} href={"#app/" + project.id} data-testid={"app-" + project.id}
            onClick={close} aria-current={route.view === project.id ? "page" : undefined}>
            <ProjectIcon id={project.id} /> {project.name} <ArrowUpRightIcon className="launch" size={16} />
          </a>
        ))}
      </nav>
      <div className="workspace">
        <strong><LockSimpleIcon size={19} /> Ruang latihan IT</strong>
        <button onClick={invite} data-testid="invite-open"><UserPlusIcon size={19} /> Undang rekan</button>
      </div>
    </>
  )
}

export function Navigation({ projects, route, csrf }: { projects: Project[]; route: Route; csrf: string }) {
  const [mobile, setMobile] = useState(() => matchMedia("(max-width: 850px)").matches)
  const [visible, setVisible] = useState(false)
  const [inviting, setInviting] = useState(false)
  useEffect(() => {
    const query = matchMedia("(max-width: 850px)")
    function change() {
      setVisible(false)
      setMobile(query.matches)
    }
    query.addEventListener("change", change)
    return () => query.removeEventListener("change", change)
  }, [])
  const close = () => setVisible(false)
  const links = <Links projects={projects} route={route} close={close} invite={() => { close(); setInviting(true) }} />
  return (
    <>
      {mobile ? (
        <header className="mobile-nav">
          <Brand />
          <button className="icon-button" aria-label="Buka menu" onClick={() => setVisible(true)}><ListIcon size={25} /></button>
          {visible && <Dialog title="Menu" close={close}>{links}</Dialog>}
        </header>
      ) : (
        <aside className="sidebar">
          <Brand />
          {links}
        </aside>
      )}
      {inviting && <Invite csrf={csrf} close={() => setInviting(false)} />}
    </>
  )
}
