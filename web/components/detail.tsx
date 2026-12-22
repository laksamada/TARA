"use client"

import { useRef, useState } from "react"
import { ArrowLeftIcon, ArrowSquareOutIcon, CheckCircleIcon, ClockIcon, PaperPlaneTiltIcon } from "@phosphor-icons/react"
import type { Session, SubmitAction, Ticket } from "@/lib/api"
import { explain } from "@/lib/api"
import { dateLabel, eventTime, siteName, teamName } from "@/lib/labels"
import { Report } from "./report"
import { Evidence, StaffPanel } from "./staff"
import { ErrorMessage, StatusBadge, Tara } from "./shared"

function Reply({ submit }: { submit: SubmitAction }) {
  const [answer, setAnswer] = useState("")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")

  async function reply(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy || !answer.trim()) return
    setBusy(true)
    setError("")
    try {
      await submit("reply", { message: answer.trim() })
    } catch (err) {
      setError(explain(err))
    } finally {
      setBusy(false)
    }
  }
  return (
    <form onSubmit={reply} className="reply">
      <label>Jawabanmu
        <textarea rows={2} maxLength={1000} required value={answer} disabled={busy}
          data-testid="reply-input" onChange={e => setAnswer(e.target.value)} />
      </label>
      {error && <ErrorMessage message={error} />}
      <button className="button" data-testid="reply-submit" disabled={busy || !answer.trim()}>
        {busy ? "Mengirim…" : "Kirim jawaban"}<PaperPlaneTiltIcon size={18} weight="fill" />
      </button>
    </form>
  )
}

function Timeline({ events }: { events: Ticket["events"] }) {
  return (
    <section className="timeline">
      <h2>Riwayat tiket</h2>
      <ol>
        {events.map((event, i) => (
          <li key={event.at + i}>
            {event.status === "CLOSED" ? <CheckCircleIcon size={19} weight="fill" /> : <ClockIcon size={18} />}
            <div>
              <p>{event.text}</p>
              <time dateTime={event.at}>{eventTime(event.at)}</time>
            </div>
          </li>
        ))}
      </ol>
    </section>
  )
}

export function Detail({ ticket, session, submit, onSent, fresh }: {
  ticket: Ticket
  session: Session
  submit: SubmitAction
  onSent: (ticket: Ticket) => void
  fresh: boolean
}) {
  const [again, setAgain] = useState(false)
  const originalState = useRef(ticket.status)
  const item = session.items.find(item => item.ref === ticket.ref)
  const staff = ticket.staff
  const closed = ticket.status === "CLOSED"
  return (
    <>
      <a className="back-link" href="#tiket"><ArrowLeftIcon size={18} />{staff ? "Antrean tiket" : "Tiket saya"}</a>
      <div className="detail-heading">
        <div>
          <h1>{ticket.title}</h1>
          <p>
            <code>{ticket.id}</code> · {siteName(ticket.site)}
            {ticket.related_id && <> · Terkait <a href={"#tiket/" + ticket.related_id}>{ticket.related_id}</a></>}
          </p>
        </div>
        <time dateTime={ticket.created_at}>Dibuat {dateLabel(ticket.created_at)}</time>
      </div>
      <div className={"detail-grid" + (staff ? " staff" : "")}>
        <div className="detail-column">
          <section className="current">
            {!staff && <Tara state={ticket.status} play={fresh || originalState.current !== ticket.status} />}
            <div className="current-copy">
              <div role="status" aria-atomic="true">
                <StatusBadge status={ticket.status} primary />
                <h2>{ticket.question || ticket.summary}</h2>
                {!staff && !closed && ticket.team && <p>Tim penerima · {teamName[ticket.team]}</p>}
              </div>
              {!staff && closed && item && (
                <a href={"#app/" + encodeURIComponent(item.ref)} className="button" data-testid="open-result">
                  {item.kind === "export" ? "Buka laporan" : "Buka halaman"}<ArrowSquareOutIcon size={18} />
                </a>
              )}
            </div>
            {!staff && ticket.status === "NEEDS_INFO" && <Reply submit={submit} />}
          </section>
          <section className="original">
            <h2>{staff ? "Pesan pelapor" : "Laporanmu"}</h2>
            <p>{ticket.message}</p>
            {!staff && closed && <button className="text-link" onClick={() => setAgain(true)} data-testid="report-again">Laporkan lagi</button>}
          </section>
          {staff && <Evidence staff={staff} />}
        </div>
        <div className="detail-column">
          {staff && <StaffPanel ticket={ticket} user={session.user} submit={submit} />}
          <Timeline events={ticket.events} />
        </div>
      </div>
      {again && <Report session={session} related={ticket} item={item} onClose={() => setAgain(false)} onSent={onSent} />}
    </>
  )
}
