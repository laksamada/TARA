import { useRef, useState, type FormEvent } from "react"
import { ArrowRightIcon, CaretDownIcon, CheckCircleIcon, DownloadSimpleIcon, FileCsvIcon, PlusIcon, WarningCircleIcon } from "@phosphor-icons/react"
import { api, downloadReport, explain, RequestError, useRead, type FormState, type Report, type Session } from "./api"
import { ErrorText, Loading, ProjectIcon, Time } from "./shared"

const topics = ["Panduan merek", "Materi presentasi", "Templat dokumen"]

type ReportProblem = (reference?: string) => void

function Help({ report, busy }: { report: ReportProblem; busy: boolean }) {
  return (
    <div className="app-help">
      <span>Ada kendala?</span>
      <button className="plain-link" data-testid="report-current" disabled={busy} onClick={() => report()}>
        Laporkan masalah <ArrowRightIcon size={17} />
      </button>
    </div>
  )
}

function FormRequest({ csrf, report }: { csrf: string; report: ReportProblem }) {
  const { data, error, refresh, setData } = useRead<FormState>("projects/forms")
  const [topic, choose] = useState<string>()
  const [sending, setSending] = useState(false)
  const [another, setAnother] = useState(false)
  const [message, setMessage] = useState("")
  const selected = topic ?? (data?.reference && !another ? data.topic : "")

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (sending || !data || (data.confirmation && !another)) return
    setSending(true)
    setMessage("")
    try {
      const { detail, reference } = await api<{detail: string; reference: string}>("projects/forms", csrf, { topic: selected })
      setData({ ...data, topic: selected, error: null, confirmation: detail, reference })
      setAnother(false)
      refresh()
    } catch (error) {
      if (error instanceof RequestError && error.reference && (error.status === 500 || error.status === 422)) {
        setData({ ...data, topic: selected, confirmation: null, error: error.message, reference: error.reference })
        setAnother(false)
        refresh()
      } else {
        setMessage(explain(error))
      }
    } finally {
      setSending(false)
    }
  }

  if (!data) return error ? <ErrorText text={error} retry={refresh} /> : <Loading>Memuat formulir…</Loading>
  if (data.confirmation && !another) return (
    <>
      <section className="connected confirmed">
        <h2>Permintaan dokumen</h2>
        <p>{data.topic}</p>
        <p role="status" className="green" data-testid="forms-confirmation">
          <CheckCircleIcon weight="fill" /> {data.confirmation}
        </p>
        {data.reference && !data.confirmation.includes(data.reference) && (
          <p className="secondary">Referensi <span className="ref">{data.reference}</span></p>
        )}
        <p className="secondary">Versi formulir <span className="ref">{data.release}</span></p>
        <ErrorText text={error} retry={refresh} />
        <button className="button secondary-button" data-testid="forms-new" onClick={() => { choose(""); setAnother(true) }}>
          <PlusIcon size={17} /> Pengajuan baru
        </button>
      </section>
      <Help busy={false} report={() => report(data.reference ?? undefined)} />
    </>
  )
  const current = !message && !sending && data.topic === selected && data.error
  return (
    <>
      <form className="connected app-form" onSubmit={submit}>
        <h2>Permintaan dokumen</h2>
        <label htmlFor="topic">Dokumen yang dibutuhkan</label>
        <div className="topic">
          <select id="topic" data-testid="forms-topic" value={selected} disabled={sending} autoFocus={another}
            onChange={e => { choose(e.target.value); setMessage("") }}>
            <option value="">Pilih dokumen</option>
            {topics.filter(name => !another || name !== data.topic).map(name => <option key={name}>{name}</option>)}
          </select>
          <CaretDownIcon size={16} />
        </div>
        <button className="button" data-testid="forms-submit" type="submit" disabled={sending}>
          {sending ? "Mengirim…" : "Kirim"}
        </button>
        {current && (
          <div className="app-warning" role="alert" data-testid="forms-error">
            <WarningCircleIcon weight="bold" />
            <div>
              <strong>{data.error}</strong>
              {data.reference && <p>Referensi <span className="ref">{data.reference}</span></p>}
            </div>
          </div>
        )}
        <ErrorText text={message || error} retry={error ? refresh : undefined} />
      </form>
      <Help busy={sending} report={() => report(current ? data.reference ?? undefined : undefined)} />
    </>
  )
}

type Campaign = { name: string; visits: number; signups: number }

function ReportFile({ csrf, report }: { csrf: string; report: ReportProblem }) {
  const { data, error, refresh, setData } = useRead<Report>("projects/reports")
  const [busy, setBusy] = useState<"download" | "generate" | null>(null)
  const [message, setMessage] = useState("")
  const [inputError, setInputError] = useState("")
  const source = useRef<HTMLDetailsElement>(null)
  const custom = useRef<HTMLDetailsElement>(null)
  const heading = useRef<HTMLHeadingElement>(null)
  async function run(action: "download" | "generate", campaign?: Campaign) {
    if (busy || !data) return
    setBusy(action)
    setMessage("")
    setInputError("")
    try {
      if (action === "download") await downloadReport(data.period)
      else {
        const next = await api<Report>("projects/reports/generate", csrf, { period: data.period, campaign })
        setData(next)
        if (campaign) {
          if (custom.current) custom.current.open = false
          if (source.current) source.current.open = true
          heading.current?.focus()
        }
      }
    } catch (error) {
      if (campaign) setInputError(explain(error))
      else setMessage(explain(error))
      refresh()
    } finally {
      setBusy(null)
    }
  }

  function createCustom(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    void run("generate", {
      name: String(form.get("name")),
      visits: Number(form.get("visits")),
      signups: Number(form.get("signups")),
    })
  }

  if (!data) return error ? <ErrorText text={error} retry={refresh} /> : <Loading>Memuat informasi file…</Loading>
  const ready = data.status === "ready"
  return (
    <>
      <section className="connected report-file">
        <div className="file-title">
          <FileCsvIcon size={42} />
          <div>
            <h2 ref={heading} tabIndex={-1}>{data.title}</h2>
            <p>Periode {data.period}</p>
            <p>Diperbarui <Time at={data.updated_at} format="full" /></p>
            {data.release && <p>Versi ekspor <span className="ref">{data.release}</span></p>}
          </div>
        </div>
        <p className={ready ? "green" : "app-warning"} role="status" data-testid="file-status">
          {busy === "generate" ? "Menyiapkan laporan baru…" : ready ? "File CSV siap diunduh." : (
            <><WarningCircleIcon weight="bold" /> Ekspor gagal. File CSV belum tersedia.</>
          )}
        </p>
        <div className="file-actions">
          <button className="button" data-testid="download-csv" disabled={!ready || Boolean(busy)} onClick={() => run("download")}>
            <DownloadSimpleIcon /> {busy === "download" ? "Mengunduh…" : "Unduh CSV"}
          </button>
          <button className="button secondary-button" data-testid="generate-report" disabled={Boolean(busy)} onClick={() => run("generate")}>
            <PlusIcon size={17} /> Buat laporan berikutnya
          </button>
        </div>
        <ErrorText text={message || error} retry={error ? refresh : undefined} />
      </section>
      <Help busy={Boolean(busy)} report={report} />
      <div className="campaign-tools">
        <details ref={source}>
          <summary data-testid="source-toggle">Data sumber · {data.rows} baris <CaretDownIcon /></summary>
          <table aria-label={"Kampanye periode " + data.period} data-testid="source-data">
            <thead><tr><th scope="col">Kampanye</th><th scope="col">Kunjungan</th><th scope="col">Pendaftaran</th></tr></thead>
            <tbody>{data.source.map(([name, visits, signups], i) =>
              <tr key={i}><th scope="row">{name}</th><td>{visits}</td><td>{signups}</td></tr>
            )}</tbody>
          </table>
        </details>
        <details ref={custom}>
          <summary data-testid="custom-toggle">Buat laporan dengan data sendiri <CaretDownIcon /></summary>
          <form className="campaign-form" onSubmit={createCustom} onChange={() => setInputError("")}>
            <p id="campaign-note">Gunakan data contoh. Rekan di ruang ini juga bisa melihat laporan baru.</p>
            <label>Nama kampanye
              <textarea name="name" required rows={2} maxLength={80} aria-describedby="campaign-note" disabled={Boolean(busy)} />
            </label>
            <label>Kunjungan<input name="visits" required type="number" min={0} max={9999999} disabled={Boolean(busy)} /></label>
            <label>Pendaftaran<input name="signups" required type="number" min={0} max={9999999} disabled={Boolean(busy)} /></label>
            <ErrorText text={inputError} />
            <button className="button" data-testid="generate-custom" disabled={Boolean(busy)}>
              {busy === "generate" ? "Menyiapkan…" : "Buat laporan periode " + (data.period + 1)}
            </button>
          </form>
        </details>
      </div>
    </>
  )
}

export function ProjectPage({ id, session, report }: { id: "reports" | "forms"; session: Session; report: ReportProblem }) {
  const project = session.projects.find(p => p.id === id)
  const App = id === "forms" ? FormRequest : ReportFile
  return (
    <div className="page application">
      <div className="app-kicker"><ProjectIcon id={id} /> Aplikasi terhubung</div>
      <h1>{project?.name}</h1>
      <p className="test-note">Ruang uji internal. Tidak ada permintaan yang dikirim ke luar.</p>
      <App csrf={session.csrf} report={report} />
    </div>
  )
}
