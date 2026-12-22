import { useState, type ReactNode } from "react"
import {
  ClockCounterClockwiseIcon, FlaskIcon, GearSixIcon, ListIcon, PlusIcon, ProhibitIcon, SquaresFourIcon, TicketIcon, TrayIcon,
  UserCircleIcon, UsersThreeIcon, PlugsIcon,
} from "@phosphor-icons/react"
import type { ProjectSummary } from "./api"
import type { Loaded } from "./data"
import { link } from "./route"
import { can, Dialog, useAuth } from "./ui"
import { initials, siteState } from "./words"

type Props = { page: string; site?: string | null; projects: Loaded<ProjectSummary[]>; unread: number }

export function Brand() {
  return <><TicketIcon weight="fill" className="mark" aria-hidden="true" /><span>Tara</span></>
}

export function Shell({ children, ...props }: Props & { children: ReactNode }) {
  const [menu, setMenu] = useState(false)
  const { page, unread } = props
  return (
    <div className="shell">
      <a className="skip" href="#isi" onClick={event => { event.preventDefault(); document.getElementById("isi")?.focus() }}>
        Lewati navigasi
      </a>
      <header className="rail"><Rail {...props} /></header>
      {children}
      <nav className="tabbar" aria-label="Navigasi utama">
        <a href={link("")} aria-current={page === "" ? "page" : undefined}><SquaresFourIcon aria-hidden="true" />Ringkasan</a>
        <a href={link("tiket")} aria-current={page === "tiket" ? "page" : undefined}>
          <TrayIcon aria-hidden="true" />Tiket{unread > 0 && <Count value={unread} />}
        </a>
        <button type="button" onClick={() => setMenu(true)} aria-haspopup="dialog"><ListIcon aria-hidden="true" />Menu</button>
      </nav>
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
  const item = (href: string, name: string, icon: ReactNode, here: boolean, extra?: ReactNode) => (
    <a href={href} aria-current={here ? "page" : undefined} title={name}>{icon}<span className="name">{name}</span>{extra}</a>
  )
  return (
    <>
      <a href={link("")} className="brand" aria-label="Tara, buka ringkasan"><Brand /></a>
      {session.kit && <p className="kit-label">Mode uji</p>}
      <nav aria-label="Navigasi">
        {item(link(""), "Ringkasan", <SquaresFourIcon aria-hidden="true" />, page === "")}
        {item(link("tiket"), "Tiket", <TrayIcon aria-hidden="true" />, page === "tiket" && !site, unread > 0 && <Count value={unread} />)}
      </nav>
      <nav aria-label="Situs" className="sites">
        <h2>Situs</h2>
        {projects.data?.map(project => (
          <div className="site-row" key={project.id} data-here={site === project.id || undefined}>
            <a href={link("tiket", { situs: project.id })} title={`${project.name}. ${siteState(project).name}`}
              aria-current={site === project.id ? (page === "tiket" ? "page" : "true") : undefined}>
              <span className="monogram" aria-hidden="true">
                {initials(project.name)}
                {siteState(project).look === "waiting" && <PlugsIcon weight="fill" />}
                {project.status === "disabled" && <ProhibitIcon weight="bold" />}
              </span>
              <span className="name">{project.name}</span>
              {siteState(project).look !== "connected" && <span className="visually-hidden">{siteState(project).name}</span>}
              {project.unread > 0 && <Count value={project.unread} />}
            </a>
            <a className="gear" href={link("situs/" + encodeURIComponent(project.id))} aria-label={"Pengaturan " + project.name}
              title="Pengaturan"><GearSixIcon aria-hidden="true" /></a>
          </div>
        ))}
        {projects.loading && <span className="rail-loading" aria-hidden="true" />}
        {owner && item(link("situs/baru"), "Tambah situs", <PlusIcon aria-hidden="true" />, page === "situs" && site === "baru")}
      </nav>
      <nav aria-label="Organisasi" className="foot">
        {session.kit && session.role !== "it" && item(link("uji"), "Panel uji", <FlaskIcon aria-hidden="true" />, page === "uji")}
        {item(link("tim"), "Tim", <UsersThreeIcon aria-hidden="true" />, page === "tim")}
        {owner && item(link("aktivitas"), "Aktivitas", <ClockCounterClockwiseIcon aria-hidden="true" />, page === "aktivitas")}
        <a href={link("akun")} aria-current={page === "akun" ? "page" : undefined} title="Akun">
          <UserCircleIcon aria-hidden="true" />
          <span className="name">{session.user.name}<small>{session.org.name}</small></span>
        </a>
      </nav>
    </>
  )
}
