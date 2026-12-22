"use client"

import { useState } from "react"
import {
  ArrowClockwiseIcon, CaretRightIcon, MagnifyingGlassIcon, PlusIcon, TicketIcon,
} from "@phosphor-icons/react"
import type { Ticket } from "@/lib/api"
import { active, dateLabel, elapsed, siteName, teamName } from "@/lib/labels"
import { StatusBadge } from "./shared"

export function TicketRows({ tickets, staff = false }: { tickets: Ticket[]; staff?: boolean }) {
  return (
    <ul className="tickets">
      {tickets.map(ticket => (
        <li key={ticket.id}>
          <a href={"#tiket/" + ticket.id} className="ticket-line" data-testid={"ticket-" + ticket.id}>
            <div className="ticket-main">
              <div><code>{ticket.id}</code><span>{siteName(ticket.site)}</span>
                {ticket.staff && <span>{ticket.staff.reporter.department}</span>}
              </div>
              <strong>{ticket.title}</strong>
              <p>{ticket.message}</p>
            </div>
            <div className="ticket-state">
              <StatusBadge status={ticket.status} />
              {staff && ticket.staff?.reason && <code>{ticket.staff.reason}</code>}
            </div>
            {staff && <div className="handler">
              <strong>{ticket.owner?.name ?? (ticket.team ? teamName[ticket.team] : "Tara")}</strong>
              <span>{ticket.staff?.service || siteName(ticket.site)}</span>
            </div>}
            <time dateTime={ticket.created_at} title={dateLabel(ticket.created_at)}>
              {ticket.closed_at ? dateLabel(ticket.closed_at) : elapsed(ticket.created_at)}
            </time>
            <CaretRightIcon size={16} weight="bold" />
          </a>
        </li>
      ))}
    </ul>
  )
}

export function OpenTickets({ tickets }: { tickets: Ticket[] }) {
  const open = tickets.filter(ticket => ticket.status !== "CLOSED")
  return (
    <aside className="open-tickets">
      <h2>Tiket terbuka</h2>
      {open.length
        ? <TicketRows tickets={open.slice(0, 4)} />
        : <p>Belum ada tiket terbuka. Laporan yang kamu kirim akan muncul di sini.</p>}
      <a href="#tiket" className="text-link">Lihat semua tiket</a>
    </aside>
  )
}

export function Queue({ tickets, staff, refresh, refreshing }: {
  tickets: Ticket[]
  staff: boolean
  refresh: () => void
  refreshing: boolean
}) {
  const [query, setQuery] = useState("")
  const [state, setState] = useState("")
  const [service, setService] = useState("")
  const services = new Set(tickets.map(ticket => ticket.staff?.service).filter(Boolean))
  const term = query.trim().toLowerCase()
  const shown = tickets.filter(ticket => {
    if (service && ticket.staff?.service !== service) return false
    if (state && !(state === "ACTIVE" ? active(ticket) : state === "OPEN" ? ticket.status !== "CLOSED" : ticket.status === state)) return false
    return [ticket.id, ticket.title, ticket.message, ticket.ref, siteName(ticket.site), ticket.staff?.reporter.name,
      ticket.staff?.reporter.department, ticket.owner?.name, ticket.staff?.reason, ticket.team && teamName[ticket.team]]
      .some(value => value?.toLowerCase().includes(term))
  })
  return (
    <section className={staff ? "queue staff" : "queue"}>
      <div className="heading-line">
        <h1>{staff ? "Antrean tiket" : "Tiket saya"}</h1>
        {staff
          ? <button className="button secondary" onClick={refresh} disabled={refreshing}>
              <ArrowClockwiseIcon />{refreshing ? "Memuat…" : "Muat ulang"}
            </button>
          : <a href="#lapor" className="button"><PlusIcon weight="bold" />Laporan baru</a>}
      </div>
      <div className="tools">
        <label className="search">Cari tiket
          <span>
            <MagnifyingGlassIcon size={19} />
            <input type="search" value={query} placeholder="Nomor, halaman, atau isi laporan" onChange={e => setQuery(e.target.value)} />
          </span>
        </label>
        {staff && <label>Layanan
          <select value={service} onChange={e => setService(e.target.value)}>
            <option value="">Semua layanan</option>
            {Array.from(services).map(name => <option key={name} value={name}>{name}</option>)}
          </select>
        </label>}
        <label>Status
          <select value={state} onChange={e => setState(e.target.value)}>
            <option value="">Semua status</option>
            <option value="OPEN">Belum selesai</option>
            <option value="ACTIVE">Sedang diproses</option>
            <option value="NEEDS_INFO">Perlu jawaban</option>
            <option value="ESCALATED">Ditangani tim</option>
            <option value="CLOSED">Selesai</option>
          </select>
        </label>
      </div>
      {shown.length > 0 ? (
        <div className="ticket-table">
          <div aria-hidden="true" className="ticket-columns">
            <span>Laporan</span>
            <span>Status</span>
            {staff && <span>Penanggung jawab</span>}
            <span>Usia / selesai</span>
          </div>
          <TicketRows tickets={shown} staff={staff} />
        </div>
      ) : (
        <div className="blank">
          <TicketIcon weight="duotone" size={40} />
          {tickets.length ? <>
            <h2>Tidak ada tiket yang cocok</h2>
            <p>Coba kata kunci atau filter lain.</p>
            <button className="button secondary" onClick={() => { setQuery(""); setService(""); setState("") }}>
              Hapus filter
            </button>
          </> : <>
            <h2>{staff ? "Antrean masih kosong" : "Belum ada tiket"}</h2>
            <p>{staff
              ? "Tiket untuk timmu akan muncul di sini. Kamu bisa beralih profil untuk mencoba mengirim laporan."
              : "Kirim laporan dari halaman yang bermasalah atau lewat Pusat bantuan."}</p>
          </>}
        </div>
      )}
    </section>
  )
}
