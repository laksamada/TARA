import { useEffect, useState, type ReactNode } from "react"
import { CaretRightIcon, GitDiffIcon, PlugsIcon, PlusIcon, TrayIcon } from "@phosphor-icons/react"
import { api, type ProjectSummary, type TicketRow } from "./api"
import { useData, type Loaded } from "./data"
import { link } from "./route"
import { can, Empty, Failed, Loading, Old, Tag, useAuth, When } from "./ui"
import { ago, host, number, siteState, ticketState } from "./words"

export function Overview({ projects }: { projects: Loaded<ProjectSummary[]> }) {
  const { session } = useAuth()
  const owner = can(session.role, "owner")
  const tickets = useData("tickets/overview", signal => api.tickets({ status: "todo" }, null, signal), true)
  const code = can(session.role, "owner", "developer")
  const proposals = useData(code ? "proposals" : null, api.proposals, true).data
  const [all, setAll] = useState(false)
  useEffect(() => { void tickets.refresh() }, [projects.data?.reduce((sum, project) => sum + project.unread, 0)])

  if (projects.error && !projects.data) return <div className="page"><h1>Ringkasan</h1><Failed error={projects.error} retry={() => void projects.refresh()} /></div>
  if (!projects.data) return <div className="page"><h1>Ringkasan</h1><Loading rows={6} label="Memuat situs" /></div>

  const sites = projects.data
  const waiting = sites.filter(project => project.status === "waiting" && !project.sample)
  // A ticket whose proposal is already listed would ask for the same decision twice.
  const covered = new Set(proposals?.map(proposal => proposal.problem_id))
  const open = (tickets.data?.items ?? []).filter(ticket => ticket.status !== "code" || !covered.has(ticket.problem_id!))
  const shown = all ? open : open.slice(0, 5)
  const nothing = tickets.data && (!code || proposals) && !open.length && !waiting.length && !covered.size

  return (
    <div className="page overview">
      <header className="page-head">
        <h1>Yang perlu kamu tangani</h1>
        <Old error={projects.error ?? tickets.error} />
      </header>

      {!tickets.data && !tickets.error && <Loading rows={4} label="Memuat tiket" />}
      {nothing && (
        <Empty mood="idle" title={sites.some(project => !project.sample) ? "Tidak ada yang menunggumu" : "Pasang Tara di situs pertamamu"}
          action={!sites.some(project => !project.sample) && owner &&
            <a className="button main" href={link("situs/baru")}><PlusIcon aria-hidden="true" />Tambah situs</a>}>
          {sites.some(project => !project.sample)
            ? "Laporan baru akan muncul di sini begitu masuk."
            : owner ? "Cukup satu baris kode. Laporan dari situsmu akan muncul di sini."
              : "Pemilik organisasi belum menambahkan situs untukmu."}
        </Empty>
      )}

      <ul className="todo">
        {proposals?.map(proposal => (
          <Task key={proposal.id} href={link("masalah/" + proposal.problem_id)} icon={<GitDiffIcon aria-hidden="true" />}
            title={proposal.title} verb="Tinjau usulan">
            {proposal.project.name}. Usulan perbaikan dibuat {ago(proposal.created_at)}, belum diuji
          </Task>
        ))}
        {shown.map(ticket => <TicketTask key={ticket.id} ticket={ticket} code={code} />)}
        {waiting.map(project => (
          <Task key={project.id} href={link("situs/" + project.id + "/pasang")} icon={<PlugsIcon aria-hidden="true" />}
            title={project.name + " belum terpasang"} verb="Lanjutkan pemasangan">
            Tara belum terlihat di {project.origins[0] ? host(project.origins[0]) : "situs ini"}.
          </Task>
        ))}
      </ul>
      {/* The list holds one page. With more behind it, a number would be wrong. */}
      {tickets.data?.next ? <a className="button quiet" href={link("tiket")}>Lihat semua tiket</a> : open.length > shown.length && (
        <button type="button" className="button quiet" onClick={() => setAll(true)}>Tampilkan {number(open.length - shown.length)} tiket lagi</button>
      )}

      <section aria-labelledby="situs-judul" className="site-list">
        <header className="section-head">
          <h2 id="situs-judul">Semua situs</h2>
          {owner && sites.length > 0 && <a className="button plain" href={link("situs/baru")}><PlusIcon aria-hidden="true" />Tambah situs</a>}
        </header>
        {sites.length > 0 ? <Sites sites={sites} code={code} />
          : <p className="muted">Belum ada situs yang bisa kamu lihat.</p>}
      </section>
    </div>
  )
}

function Task({ href, icon, title, verb, children }: { href: string; icon: ReactNode; title: string; verb: string; children: ReactNode }) {
  return (
    <li>
      <a href={href}>
        <span className="task-icon">{icon}</span>
        <span className="task-text"><strong>{title}</strong><span>{children}</span></span>
        <span className="task-verb">{verb}<CaretRightIcon aria-hidden="true" /></span>
      </a>
    </li>
  )
}

function TicketTask({ ticket, code }: { ticket: TicketRow; code: boolean }) {
  return (
    <Task href={link("tiket/" + ticket.id)} icon={<TrayIcon aria-hidden="true" weight={ticket.unread ? "fill" : "regular"} />}
      title={ticket.message} verb={ticket.status === "it" ? "Tangani" : !code ? "Buka tiket" : ticket.status === "code" ? "Cari penyebab" : "Lanjutkan"}>
      {ticket.project.name}. {ticketState(ticket).label}, <When at={ticket.created_at}>{ago(ticket.created_at)}</When>
      {ticket.unread && ". Belum dibaca"}
    </Task>
  )
}

function Sites({ sites, code }: { sites: ProjectSummary[]; code: boolean }) {
  return (
    <table className="sites-table">
      <thead>
        <tr>
          <th scope="col">Situs</th><th scope="col">Status</th><th scope="col" className="num">Belum dibaca</th>
          <th scope="col" className="num">Terbuka</th>{code && <th scope="col" className="num">Usulan</th>}<th scope="col">Laporan terakhir</th>
        </tr>
      </thead>
      <tbody>
        {sites.map(site => {
          const state = siteState(site)
          return <tr key={site.id}>
            <th scope="row">
              <a href={link("tiket", { situs: site.id })}>{site.name}</a>{site.sample && <Tag>Contoh</Tag>}
              <small>{site.origins[0] ? host(site.origins[0]) : "Tanpa alamat"}</small>
            </th>
            <td data-label="Status">
              <a className={"site-state " + state.look} href={link("situs/" + site.id + (state.look === "waiting" ? "/pasang" : ""))}>{state.name}<span className="visually-hidden">, pengaturan {site.name}</span></a>
            </td>
            <td data-label="Belum dibaca" className="num" data-zero={!site.unread || undefined}>{number(site.unread)}</td>
            <td data-label="Terbuka" className="num" data-zero={!site.open || undefined}>{number(site.open)}</td>
            {code && <td data-label="Usulan" className="num" data-zero={!site.proposals || undefined}>{number(site.proposals)}</td>}
            <td data-label="Laporan terakhir">{site.last_report_at ? <When at={site.last_report_at}>{ago(site.last_report_at)}</When> : <span className="muted">Belum ada</span>}</td>
          </tr>
        })}
      </tbody>
    </table>
  )
}
