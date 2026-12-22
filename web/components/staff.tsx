"use client"

import { useState } from "react"
import { motion } from "motion/react"
import {
  ArrowBendUpRightIcon, CaretDownIcon, CheckCircleIcon, HandPalmIcon, WrenchIcon,
} from "@phosphor-icons/react"
import { explain, type Action, type Staff, type SubmitAction, type Team, type Ticket, type User } from "@/lib/api"
import { dateLabel, teamName } from "@/lib/labels"
import { ErrorMessage } from "./shared"

const fieldNames: Record<string, string> = {
  title: "Halaman", subtitle: "Bagian", service: "Layanan", component: "Komponen", release: "Rilis",
  ref: "Referensi", version: "Versi", value: "Tampilan", source_value: "Nilai sumber", replica_value: "Nilai salinan",
  source_version: "Versi sumber", replica_version: "Versi salinan", operation_id: "Operasi", functional_check: "Uji fungsi",
  procedure: "Prosedur", status: "Status", field: "Bidang", signal: "Indikasi", writable: "Izin ubah",
  attempts: "Percobaan", output_count: "Jumlah file", job_status: "Proses", observation: "Temuan",
  dependency_ok: "Dependensi siap", conflict: "Konflik", running: "Sedang berjalan", error: "Kesalahan",
  detail: "Uraian", period: "Periode", defect: "Cacat aplikasi", transient: "Sementara", retry_safe: "Aman diulang",
  downloadable: "Dapat diunduh", local_edits: "Perubahan lokal", reproduction: "Cara mengulang",
}

function valueLabel(value: unknown) {
  if (value == null || value === "") return "Belum diketahui"
  if (typeof value === "boolean") return value ? "Ya" : "Tidak"
  if (typeof value === "object") return JSON.stringify(value, null, 2)
  return String(value)
}

export function Evidence({ staff }: { staff: Staff }) {
  const [open, setOpen] = useState(false)
  const before = staff.before
  const after = staff.after
  const haveAfter = Object.keys(after).length > 0
  const fixed = ["ref", "version", "value", "status", "signal", "writable", "component"]
  const extras = before.kind === "export"
    ? ["job_status", "error", "attempts", "output_count", "downloadable", "retry_safe", "dependency_ok", "running"]
    : ["field", "source_version", "source_value", "replica_version", "replica_value", "local_edits", "conflict", "defect"]
  const keys = [...fixed, ...extras].filter(key => (before[key] ?? "") !== "" || (after[key] ?? "") !== "")

  return (
    <section className="evidence">
      <h2>Pemeriksaan teknis</h2>
      <dl className="facts">
        <div><dt>Alasan</dt><dd>{staff.reason || staff.proposal?.reason_code || "Belum tersedia"}</dd></div>
        {staff.plan?.checks?.length ? <div><dt>Kueri</dt><dd><code>{staff.plan.checks.join(", ")}</code></dd></div> : null}
        {Boolean(before.observation) && <div><dt>Temuan</dt><dd>{valueLabel(before.observation)}</dd></div>}
        {Boolean(before.reproduction) && <div><dt>Cara mengulang</dt><dd>{valueLabel(before.reproduction)}</dd></div>}
        {Boolean(before.release) && <div><dt>Rilis</dt><dd><code>{valueLabel(before.release)}</code></dd></div>}
        <div><dt>Prosedur</dt><dd>{staff.procedure || "Belum ada"}</dd></div>
        {staff.proposal?.decision && <div><dt>Usulan</dt><dd><code>{staff.proposal.decision}</code></dd></div>}
        {staff.operation_id && <div><dt>ID operasi</dt><dd><code>{staff.operation_id}</code></dd></div>}
        <div><dt>Uji fungsi</dt><dd data-result={staff.functional_check}>{staff.functional_check || "Belum diperiksa"}</dd></div>
        <div><dt>Upaya</dt><dd>{staff.write_attempts} permintaan perubahan · {staff.verify_attempts} pemeriksaan</dd></div>
        <div><dt>Model</dt><dd>{staff.model} · {staff.llm_calls} panggilan</dd></div>
      </dl>
      {keys.length > 0 && <>
        <button type="button" className="disclosure" onClick={() => setOpen(!open)} aria-expanded={open} data-testid="evidence">
          {open ? "Sembunyikan bukti" : haveAfter ? "Bandingkan bukti" : "Lihat bukti"}
          <CaretDownIcon size={17} weight="bold" />
        </button>
        {open && <motion.div
          className="comparison"
          initial={{ y: -5 }} animate={{ y: 0 }} transition={{ duration: 0.18 }}
        >
          <table>
            <thead><tr><th>Pemeriksaan</th><th>{haveAfter ? "Sebelum" : "Temuan"}</th>{haveAfter && <th>Sesudah</th>}</tr></thead>
            <tbody>
              {keys.map(key => <tr key={key}>
                <th scope="row">{fieldNames[key] || key.replaceAll("_", " ")}</th>
                <td data-col={haveAfter ? "Sebelum" : "Temuan"}>{valueLabel(before[key])}</td>
                {haveAfter && <td data-col="Sesudah">{valueLabel(after[key])}</td>}
              </tr>)}
            </tbody>
          </table>
        </motion.div>}
      </>}
    </section>
  )
}

export function StaffPanel({ ticket, user, submit }: { ticket: Ticket; user: User; submit: SubmitAction }) {
  const [message, setMessage] = useState("")
  const [summary, setSummary] = useState("")
  const [evidence, setEvidence] = useState("")
  const [handoff, setHandoff] = useState("")
  const [error, setError] = useState("")
  const [busy, setBusy] = useState<Action>()
  const [panel, setPanel] = useState<"assign" | "resolve" | "repair">()
  const staff = ticket.staff!
  const own = user.id === ticket.owner?.id
  const closed = ticket.status === "CLOSED"
  const editable = own && ticket.status === "ESCALATED" && !staff.reconciling
  const allowed: Team[] = ["it"]
  if (ticket.site === "niaga") allowed.push("dev_niaga")
  if (ticket.site === "people") allowed.push("dev_people")
  const targets = allowed.filter(team => team !== (ticket.team || "it"))
  const canClaim = !closed && !ticket.owner && (user.role === "it" || user.team === ticket.team)

  async function act(action: Action, fields?: Record<string, string>) {
    setError("")
    setBusy(action)
    try {
      await submit(action, fields)
      if (action === "note") setMessage("")
      if (action === "assign") setHandoff("")
      setPanel(undefined)
    } catch (err) {
      setError(explain(err))
    } finally {
      setBusy(undefined)
    }
  }
  return (
    <aside className="staff-panel">
      <h2>Penanganan</h2>
      <dl className="owner-facts">
        <div><dt>Pelapor</dt><dd>{staff.reporter.name} · {staff.reporter.department}</dd></div>
        <div><dt>Tim</dt><dd>{ticket.team ? teamName[ticket.team] : "Tara"}</dd></div>
        {ticket.resolution_mode === "AUTONOMOUS"
          ? <div><dt>Resolusi</dt><dd>Otomatis</dd></div>
          : <div><dt>Petugas</dt><dd>{ticket.owner?.name || "Belum ditugaskan"}</dd></div>}
        {ticket.resolution_mode === "MANUAL" && <div><dt>Resolusi</dt><dd>Manual</dd></div>}
      </dl>
      {canClaim && (
        <button data-testid="claim" disabled={Boolean(busy)} onClick={() => act("claim")} className="button">
          <HandPalmIcon weight="fill" />{busy ? "Mengambil…" : "Ambil alih tiket"}
        </button>
      )}
      {own && !closed && !editable && <p role="status">Pemeriksaan masih berjalan. Tunggu hasilnya sebelum mengambil tindakan lain.</p>}
      {editable && (
        <fieldset className="actions" disabled={Boolean(busy)}>
          {staff.can_repair && <button
            data-testid="repair" className="button" onClick={() => setPanel("repair")}
            aria-expanded={panel === "repair"}
          >
            <WrenchIcon weight="fill" />Jalankan pemulihan
          </button>}
          {targets.length > 0 && <button className="button secondary" data-testid="assign" onClick={() => setPanel("assign")} aria-expanded={panel === "assign"}>
            <ArrowBendUpRightIcon weight="bold" />Alihkan ke tim lain
          </button>}
          <button className="button secondary" onClick={() => setPanel("resolve")} data-testid="resolve" aria-expanded={panel === "resolve"}>
            <CheckCircleIcon />Tutup dengan bukti
          </button>
          {panel === "repair" && staff.can_repair && (
            <form onSubmit={event => { event.preventDefault(); act("repair") }}>
              <p>Jalankan pemulihan untuk <strong>{ticket.title}</strong>? Tiket akan ditutup setelah hasilnya terverifikasi.</p>
              <PanelButtons pending={Boolean(busy)} cancel={() => setPanel(undefined)} label="Jalankan" action="repair" />
            </form>
          )}
          {panel === "assign" && targets.length > 0 && (
            <form onSubmit={event => {
              event.preventDefault()
              act("assign", { message: handoff.trim(), team: String(new FormData(event.currentTarget).get("team")) })
            }}>
              <label>Tim tujuan
                <select data-testid="assign-team" name="team" required>
                  {targets.map(team => <option key={team} value={team}>{teamName[team]}</option>)}
                </select>
              </label>
              <label>Alasan pengalihan
                <textarea data-testid="assign-input" required maxLength={1000} rows={3} value={handoff} onChange={e => setHandoff(e.target.value)} />
              </label>
              <PanelButtons pending={Boolean(busy)} disabled={!handoff.trim()} cancel={() => setPanel(undefined)} label="Alihkan" action="assign" />
            </form>
          )}
          {panel === "resolve" && (
            <form onSubmit={event => { event.preventDefault(); act("resolve", { summary: summary.trim(), evidence: evidence.trim() }) }}>
              <label>Ringkasan untuk pelapor
                <textarea data-testid="resolve-summary" rows={3} required maxLength={500} value={summary} onChange={e => setSummary(e.target.value)} />
              </label>
              <label>Bukti pemeriksaan
                <textarea data-testid="resolve-evidence" rows={3} required maxLength={1000} value={evidence} onChange={e => setEvidence(e.target.value)} />
              </label>
              <PanelButtons pending={Boolean(busy)} disabled={!summary.trim() || !evidence.trim()} cancel={() => setPanel(undefined)} label="Tutup tiket" action="resolve" />
            </form>
          )}
        </fieldset>
      )}
      {error && <ErrorMessage message={error} />}
      {(editable || staff.notes.length > 0) && (
        <div className="notes">
          <h3>Catatan internal</h3>
          {staff.notes.map((note, index) => <div key={index}>
            <strong>{note.author}</strong>
            <time dateTime={note.at}>{dateLabel(note.at)}</time>
            <p>{note.text}</p>
          </div>)}
          {editable && (
            <form onSubmit={event => { event.preventDefault(); act("note", { message: message.trim() }) }}>
              <label>Tambah catatan
                <textarea disabled={Boolean(busy)} data-testid="note-input" maxLength={1000} rows={3} required value={message} onChange={e => setMessage(e.target.value)} />
              </label>
              <button className="button secondary" data-testid="note-submit" disabled={Boolean(busy) || !message.trim()}>
                {busy === "note" ? "Menyimpan…" : "Simpan catatan"}
              </button>
            </form>
          )}
        </div>
      )}
    </aside>
  )
}

function PanelButtons({ pending, disabled, cancel, label, action }: {
  pending: boolean; disabled?: boolean; cancel: () => void; label: string; action: string
}) {
  return <div className="form-actions">
    <button type="button" className="plain" onClick={cancel}>Batal</button>
    <button type="submit" data-testid={action + "-submit"} className="button" disabled={disabled}>{pending ? "Memproses…" : label}</button>
  </div>
}
