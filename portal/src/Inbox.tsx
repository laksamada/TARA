import { useState } from "react"
import {
  ArrowRightIcon, CaretDownIcon, CaretRightIcon, MagnifyingGlassIcon,
  NotePencilIcon, TrayIcon,
} from "@phosphor-icons/react"
import { active, useRead, type Project, type Ticket } from "./api"
import { filters, type Filter } from "./navigation"
import { ErrorText, Loading, StatusMark, Time, statuses } from "./shared"

function pending(tickets: Ticket[]) {
  return tickets.some(active)
}

function TicketList({ tickets, projects }: { tickets: Ticket[]; projects: Project[] }) {
  return (
    <ul className="ticket-list">
      {tickets.map(ticket => {
        const project = projects.find(p => p.id === ticket.project)
        return (
          <li key={ticket.id}>
            <a href={"#tiket/" + ticket.id} data-testid={"ticket-" + ticket.id}>
              <div>
                <strong>{ticket.message}</strong>
                <div className="ticket-meta">
                  <span className="ref">{ticket.id}</span>
                  <span>{project?.name}</span>
                  <Time at={ticket.created_at} />
                </div>
              </div>
              <StatusMark status={ticket.status} />
              <CaretRightIcon className="chevron" size={18} />
            </a>
          </li>
        )
      })}
    </ul>
  )
}

const emptyText = {
  all: ["Belum ada tiket", "Tiket yang kamu kirim akan muncul di sini."],
  handoff: ["Tidak ada tiket yang menunggu tim", "Tiket yang perlu ditangani tim IT atau pengembang akan muncul di sini."],
  done: ["Belum ada tiket selesai", "Tiket dengan perbaikan terverifikasi atau penjelasan Tara akan muncul di sini."],
}

export function Recent({ projects }: { projects: Project[] }) {
  const { data, error, refresh } = useRead<Ticket[]>("tickets", pending)
  return (
    <section className="recent">
      <div className="row">
        <h2>Tiket terbaru</h2>
        <a href="#tiket" className="plain-link">Lihat semua <ArrowRightIcon size={17} /></a>
      </div>
      <ErrorText text={error} retry={refresh} />
      {!data && !error && <Loading>Memuat tiket…</Loading>}
      {data && (data.length ? <TicketList tickets={data.slice(0, 4)} projects={projects} /> : (
        <div className="empty recent-empty">
          <TrayIcon size={36} />
          <div><h3>{emptyText.all[0]}</h3><p>{emptyText.all[1]}</p></div>
        </div>
      ))}
    </section>
  )
}

function inFilter(ticket: Ticket, filter: Filter) {
  if (filter === "done") return ["closed", "resolved", "explained"].includes(ticket.status)
  if (filter === "handoff") return ticket.status === "it" || ticket.status === "developer"
  return true
}

export function Inbox({ projects, filter }: { projects: Project[]; filter: Filter }) {
  const { data, error, refresh } = useRead<Ticket[]>("tickets", pending)
  const [search, setSearch] = useState("")
  const [project, setProject] = useState("")
  const all = data?.filter(t => inFilter(t, filter)) ?? []
  const result = all.filter(ticket => {
    const text = [ticket.message, ticket.id, ticket.problem_id, ticket.jira_key, ticket.team, statuses[ticket.status].label]
      .join(" ").toLowerCase()
    return (!project || ticket.project === project) && text.includes(search.trim().toLowerCase())
  })

  return (
    <section className="page inbox">
      <div className="row page-title">
        <h1>{filters[filter].name}</h1>
        <a className="button" href="#baru"><NotePencilIcon /> Laporan baru</a>
      </div>
      <ErrorText text={error} retry={refresh} />
      {!data && !error && <Loading>Memuat tiket…</Loading>}
      {data && (all.length ? (
        <>
          <div className="tools">
            <label>
              <span>Cari tiket</span>
              <MagnifyingGlassIcon />
              <input type="search" value={search} onChange={event => setSearch(event.target.value)}
                placeholder="Pesan, nomor tiket, atau tim" data-testid="inbox-search" />
            </label>
            <label>
              <span>Filter aplikasi</span>
              <select value={project} onChange={event => setProject(event.target.value)} data-testid="inbox-project">
                <option value="">Semua aplikasi</option>
                {projects.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
              </select>
              <CaretDownIcon size={16} />
            </label>
          </div>
          {result.length ? <TicketList tickets={result} projects={projects} /> : (
            <div className="empty">
              <h2>Tiket tidak ditemukan</h2>
              <p>Coba kata kunci atau aplikasi lain.</p>
              <button className="plain-link" onClick={() => { setSearch(""); setProject("") }}>Hapus filter</button>
            </div>
          )}
        </>
      ) : (
        <div className="empty">
          <TrayIcon size={44} />
          <h2>{emptyText[filter][0]}</h2>
          <p>{emptyText[filter][1]}</p>
          {filter !== "all" && <a className="plain-link" href="#tiket">Kembali ke kotak masuk <ArrowRightIcon /></a>}
        </div>
      ))}
    </section>
  )
}
