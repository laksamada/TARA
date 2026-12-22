"use client"

import { useId, useRef, useState } from "react"
import { BrowserIcon, PaperPlaneTiltIcon } from "@phosphor-icons/react"
import { explain, submitTicket, type Item, type Session, type Ticket } from "@/lib/api"
import { itemName, siteName } from "@/lib/labels"
import { ErrorMessage, Modal, Tara } from "./shared"

type Props = {
  session: Session
  item?: Item
  related?: Ticket
  onSent: (ticket: Ticket) => void
  onClose?: () => void
}

export function Report({ session, item, related, onSent, onClose }: Props) {
  const [message, setMessage] = useState("")
  const [selected, setSelected] = useState(item?.ref ?? "")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const attempt = useRef({ request: "", key: "" })
  const field = useId()
  const target = session.items.find(page => page.ref === selected)
  const heading = related ? "Masalahnya muncul lagi?" : "Apa yang bermasalah?"

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy || !message.trim()) return
    const data = {
      message: message.trim(),
      ref: target?.ref,
      site: target?.site,
      related_id: related?.id,
    }
    const request = JSON.stringify(data)
    if (attempt.current.request !== request) attempt.current = { request, key: crypto.randomUUID() }
    setError("")
    setBusy(true)
    try {
      onSent(await submitTicket(session.token, attempt.current.key, data))
    } catch (error) {
      setError(explain(error))
    } finally {
      setBusy(false)
    }
  }

  const form = (
    <form className="report-form" onSubmit={submit}>
      {onClose && <div className="form-greeting">
        <Tara />
        <h2>{heading}</h2>
      </div>}
      {related && <p className="muted">Tara akan menghubungkan laporan ini dengan tiket <b>{related.id}</b>.</p>}
      {item && <p className="report-context">
        <BrowserIcon size={20} />
        <span>{siteName(item.site)} · {itemName(item)}</span>
      </p>}
      <label htmlFor={field}>Ceritakan kendalamu</label>
      <textarea
        id={field} rows={4} value={message} onChange={event => setMessage(event.currentTarget.value)}
        placeholder="Tadi mau melakukan apa? Apa yang terjadi?"
        maxLength={1000} required disabled={busy} data-first data-testid="report-input"
        aria-describedby={field + "-hint"}
      />
      <p id={field + "-hint"} className="hint">Jangan sertakan kata sandi atau data pribadi.</p>
      {!item && !related && session.items.length > 0 && (
        <label className="target-select">Halaman terkait <span className="muted">(opsional)</span>
          <select value={selected} onChange={event => setSelected(event.currentTarget.value)} disabled={busy} data-testid="report-context">
            <option value="">Tanpa halaman tertentu</option>
            {session.items.map(page => <option key={page.ref} value={page.ref}>
              {siteName(page.site)} · {itemName(page)}
            </option>)}
          </select>
        </label>
      )}
      {error && <ErrorMessage message={error} />}
      <div className="form-actions">
        {onClose && <button type="button" className="plain" onClick={onClose} disabled={busy}>Batal</button>}
        <button type="submit" className="button" disabled={busy || !message.trim()} data-testid="report-submit">
          {busy ? "Mengirim…" : "Kirim laporan"}<PaperPlaneTiltIcon weight="fill" size={18} />
        </button>
      </div>
    </form>
  )
  return onClose
    ? <Modal label={heading} close={onClose} busy={busy}>{form}</Modal>
    : <section className="report-pane">
        <div className="portal-heading">
          <Tara />
          <div><h1>{heading}</h1><p>Tara akan memeriksa laporanmu. Kamu bisa memantau hasilnya di Tiket saya.</p></div>
        </div>
        {form}
      </section>
}
