import { useEffect, useRef, useState, type KeyboardEvent } from "react"
import { GearSixIcon, MagnifyingGlassIcon, SealCheckIcon } from "@phosphor-icons/react"
import { api, type Page, type ProjectSummary, type TicketRow } from "./api"
import { useData, type Loaded } from "./data"
import { go, link } from "./route"
import { Button, Empty, ErrorText, Failed, Loading, Old, Segments, Status, Tag, useAction, useAuth, When } from "./ui"
import { Ticket } from "./ticket"
import { ago, ticketState } from "./words"

const FILTERS = [
  { value: "todo", label: "Perlu ditangani" }, { value: "waiting", label: "Menunggu" },
  { value: "done", label: "Selesai" }, { value: "semua", label: "Semua" },
] as const
type Filter = typeof FILTERS[number]["value"]

export function Inbox({ id, query, projects }: { id?: string; query: URLSearchParams; projects: Loaded<ProjectSummary[]> }) {
  const site = query.get("situs") ?? ""
  const q = query.get("q") ?? ""
  const status = (FILTERS.find(filter => filter.value === query.get("status"))?.value ?? "todo") as Filter
  const keep = { situs: site, status: status === "todo" ? "" : status, q }
  const filter = { project: site, status: status === "semua" ? "" : status, q }
  const key = "tickets/" + JSON.stringify(filter)
  const list = useData<Page<TicketRow>>(key, signal => api.tickets(filter, null, signal), true)

  // Older pages are kept apart so refreshing the first page never drops them.
  const [more, setMore] = useState<{ key: string; items: TicketRow[]; next: string | null } | null>(null)
  const older = more?.key === key ? more : null
  const next = older ? older.next : list.data?.next ?? null
  const first = new Set(list.data?.items.map(ticket => ticket.id))
  const items = [...list.data?.items ?? [], ...older?.items.filter(ticket => !first.has(ticket.id)) ?? []]
  const extend = useAction()
  const loadMore = () => extend.run(async () => {
    const page = await api.tickets(filter, next)
    setMore({ key, items: [...older?.items ?? [], ...page.items], next: page.next })
  })

  const [text, setText] = useState(q)
  const typed = useRef(q)
  useEffect(() => { if (q !== typed.current) { typed.current = q; setText(q) } }, [q])
  useEffect(() => {
    if (text.trim() === q) return
    const timer = window.setTimeout(() => {
      typed.current = text.trim()
      go(link(id ? "tiket/" + id : "tiket", { ...keep, q: text.trim() }), true)
    }, 250)
    return () => window.clearTimeout(timer)
  })

  const search = useRef<HTMLInputElement>(null)
  const rows = useRef<HTMLUListElement>(null)
  const [spot, setSpot] = useState<string | null>(null)
  const current = items.some(ticket => ticket.id === spot) ? spot : items.some(ticket => ticket.id === id) ? id! : items[0]?.id
  const focusRow = (ticket?: string | null) => {
    const row = rows.current?.querySelector<HTMLElement>(`[data-id="${CSS.escape(ticket ?? "")}"]`)
      ?? rows.current?.querySelector<HTMLElement>("[data-id]")
    row?.focus()
    return Boolean(row)
  }

  useEffect(() => {
    const press = (event: globalThis.KeyboardEvent) => {
      const target = event.target as HTMLElement
      if (event.defaultPrevented || event.ctrlKey || event.metaKey || event.altKey || document.querySelector("dialog[open]")) return
      if (event.key === "Escape" && id && target.closest(".reading")) {
        event.preventDefault()
        if (!focusRow(id) || getComputedStyle(rows.current!.closest(".list")!).display === "none") go(link("tiket", keep))
      }
      if (target.matches("input,textarea,select")) return
      if (event.key === "/") { event.preventDefault(); search.current?.focus() }
      else if (event.key === "j" || event.key === "k") { event.preventDefault(); move(event.key === "j" ? 1 : -1) }
    }
    document.addEventListener("keydown", press)
    return () => document.removeEventListener("keydown", press)
  })
  const move = (step: number) => {
    const links = [...rows.current?.querySelectorAll<HTMLElement>("[data-id]") ?? []]
    const here = links.indexOf(document.activeElement as HTMLElement)
    const at = here >= 0 ? here + step : links.findIndex(item => item.dataset.id === current)
    links[Math.min(links.length - 1, Math.max(0, at))]?.focus()
  }
  const keys = (event: KeyboardEvent) => {
    const links = rows.current!.querySelectorAll<HTMLElement>("[data-id]")
    if (event.key === "ArrowDown") move(1)
    else if (event.key === "ArrowUp") move(-1)
    else if (event.key === "Home") links[0]?.focus()
    else if (event.key === "End") links[links.length - 1]?.focus()
    else return
    event.preventDefault()
  }

  const chosen = projects.data?.find(project => project.id === site)
  const row = items.find(ticket => ticket.id === id)
  const seen = () => { void list.refresh(); void projects.refresh() }
  return (
    <div className="inbox" data-open={id ? "" : undefined}>
      <h1 className="visually-hidden">Tiket{chosen && " " + chosen.name}</h1>
      <section className="list" aria-label="Daftar tiket">
        <header>
          <div className="list-title">
            <p aria-hidden="true">{chosen?.name ?? "Semua tiket"}</p>
            {chosen?.sample && <Tag>Contoh</Tag>}
            {chosen && <a className="icon-button" href={link("situs/" + chosen.id)} aria-label={"Pengaturan " + chosen.name} title="Pengaturan situs"><GearSixIcon aria-hidden="true" /></a>}
          </div>
          <div className="list-tools">
            <div className="search">
              <MagnifyingGlassIcon aria-hidden="true" />
              <input ref={search} type="search" aria-label="Cari tiket" placeholder="Cari isi laporan" value={text}
                onChange={event => setText(event.target.value)}
                onKeyDown={event => { if (event.key === "ArrowDown") { event.preventDefault(); focusRow(current) } }} />
              <kbd aria-hidden="true">/</kbd>
            </div>
            <select aria-label="Situs" value={site} onChange={event => go(link("tiket", { ...keep, situs: event.target.value }))}>
              <option value="">Semua situs</option>
              {projects.data?.map(project => <option key={project.id} value={project.id}>{project.name}</option>)}
            </select>
          </div>
          <Segments label="Status tiket" options={[...FILTERS]} value={status}
            onChange={value => go(link("tiket", { ...keep, status: value === "todo" ? "" : value }))} />
          <Old error={list.data ? list.error : undefined} />
        </header>

        {list.loading && <Loading rows={6} label="Memuat tiket" />}
        {!list.data && list.error && <Failed error={list.error} retry={() => void list.refresh()} />}
        {list.data && !items.length && <Nothing q={q} status={status} site={chosen} keep={keep} />}
        <ul ref={rows} onKeyDown={keys} className="rows">
          {items.map(ticket => (
            <li key={ticket.id}>
              <a href={link("tiket/" + ticket.id, keep)} data-id={ticket.id} aria-current={ticket.id === id ? "true" : undefined}
                className={ticket.unread ? "unread" : undefined} tabIndex={ticket.id === current ? 0 : -1} onFocus={() => setSpot(ticket.id)}>
                <span className="row-top">
                  <span className="row-site">
                    {ticket.unread && <i className="dot" aria-hidden="true" />}
                    {ticket.unread && <span className="visually-hidden">Belum dibaca. </span>}
                    {ticket.project.name}{ticket.page && <span className="row-page">{ticket.page}</span>}
                  </span>
                  <When at={ticket.created_at}>{ago(ticket.created_at)}</When>
                </span>
                <span className="row-message">{ticket.message}</span>
                <span className="row-bottom">
                  <Status state={ticketState(ticket)} />
                  {ticket.verified_identity && <span className="verified" title="Identitas pelapor dipastikan situsnya"><SealCheckIcon aria-hidden="true" /><span className="visually-hidden">Identitas terverifikasi</span></span>}
                  {ticket.test && <Tag>Uji</Tag>}
                </span>
              </a>
            </li>
          ))}
        </ul>
        {next && <div className="more"><Button type="button" kind="plain" busy={extend.busy} onClick={() => void loadMore()}>Tampilkan tiket lebih lama</Button></div>}
        <ErrorText>{extend.error}</ErrorText>
        {items.length > 1 && <p className="keys" aria-hidden="true"><kbd>↑</kbd><kbd>↓</kbd> pindah <kbd>Enter</kbd> buka <kbd>Esc</kbd> kembali ke daftar</p>}
      </section>

      <section className="reading" aria-label="Isi tiket">
        {id ? <Ticket key={id} id={id} updated={row?.updated_at} unread={row?.unread ?? false} back={link("tiket", keep)} seen={seen} />
          : list.data && items.length > 0 && (
            <Empty title="Pilih satu tiket" mood="idle">Isi laporan, bukti dari browser, dan riwayatnya tampil di sini.</Empty>
          )}
      </section>
    </div>
  )
}

function Nothing({ q, status, site, keep }: { q: string; status: Filter; site?: ProjectSummary; keep: Record<string, string> }) {
  if (q) {
    return (
      <Empty title={`Tidak ada yang cocok dengan "${q}"`}
        action={status !== "semua" && <a className="button plain" href={link("tiket", { ...keep, status: "semua" })}>Cari di semua status</a>}>
        Coba kata lain dari isi laporannya.
      </Empty>
    )
  }
  if (site?.sample && site.status !== "disabled" && status !== "done") return <Practice site={site} keep={keep} />
  if (site?.status === "waiting") {
    return (
      <Empty title="Situs ini belum terpasang" action={<a className="button main" href={link("situs/" + site.id + "/pasang")}>Lanjutkan pemasangan</a>}>
        Laporan bisa masuk setelah potongan kode Tara terlihat di situsnya.
      </Empty>
    )
  }
  const text = {
    todo: ["Tidak ada yang perlu ditangani", "Laporan baru akan muncul di sini begitu masuk."],
    waiting: ["Tidak ada yang sedang ditunggu", "Tiket yang menunggu jawaban atau konfirmasi pelapor tampil di sini."],
    done: ["Belum ada yang selesai", "Tiket selesai setelah pelapor atau tim memastikan hasilnya."],
    semua: ["Belum ada laporan", "Laporan dari situsmu akan muncul di sini."],
  }[status]
  return (
    <Empty title={text[0]} mood={status === "todo" ? "idle" : undefined}
      action={status !== "semua" && <a className="button plain" href={link("tiket", { ...keep, status: "semua" })}>Lihat semua tiket</a>}>
      {text[1]}
    </Empty>
  )
}

/** The sample shop needs no installation. Its report is the quickest way to see what Tara does. */
function Practice({ site, keep }: { site: ProjectSummary; keep: Record<string, string> }) {
  const { session } = useAuth()
  const project = useData("project/" + site.id, signal => api.project(site.id, signal))
  return (
    <Empty title="Coba laporkan masalah di toko latihan" mood="idle" action={<>
      {project.data && <a className="button main" href={`${session.intake_origin}/sample/${project.data.site_key}`} target="_blank" rel="noreferrer noopener">Buka toko latihan</a>}
      <a className="button plain" href={link("tiket", { ...keep, status: "done" })}>Lihat contoh tiket selesai</a>
    </>}>
      Tombol Bayar di sana sengaja dibuat gagal sampai perbaikannya dirilis. Klik, lalu laporkan lewat tombol di pojok halaman. Laporanmu masuk ke daftar ini.
    </Empty>
  )
}
