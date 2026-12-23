import { useState, type ReactNode } from "react"
import { GearSixIcon, HouseIcon, ListIcon, TicketIcon, TrayIcon } from "@phosphor-icons/react"
import type { ProjectSummary } from "./api"
import type { Loaded } from "./data"
import { link } from "./route"
import { can, Dialog, useAuth } from "./ui"
import { siteState } from "./words"

type Props = { page: string; site?: string | null; projects: Loaded<ProjectSummary[]>; unread: number }

function Brand({ kit }: { kit: boolean }) {
  return (
    <a href={link("")} className="brand">
      <TicketIcon weight="fill" className="mark" aria-hidden="true" />Tara<span className="visually-hidden">, buka ringkasan</span>{kit && <small>Mode uji</small>}
    </a>
  )
}

export function Shell({ children, ...props }: Props & { children: ReactNode }) {
  const [menu, setMenu] = useState(false)
  const { page, unread } = props
  const { session } = useAuth()
  return (
    <div className="shell">
      <a className="skip" href="#isi" onClick={event => { event.preventDefault(); document.getElementById("isi")?.focus() }}>
        Lewati navigasi
      </a>
      <header className="rail"><Rail {...props} /></header>
      <nav className="tabbar" aria-label="Navigasi utama">
        <Brand kit={session.kit} />
        <a href={link("")} aria-current={page === "" ? "page" : undefined}><HouseIcon aria-hidden="true" />Ringkasan</a>
        <a href={link("tiket")} aria-current={page === "tiket" ? "page" : page === "masalah" ? "true" : undefined}>
          <TrayIcon aria-hidden="true" />Tiket{unread > 0 && <Count value={unread} />}
        </a>
        <button type="button" onClick={() => setMenu(true)} aria-haspopup="dialog" aria-current={["", "tiket", "masalah"].includes(page) ? undefined : "true"}><ListIcon aria-hidden="true" />Menu</button>
      </nav>
      {children}
      {menu && (
        <Dialog title="Menu" onClose={() => setMenu(false)}>
          <div className="menu" onClick={event => { if ((event.target as Element).closest("a")) setMenu(false) }}><Rail {...props} /></div>
        </Dialog>
      )}
    </div>
  )
}

function Count({ value }: { value: number }) {
  return <span className="count">{value > 99 ? "99+" : value}<span className="visually-hidden"> belum dibaca</span></span>
}

function Rail({ page, site, projects, unread }: Props) {
  const { session } = useAuth()
  const owner = can(session.role, "owner")
  const item = (href: string, name: string, here: boolean, extra?: ReactNode) => (
    <a href={href} aria-current={here ? "page" : undefined}><span className="name">{name}</span>{extra}</a>
  )
  return (
    <>
      <Brand kit={session.kit} />
      <nav aria-label="Navigasi">
        {item(link(""), "Ringkasan", page === "")}
        {item(link("tiket"), "Tiket", page === "masalah" || page === "tiket" && !site, unread > 0 && <Count value={unread} />)}
      </nav>
      <nav aria-label="Situs" className="sites">
        <h2>Situs</h2>
        {projects.data?.map(project => (
          <div className="site-row" key={project.id} data-here={site === project.id || undefined}>
            <a href={link("tiket", { situs: project.id })} title={`${project.name}. ${siteState(project).name}`}
              className={siteState(project).look === "connected" ? undefined : "off"}
              aria-current={site === project.id ? (page === "tiket" ? "page" : "true") : undefined}>
              <span className="name">{project.name}</span>
              {siteState(project).look !== "connected" && <span className="visually-hidden">{siteState(project).name}</span>}
              {project.unread > 0 && <Count value={project.unread} />}
            </a>
            <a className="gear" href={link("situs/" + encodeURIComponent(project.id))} aria-label={"Pengaturan " + project.name}
              title="Pengaturan"><GearSixIcon aria-hidden="true" /></a>
          </div>
        ))}
        {projects.loading && <span className="rail-loading" aria-hidden="true" />}
        {owner && <a href={link("situs/baru")} aria-current={page === "situs" && site === "baru" ? "page" : undefined}><span className="name"><span aria-hidden="true">+ </span>Tambah situs</span></a>}
      </nav>
      <nav aria-label="Organisasi" className="foot">
        {session.kit && session.role !== "it" && item(link("uji"), "Panel uji", page === "uji")}
        {item(link("tim"), "Tim", page === "tim")}
        {owner && item(link("aktivitas"), "Aktivitas", page === "aktivitas")}
        <a href={link("akun")} aria-current={page === "akun" ? "page" : undefined}>
          <span className="visually-hidden">Akun </span>
          <span className="name">{session.user.name}<small>{session.org.name}</small></span>
        </a>
      </nav>
    </>
  )
}
