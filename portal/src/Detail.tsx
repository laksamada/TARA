import { useEffect, useState } from "react"
import {
  ArrowClockwiseIcon, ArrowLeftIcon, CheckCircleIcon, ClockIcon, CodeIcon, DatabaseIcon, FileTextIcon, GitBranchIcon,
  HandArrowUpIcon, HardDrivesIcon, ListChecksIcon, LockKeyIcon, UserCircleCheckIcon, WrenchIcon,
} from "@phosphor-icons/react"
import { m } from "motion/react"
import { active, useRead, type Project, type Session, type Step, type Ticket } from "./api"
import { ErrorText, Loading, ProjectIcon, ProjectLink, StatusMark, Time } from "./shared"
import { Tara } from "./Tara"

const evidenceIcons = {
  context: HardDrivesIcon,
  log: FileTextIcon,
  query: DatabaseIcon,
  code: CodeIcon,
  decision: GitBranchIcon,
  action: WrenchIcon,
  verify: ListChecksIcon,
  handoff: HandArrowUpIcon,
  human: UserCircleCheckIcon,
}

function Snippet({ step }: { step: Step }) {
  const lineRef = step.highlight ?? step.line
  return (
    <figure className="excerpt">
      {step.file && (
        <figcaption>
          <CodeIcon size={16} />
          <span>{step.file}{lineRef && ":" + lineRef}</span>
        </figcaption>
      )}
      {step.snippet && (
        <pre><code>{step.snippet.split("\n").map((text, index) => {
          const number = typeof step.line === "number" ? step.line + index : undefined
          const marked = number !== undefined && number === step.highlight
          return (
            <span className={marked ? "code-line marked" : "code-line"} key={index}>
              {number !== undefined && <span className="gutter" aria-hidden="true">{number}</span>}
              <span>{text || " "}</span>
            </span>
          )
        })}</code></pre>
      )}
    </figure>
  )
}

function Evidence({ steps }: { steps: Step[] }) {
  return (
    <section className="evidence" aria-label="Pemeriksaan">
      <h2>Jejak pemeriksaan</h2>
      {!steps.length && <p className="secondary">Belum ada langkah yang tercatat.</p>}
      <ol>
        {steps.map((step, index) => {
          const Icon = evidenceIcons[step.kind]
          return (
            <m.li data-testid={"step-" + step.kind} key={step.at + index} initial={{ y: 5 }} animate={{ y: 0 }}
              transition={{ duration: .2, ease: "easeOut" }}>
              <span className="step-icon"><Icon size={18} /></span>
              <div className="step-body">
                <div className="row"><h3>{step.title}</h3><Time at={step.at} format="clock" /></div>
                <p>{step.detail}</p>
                {(step.snippet || step.file) && <Snippet step={step} />}
              </div>
            </m.li>
          )
        })}
      </ol>
    </section>
  )
}

function Elapsed({ ticket }: { ticket: Ticket }) {
  const running = active(ticket)
  const [now, setNow] = useState(Date.now)
  useEffect(() => {
    if (!running) return
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [running])
  const end = running ? now : Date.parse(ticket.updated_at)
  const seconds = Math.max(0, Math.floor((end - Date.parse(ticket.created_at)) / 1000))
  const duration = seconds < 1 ? "< 1 dtk" : seconds < 60 ? seconds + " dtk"
    : seconds < 3600 ? Math.floor(seconds / 60) + " mnt " + seconds % 60 + " dtk"
    : Math.floor(seconds / 3600) + " jam " + Math.floor(seconds / 60) % 60 + " mnt"
  return <span className="elapsed" title="Waktu sejak laporan masuk hingga pembaruan terakhir"><ClockIcon size={16} /> {duration}</span>
}

function Summary({ ticket, fresh }: { ticket: Ticket; fresh: boolean }) {
  const pending = active(ticket)
  const [animated] = useState(pending || fresh || ticket.status === "developer")
  const verified = ticket.verified && (ticket.status === "resolved" || ticket.status === "closed")
  const mood = pending ? "thinking" : verified && animated ? "success" : "idle"
  const fallback = ticket.status === "queued" ? "Laporan sudah masuk."
    : ticket.status === "verifying" ? "Tara sedang memeriksa hasil tindakan." : "Tara sedang memeriksa laporan ini."
  return (
    <section className="summary" aria-label="Status tiket">
      <Tara size={100} mood={mood} />
      <div>
        <div className="summary-status">
          <span role="status" data-testid="ticket-status"><StatusMark status={ticket.status} /></span>
          <Elapsed ticket={ticket} />
        </div>
        <p data-testid="ticket-answer">{ticket.answer || (pending && fallback)}</p>
      </div>
    </section>
  )
}

const outcomes = {
  code_fix: "Penyebab diperbaiki",
  restored: "Layanan dipulihkan",
  expected: "Aplikasi bekerja sesuai aturan",
  escalated: "Perlu tindak lanjut",
}

function Context({ ticket, project, refresh, busy }: {
  ticket: Ticket; project?: Project; refresh: () => void; busy: boolean
}) {
  const human = ticket.status === "it" || ticket.status === "developer"
  const tasks = <ul>{ticket.handoff.map((task, index) => <li key={index}>{task}</li>)}</ul>
  return (
    <aside className="context" aria-label="Informasi tiket">
      <section>
        <h2>{ticket.outcome ? outcomes[ticket.outcome] : human ? "Tindak lanjut" : "Penanganan"}</h2>
        {ticket.team && <p className="team">{ticket.team}</p>}
        {ticket.problem_id && <p className="identifier">Masalah <span data-testid="problem-id" className="ref">{ticket.problem_id}</span></p>}
        {ticket.jira_key && <p className="identifier">Jira <span className="ref">{ticket.jira_key}</span></p>}
        {ticket.handoff.length > 0 && (human ? tasks : (
          <details><summary>Catatan alih tugas</summary>{tasks}</details>
        ))}
        {ticket.verified && (
          <p className="verified"><CheckCircleIcon weight="fill" /> Hasil terverifikasi</p>
        )}
        <p className="updated">Diperbarui <Time at={ticket.updated_at} format="full" /></p>
        {human && (
          <button className="plain-link" data-testid="refresh-ticket" disabled={busy} onClick={refresh}>
            <ArrowClockwiseIcon size={16} /> {busy ? "Memeriksa…" : "Periksa pembaruan"}
          </button>
        )}
      </section>
      <section>
        <h2>Akses Tara</h2>
        {project && project.capabilities.length ? (
          <ul className="grants">
            {project.capabilities.map(capability => <li key={capability}><LockKeyIcon size={17} />{capability}</li>)}
          </ul>
        ) : <p>Aplikasi ini belum terhubung.</p>}
      </section>
    </aside>
  )
}

export function Detail({ id, session, initial }: { id: string; session: Session; initial?: Ticket }) {
  const { data: ticket, error, refresh, busy } = useRead<Ticket>("tickets/" + id, active, initial)
  const project = session.projects.find(p => p.id === ticket?.project)
  return (
    <div className="page detail">
      <div className="row detail-actions">
        <a href="#tiket" className="plain-link"><ArrowLeftIcon size={17} /> Kotak masuk</a>
        <ProjectLink id={ticket?.project} />
      </div>
      <ErrorText text={error} retry={refresh} />
      {!ticket && !error && <Loading>Memuat tiket…</Loading>}
      {ticket && (
        <>
          <div className="ticket-heading">
            <div className="ticket-meta">
              <span className="ref">{id}</span>
              {project && <span><ProjectIcon id={project.id} />{project.name}</span>}
              <Time at={ticket.created_at} format="full" />
            </div>
            <h1 className={ticket.message.length > 180 ? "long" : undefined}>{ticket.message}</h1>
          </div>
          <Summary ticket={ticket} fresh={Boolean(initial)} />
          <div className="investigation">
            <Evidence steps={ticket.steps} />
            <Context ticket={ticket} project={project} busy={busy} refresh={refresh} />
          </div>
        </>
      )}
    </div>
  )
}
