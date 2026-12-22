import { useEffect, useRef, useState, type FormEvent } from "react"
import { ArrowUpRightIcon, CaretDownIcon, PaperPlaneTiltIcon } from "@phosphor-icons/react"
import { api, explain, RequestError, type ProjectId, type Session, type Ticket } from "./api"
import { Recent } from "./Inbox"
import { ErrorText, ProjectIcon } from "./shared"
import { Tara } from "./Tara"

type Props = { session: Session; project?: ProjectId; reference?: string; onSaved: (ticket: Ticket) => void }

export function Composer({ session, project, reference, onSaved }: Props) {
  const [selection, choose] = useState<ProjectId | "">(project ?? "")
  const [message, setMessage] = useState("")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const [guidance, setGuidance] = useState("")
  const input = useRef<HTMLTextAreaElement>(null)
  const projectField = useRef<HTMLSelectElement>(null)
  const attempt = useRef({ key: "", id: "" })
  useEffect(() => {
    if (matchMedia("(pointer: fine)").matches) input.current?.focus({ preventScroll: true })
  }, [])

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return
    const text = message.trim()
    setGuidance("")
    if (text.length < 3) {
      setError(text ? "Tulis setidaknya tiga karakter." : "Ceritakan kendala yang kamu alami.")
      input.current?.focus()
      return
    }
    if (!selection) {
      setError("Pilih aplikasi yang mengalami gangguan.")
      projectField.current?.focus()
      return
    }
    const ref = selection === "forms" ? reference : undefined
    const key = JSON.stringify([selection, ref, text])
    setBusy(true)
    setError("")
    try {
      if (key !== attempt.current.key) attempt.current = { key, id: crypto.randomUUID() }
      const result = await api<Ticket>("tickets", session.csrf, {
        project: selection, message: text, request_id: attempt.current.id, reference: ref,
      })
      onSaved(result)
    } catch (error) {
      if (error instanceof RequestError && (error.clarification || error.status === 422)) {
        setGuidance(error.message)
        input.current?.focus()
      } else {
        setError(explain(error))
      }
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="page compose">
      <section className="intake">
        <div className="welcome">
          <div>
            <h1><label htmlFor="message">Laporkan kendala aplikasi</label></h1>
            <p>Tara akan memeriksa gangguan yang kamu alami.</p>
          </div>
          <Tara mood="wave" size={170} />
        </div>
        <form className="composer" onSubmit={submit} noValidate>
          <textarea id="message" ref={input} rows={4} placeholder="Apa yang kamu coba lakukan, dan apa yang terjadi?"
            value={message} onChange={event => { setMessage(event.target.value); setError("") }}
            required minLength={3} maxLength={800} data-testid="report-input" readOnly={busy}
            onKeyDown={event => {
              if (event.key === "Enter" && (event.ctrlKey || event.metaKey) && !event.nativeEvent.isComposing) {
                event.preventDefault()
                event.currentTarget.form?.requestSubmit()
              }
            }} />
          <div className="input-count">
            {message.length > 0 && <span>{message.length}/800</span>}
          </div>
          {guidance && <p className="guidance" data-testid="report-guidance" role="status">{guidance}</p>}
          <div className="composer-actions">
            <label className="select-app">
              <span className={selection ? "field-caption" : "visually-hidden"}>Aplikasi</span>
              <ProjectIcon id={selection || undefined} />
              <select required ref={projectField} value={selection} data-testid="report-project" disabled={busy}
                onChange={event => { choose(event.target.value as ProjectId); setError(""); setGuidance("") }}>
                <option disabled value="">Pilih aplikasi</option>
                {session.projects.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
              </select>
              <CaretDownIcon size={15} />
            </label>
            <div className="send">
              <span className="shortcut" aria-hidden="true">Ctrl + Enter</span>
              <button className="button" type="submit" disabled={busy} data-testid="report-submit">
                {busy ? "Mengirim…" : "Kirim laporan"} <PaperPlaneTiltIcon weight="fill" size={18} />
              </button>
            </div>
          </div>
        </form>
        <ErrorText text={error} />
      </section>
      <Recent projects={session.projects} />
      <nav className="mobile-projects" aria-label="Buka aplikasi">
        <h2>Aplikasi terhubung</h2>
        {session.projects.filter(p => p.id !== "other").map(p => (
          <a key={p.id} href={"#app/" + p.id}><ProjectIcon id={p.id} /> {p.name} <ArrowUpRightIcon size={16} /></a>
        ))}
      </nav>
    </div>
  )
}
