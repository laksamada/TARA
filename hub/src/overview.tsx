import { useEffect, useState, type ReactNode } from "react"
import { api, type ProjectSummary } from "./api"
import { useData, type Loaded } from "./data"
import { link } from "./route"
import { can, Empty, Failed, Loading, Old, Status, Tag, useAuth, When } from "./ui"
import { ago, host, number, siteState, ticketState } from "./words"

export function Overview({ projects }: { projects: Loaded<ProjectSummary[]> }) {
  const { session } = useAuth()
  const owner = can(session.role, "owner")
  const tickets = useData("tickets/overview", signal => api.tickets({ status: "todo" }, null, signal), true)
  const code = can(session.role, "owner", "developer")
  const proposals = useData(code ? "proposals" : null, api.proposals, true).data
  const [all, setAll] = useState(false)
  useEffect(() => { void tickets.refresh() }, [projects.data?.reduce((sum, project) => sum + project.unread, 0)])

  const head = <header className="page-head"><h1>Yang perlu kamu tangani</h1><Old error={projects.data && (projects.error ?? tickets.error)} /></header>
  if (projects.error && !projects.data) return <div className="page">{head}<Failed error={projects.error} retry={() => void projects.refresh()} /></div>
  if (!projects.data) return <div className="page">{head}<Loading rows={6} label="Memuat situs" /></div>

  const sites = projects.data
  const waiting = sites.filter(project => project.status === "waiting" && !project.sample)
  // A ticket whose proposal is already listed would ask for the same decision twice.
  const covered = new Set(proposals?.map(proposal => proposal.problem_id))
  const open = (tickets.data?.items ?? []).filter(ticket => ticket.status !== "code" || !covered.has(ticket.problem_id!))
  const shown = all ? open : open.slice(0, 5)
  const nothing = tickets.data && (!code || proposals) && !open.length && !waiting.length && !covered.size

  return (
    <div className="page">
      {head}

      {!tickets.data && !tickets.error && <Loading rows={4} label="Memuat tiket" />}
      {nothing && (
        <Empty mood="idle" title={sites.some(project => !project.sample) ? "Tidak ada yang menunggumu" : "Pasang Tara di situs pertamamu"}
          action={!sites.some(project => !project.sample) && owner &&
            <a className="button main" href={link("situs/baru")}>Tambah situs</a>}>
          {sites.some(project => !project.sample)
            ? "Laporan baru akan muncul di sini begitu masuk."
            : owner ? "Cukup satu baris kode. Laporan dari situsmu akan muncul di sini."
              : "Pemilik organisasi belum menambahkan situs untukmu."}
        </Empty>
      )}

      <div className="todo">
      {proposals && proposals.length > 0 && (
        <Group title="Usulan perbaikan, menunggu keputusan">
          {proposals.map(proposal => (
            <Task key={proposal.id} href={link("masalah/" + proposal.problem_id)} title={proposal.title} verb="Tinjau usulan"
              state={<Status state={{ label: "Belum diuji", tone: "wait" }} />} site={proposal.project.name} at={proposal.created_at} />
          ))}
        </Group>
      )}
      {shown.length > 0 && (
        <Group title="Laporan" more={
          // The list holds one page. With more behind it, a number would be wrong.
          tickets.data?.next ? <a className="button quiet" href={link("tiket")}>Lihat semua tiket</a> : open.length > shown.length && (
            <button type="button" className="button quiet" onClick={() => setAll(true)}>Tampilkan {number(open.length - shown.length)} tiket lagi</button>
          )}>
          {shown.map(ticket => (
            <Task key={ticket.id} href={link("tiket/" + ticket.id)} title={ticket.message} unread={ticket.unread}
              verb={ticket.status === "it" ? "Tangani" : !code ? "Buka tiket" : ticket.status === "code" ? "Cari penyebab" : "Lanjutkan"}
              state={<Status state={ticketState(ticket)} />} site={ticket.project.name} at={ticket.created_at} />
          ))}
        </Group>
      )}
      {waiting.length > 0 && (
        <Group title="Pemasangan yang belum selesai">
          {waiting.map(project => (
            <Task key={project.id} href={link("situs/" + project.id + "/pasang")} title={project.name} verb="Lanjutkan pemasangan"
              state={`Tara belum terlihat di ${project.origins[0] ? host(project.origins[0]) : "situs ini"}`} />
          ))}
        </Group>
      )}
      </div>

      <section aria-labelledby="situs-judul" className="site-list">
        <header className="section-head">
          <h2 id="situs-judul">Semua situs</h2>
          {owner && sites.length > 0 && <a className="button plain" href={link("situs/baru")}>Tambah situs</a>}
        </header>
        {sites.length > 0 ? <Sites sites={sites} code={code} />
          : <p className="muted">Belum ada situs yang bisa kamu lihat.</p>}
      </section>
    </div>
  )
}

function Group({ title, more, children }: { title: string; more?: ReactNode; children: ReactNode }) {
  return <section className="group"><h2>{title}</h2><ul>{children}</ul>{more}</section>
}

function Task({ href, title, verb, state, site, at, unread }: {
  href: string; title: string; verb: string; state: ReactNode; site?: string; at?: string; unread?: boolean
}) {
  return (
    <li>
      <a href={href} className={unread ? "unread" : undefined}>
        <span className="visually-hidden">{verb}: {unread && "Belum dibaca. "}</span>
        <span className="task-title">{unread && <i className="dot" aria-hidden="true" />}{title}</span>
        <span className="task-state">{state}</span>
        {site && <span className="task-site">{site}</span>}
        {at && <When at={at}>{ago(at)}</When>}
      </a>
    </li>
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
