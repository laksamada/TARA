import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react"
import { ArrowLeftIcon, CaretRightIcon, EyeSlashIcon, PaperPlaneRightIcon, SealCheckIcon } from "@phosphor-icons/react"
import { api, type Signals, type TicketDetail, type TimelineEvent } from "./api"
import { drafts, useData } from "./data"
import { link } from "./route"
import { Button, can, Dialog, ErrorText, Failed, Field, Loading, Old, Path, Segments, Status, Tag, toast, useAction, useAuth, When } from "./ui"
import { ago, moment, PROBLEM, QUESTION, TICKET, ticketState } from "./words"


export function Ticket({ id, updated, unread, back, seen }: {
  id: string; updated?: string; unread: boolean; back: string; seen: () => void
}) {
  const ticket = useData("ticket/" + id, signal => api.ticket(id, signal), data => data?.status === "received")
  const heading = useRef<HTMLHeadingElement>(null)
  const { data, error } = ticket
  const told = useRef(false)
  const settled = useRef(false)

  // The list notices new replies first, so follow its timestamp instead of polling twice.
  useEffect(() => {
    if (data && updated && updated > data.updated_at) void ticket.refresh()
  }, [updated, data?.updated_at])
  useEffect(() => {
    if (data && unread && !told.current) { told.current = true; seen() }
  }, [data, unread])
  useEffect(() => {
    if (!data || settled.current) return
    settled.current = true
    const active = document.activeElement
    if (!active || active === document.body || active.id === "isi" || active.closest(".rows")) heading.current?.focus({ preventScroll: true })
  }, [data])

  const changed = async () => { await ticket.refresh(); seen() }
  return (
    <article className="ticket">
      <a className="back button quiet" href={back}><ArrowLeftIcon aria-hidden="true" />Semua tiket</a>
      {ticket.loading && <Loading rows={5} label="Memuat tiket" />}
      {!data && error && <Failed error={error} retry={() => void ticket.refresh()} />}
      {data && <Detail ticket={data} heading={heading} changed={changed} stale={error ? <Old error={error} /> : null} />}
    </article>
  )
}

function Detail({ ticket, heading, changed, stale }: {
  ticket: TicketDetail; heading: React.RefObject<HTMLHeadingElement | null>; changed: () => Promise<void>; stale: React.ReactNode
}) {
  const { session } = useAuth()
  const code = can(session.role, "owner", "developer")
  const { reporter, problem } = ticket
  return (
    <>
      <header className="ticket-head">
        <p className="ticket-meta">
          <a href={link("tiket", { situs: ticket.project.id })}>{ticket.project.name}</a>
          <span className="ref">{ticket.id}</span>
          {ticket.test && <Tag>Laporan uji</Tag>}
        </p>
        <h2 ref={heading} tabIndex={-1} className={ticket.message.length > 180 ? "long" : undefined}>{ticket.message}</h2>
        <p className="ticket-from">
          <strong>{reporter.name ?? "Pelapor tanpa nama"}</strong>
          {reporter.verified && <span className="verified"><SealCheckIcon weight="fill" aria-hidden="true" />Identitas dipastikan situsnya</span>}
          {reporter.contact && <span>{reporter.contact}</span>}
          <time dateTime={ticket.created_at} title={moment(ticket.created_at)}>{ago(ticket.created_at)}</time>
        </p>
        {ticket.masked.length > 0 && (
          <p className="masked"><EyeSlashIcon aria-hidden="true" />Disamarkan sebelum disimpan: {ticket.masked.join(", ")}</p>
        )}
        {stale}
      </header>

      <section className="now" aria-label="Status">
        <div className="now-state">
          <Status state={TICKET[ticket.status]} />
          <p>{outlook(ticket)}</p>
        </div>
        {ticket.outcome_note && <figure className="answer"><figcaption>Yang dibaca pelapor</figcaption><blockquote>{ticket.outcome_note}</blockquote></figure>}
        <Path state={TICKET[ticket.status]} />
        <Next ticket={ticket} code={code} changed={changed} />
      </section>

      {problem && (
        <section aria-label="Masalah terkait" className="linked">
          {code
            ? <a href={link("masalah/" + problem.id)}>
                <span><strong>{problem.title}</strong><Status state={PROBLEM[problem.status]} /></span>
                <span className="muted">{problem.reports > 1 ? problem.reports + " laporan" : "1 laporan"}<CaretRightIcon aria-hidden="true" /></span>
              </a>
            : <p><Status state={PROBLEM[problem.status]} /><span>Ditangani developer sebagai <span className="ref">{problem.id}</span>{problem.reports > 1 && `, bersama ${problem.reports - 1} laporan lain`}.</span></p>}
        </section>
      )}
      <Hints ticket={ticket} code={code} changed={changed} />
      <Evidence signals={ticket.signals} />
      <Conversation ticket={ticket} changed={changed} />
    </>
  )
}

/** What happens next, in words. */
function outlook(ticket: TicketDetail) {
  if (ticket.test && ticket.status === "received") return "Laporan uji sudah masuk. Tidak ada yang perlu ditangani."
  // The same rules decide the list, as ANSWERED and REPLIED in tara/core/flow.py.
  const turn = ticket.timeline.filter(event => ["reply", "routed", "returned", "still_broken"].includes(event.kind)).at(-1)
  if (ticket.status === "it" && turn?.kind === "reply" && turn.author === "team") return "Sudah dibalas. Menunggu tanggapan pelapor."
  const last = ticket.timeline.filter(event => event.public && !["confirmed", "verified", "unconfirmed", "reopened", "joined"].includes(event.kind)).at(-1)
  if (["released", "unconfirmed", "verified"].includes(ticket.status) && last?.kind === "reply" && last.author === "reporter") return "Pelapor menulis lagi. Baca pesannya di bawah."
  if (ticketState(ticket) !== TICKET[ticket.status]) return "Pelapor ini sudah memastikan perbaikannya, tetapi masalahnya dibuka lagi."
  return TICKET[ticket.status].next
}

/** What staff can do now. Decisions that are already settled show no buttons. */
function Next({ ticket, code, changed }: { ticket: TicketDetail; code: boolean; changed: () => Promise<void> }) {
  const [open, setOpen] = useState<"explain" | "close" | null>(null)
  const [going, setGoing] = useState("")
  const { busy, error, run } = useAction()
  const route = (to: "it" | "code", text: string) => run(async () => {
    setGoing(to)
    await api.routeTicket(ticket.id, { to })
    await changed()
    toast(text)
  })
  const { status } = ticket
  if (status === "released" || status === "verified") return null
  if (status === "explained" || status === "closed") {
    return (
      <>
        <div className="actions"><Button type="button" kind="plain" busy={busy} onClick={() => void route("it", "Tiket dibuka lagi")}>Buka lagi untuk petugas</Button></div>
        <ErrorText>{error}</ErrorText>
      </>
    )
  }
  const inCode = status === "code" || status === "fixing"
  const late = status === "unconfirmed"
  return (
    <>
      <div className="actions">
        {inCode && code && ticket.problem && (
          <a className="button main" href={link("masalah/" + ticket.problem.id)}>
            {ticket.problem.status === "proposed" ? "Tinjau usulan" : "Buka masalah"}
          </a>
        )}
        {!inCode && !late && <Button type="button" kind={status === "it" ? "main" : "plain"} onClick={() => setOpen("explain")}>Beri penjelasan</Button>}
        {!inCode && <Button type="button" kind="plain" busy={busy && going === "code"} onClick={() => void route("code", "Ditandai perlu perbaikan kode")}>Perlu perbaikan kode</Button>}
        {status !== "it" && status !== "fixing" && !late && (
          <Button type="button" kind="plain" busy={busy && going === "it"} onClick={() => void route("it", "Diserahkan ke petugas")}>Serahkan ke petugas</Button>
        )}
        <Button type="button" kind="quiet" onClick={() => setOpen("close")}>Tutup tiket</Button>
      </div>
      <ErrorText>{error}</ErrorText>
      {open === "explain" && <Explain ticket={ticket} close={() => setOpen(null)} changed={changed} />}
      {open === "close" && <Close ticket={ticket} close={() => setOpen(null)} changed={changed} />}
    </>
  )
}

function Explain({ ticket, close, changed }: { ticket: TicketDetail; close: () => void; changed: () => Promise<void> }) {
  const notes = useData("notes/" + ticket.project.id, signal => api.notes(ticket.project.id, signal))
  const [choice, setChoice] = useState("")
  const [body, setBody] = useDraft("explain/" + ticket.id)
  const { busy, error, run } = useAction()
  const submit = async (event: FormEvent) => {
    event.preventDefault()
    if (await run(() => api.routeTicket(ticket.id, choice ? { to: "explained", note_id: choice } : { to: "explained", body: body.trim() }))) {
      setBody("")
      close()
      toast("Penjelasan dikirim ke pelapor")
      await changed()
    }
  }
  return (
    <Dialog title="Beri penjelasan" onClose={close} wide>
      <form onSubmit={submit} className="stack">
        <p>Pakai ini kalau situsnya tidak rusak dan pelapor hanya perlu tahu caranya. Isinya dikirim apa adanya ke pelapor.</p>
        <fieldset className="choices">
          <legend>Pilih jawaban</legend>
          {notes.loading && <Loading rows={2} label="Memuat catatan" />}
          {notes.data?.map(note => (
            <label key={note.id}>
              <input type="radio" name="jawaban" checked={choice === note.id} onChange={() => setChoice(note.id)} />
              <span><strong>{note.title}</strong><small>{note.body}</small></span>
            </label>
          ))}
          <label>
            <input type="radio" name="jawaban" checked={choice === ""} onChange={() => setChoice("")} />
            <span><strong>Tulis sendiri</strong></span>
          </label>
        </fieldset>
        {choice === "" && (
          <Field label="Penjelasan untuk pelapor">
            {props => <textarea {...props} rows={4} required minLength={3} maxLength={800} value={body} onChange={event => setBody(event.target.value)} />}
          </Field>
        )}
        <ErrorText>{error}</ErrorText>
        <div className="actions">
          <Button type="submit" busy={busy}>Kirim penjelasan</Button>
          <Button type="button" kind="quiet" onClick={close}>Batal</Button>
        </div>
      </form>
    </Dialog>
  )
}

function Close({ ticket, close, changed }: { ticket: TicketDetail; close: () => void; changed: () => Promise<void> }) {
  const [reason, setReason] = useDraft("close/" + ticket.id)
  const { busy, error, run } = useAction()
  const submit = async (event: FormEvent) => {
    event.preventDefault()
    if (await run(() => api.closeTicket(ticket.id, reason.trim()))) {
      setReason("")
      close()
      toast("Tiket ditutup")
      await changed()
    }
  }
  return (
    <Dialog title="Tutup tiket ini?" onClose={close}>
      <form onSubmit={submit} className="stack">
        <p>Menutup tiket tidak berarti masalahnya beres. Pelapor akan membaca alasanmu.</p>
        <Field label="Alasan untuk pelapor">
          {props => <textarea {...props} rows={3} required minLength={3} maxLength={300} value={reason} onChange={event => setReason(event.target.value)} />}
        </Field>
        <ErrorText>{error}</ErrorText>
        <div className="actions">
          <Button type="submit" busy={busy}>Tutup tiket</Button>
          <Button type="button" kind="quiet" onClick={close}>Batal</Button>
        </div>
      </form>
    </Dialog>
  )
}

function Hints({ ticket, code, changed }: { ticket: TicketDetail; code: boolean; changed: () => Promise<void> }) {
  const { busy, error, run } = useAction()
  const { reason, similar, question } = ticket
  const suggest = similar && ticket.problem?.id !== similar.id && ticket.status !== "verified"
  if (!reason && !suggest && !question) return null
  return (
    <section aria-labelledby="petunjuk" className="hints">
      <h3 id="petunjuk">Petunjuk awal</h3>
      <dl>
        {reason && <div><dt>Dugaan Tara</dt><dd>{reason}</dd></div>}
        {question && <div><dt>{QUESTION[question.key] ?? "Pertanyaan ke pelapor"}</dt><dd>{question.answer || (question.answer === "" ? "Dilewati pelapor" : <span className="muted">Belum dijawab pelapor</span>)}</dd></div>}
        {suggest && (
          <div><dt>Mungkin sama dengan</dt>
            <dd>{code ? <a href={link("masalah/" + similar.id)}>{similar.title}</a> : similar.title}
              <small>Hanya kalimatnya yang mirip. Periksa dulu sebelum digabung.</small>
              {code && <Button type="button" kind="plain" busy={busy} onClick={() => void run(async () => {
                await api.linkTicket(ticket.id, similar.id)
                await changed()
                toast("Tiket digabungkan")
              })}>Gabungkan ke masalah ini</Button>}
              <ErrorText>{error}</ErrorText>
            </dd>
          </div>
        )}
      </dl>
    </section>
  )
}

export function Evidence({ signals, level = 3 }: { signals: Signals | null; level?: 2 | 3 }) {
  const Heading = level === 2 ? "h2" : "h3"
  if (!signals) {
    return (
      <section className="evidence"><Heading>Yang tercatat di browser</Heading>
        <p className="muted">Tidak ada. Laporan ini mungkin dikirim dari halaman laporan, bukan dari situsnya.</p>
      </section>
    )
  }
  const { errors, requests } = signals
  return (
    <section className="evidence">
      <Heading>Yang tercatat di browser</Heading>
      {!errors.length && !requests.length && <p className="muted">Tidak ada error atau permintaan yang gagal.</p>}
      {requests.length > 0 && (
        <ul className="requests" aria-label="Permintaan yang gagal">
          {requests.map((request, index) => (
            <li key={index}><b>{request.status || "Gagal"}</b><code>{request.method} {request.path}</code><When at={request.at}>{ago(request.at)}</When></li>
          ))}
        </ul>
      )}
      {errors.map((error, index) => (
        <details key={index} className="error-line" open={index === 0 && Boolean(error.stack)}>
          <summary><code>{error.message}</code></summary>
          {error.stack ? <pre tabIndex={0} aria-label={"Jejak error " + (index + 1)}>{error.stack}</pre> : <p className="muted">Jejak kodenya tidak tersedia untukmu.</p>}
        </details>
      ))}
      <dl className="facts">
        <div><dt>Halaman</dt><dd>{signals.title && signals.title + ", "}<code>{signals.page}</code></dd></div>
        <div><dt>Browser</dt><dd>{signals.browser}</dd></div>
        <div><dt>Layar</dt><dd>{signals.viewport}</dd></div>
        {signals.release && <div><dt>Versi situs</dt><dd><code>{signals.release}</code></dd></div>}
      </dl>
    </section>
  )
}

const SPOKEN = ["reply", "answer", "still_broken", "confirmed"]
export function Timeline({ events }: { events: TimelineEvent[] }) {
  return (
    <ol className="timeline">
      {events.map((event, index) => {
        const spoken = event.public && SPOKEN.includes(event.kind)
        const internal = event.kind === "note"
        return (
          <li key={index} className={spoken && event.author !== "reporter" ? "spoken ours" : spoken ? "spoken" : internal ? "internal" : undefined}>
            <p className="event-head">
              <strong>{event.actor}</strong>
              {internal && <Tag tone="wait">Hanya tim</Tag>}
              {spoken && <Tag>{event.author === "reporter" ? "Pelapor" : "Ke pelapor"}</Tag>}
              <When at={event.at}>{ago(event.at)}</When>
            </p>
            <p>{event.text}</p>
          </li>
        )
      })}
    </ol>
  )
}

/** Unsent text survives failed requests and moving between tickets. */
export function useDraft(key: string) {
  const [text, setText] = useState(() => drafts.get(key) ?? "")
  const update = (value: string) => {
    if (value) drafts.set(key, value)
    else drafts.delete(key)
    setText(value)
  }
  return [text, update] as const
}

function Conversation({ ticket, changed }: { ticket: TicketDetail; changed: () => Promise<void> }) {
  const [kind, setKind] = useState<"reply" | "note">("reply")
  const [reply, setReply] = useDraft("reply/" + ticket.id)
  const [note, setNote] = useDraft("note/" + ticket.id)
  const { busy, error, run, clear } = useAction()
  const box = useRef<HTMLTextAreaElement>(null)
  const [text, setText] = kind === "reply" ? [reply, setReply] : [note, setNote]
  const submit = async (event: FormEvent) => {
    event.preventDefault()
    if (!text.trim()) { box.current?.focus(); return }
    if (await run(() => (kind === "reply" ? api.reply : api.note)(ticket.id, text.trim()))) {
      setText("")
      toast(kind === "reply" ? "Balasan terkirim" : "Catatan disimpan")
      box.current?.focus()
      await changed()
    }
  }
  const keys = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) { event.preventDefault(); event.currentTarget.form?.requestSubmit() }
  }
  return (
    <section aria-labelledby="riwayat" className="conversation">
      <h3 id="riwayat">Riwayat dan balasan</h3>
      {ticket.timeline.length ? <Timeline events={ticket.timeline} /> : <p className="muted">Belum ada balasan.</p>}
      <form onSubmit={submit} className={"composer " + kind}>
        <Segments label="Jenis pesan" value={kind} onChange={value => { setKind(value); clear() }}
          options={[{ value: "reply", label: "Balas pelapor" }, { value: "note", label: "Catatan tim" }]} />
        <textarea ref={box} rows={3} value={text} maxLength={2000} onChange={event => setText(event.target.value)} onKeyDown={keys}
          aria-label={kind === "reply" ? "Balasan untuk pelapor" : "Catatan untuk tim"}
          placeholder={kind === "reply" ? "Tulis dengan bahasa sehari-hari" : "Tulis yang perlu diketahui rekanmu"} />
        <ErrorText>{error}</ErrorText>
        <div className="composer-foot">
          <p>{kind === "reply" ? "Terlihat di halaman laporan pelapor. Tara tidak mengirim pesan ke kontaknya." : "Hanya tim yang bisa melihat."}</p>
          <Button type="submit" busy={busy} icon={kind === "reply" ? <PaperPlaneRightIcon aria-hidden="true" /> : undefined}>
            {kind === "reply" ? "Kirim balasan" : "Simpan catatan"}
          </Button>
        </div>
      </form>
    </section>
  )
}
