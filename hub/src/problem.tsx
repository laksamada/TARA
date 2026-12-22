import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react"
import { ArrowLeftIcon, CheckIcon, MagnifyingGlassIcon, StopIcon } from "@phosphor-icons/react"
import { api, ApiError, type Handoff, type Job, type ProblemDetail, type TicketStatus } from "./api"
import { useData } from "./data"
import { link } from "./route"
import {
  Button, Dialog, ErrorText, Failed, Field, Loading, Notice, Old, Path, Status, Tag, toast, useAction, useAuth, useNow, When,
} from "./ui"
import { Tara } from "./Tara"
import { Citations, ProposalReview } from "./proposal"
import { Evidence, Timeline, useDraft } from "./ticket"
import { active, ago, clock, moment, number, PROBLEM, processor, PROPOSAL, TICKET } from "./words"

const STAGES = ["Membaca daftar berkas", "Mencari bagian terkait", "Memeriksa kode", "Menyusun usulan", "Memvalidasi usulan"]
const working = (job: Job | null | undefined) => job?.state === "queued" || job?.state === "running"

export function ProblemPage({ id }: { id: string }) {
  const problem = useData("problem/" + id, signal => api.problem(id, signal), data => working(data?.job) || data?.status === "analysing")
  const { data, error } = problem
  const first = data?.tickets[0]?.id
  const ticket = useData(first ? "ticket/" + first : null, signal => api.ticket(first!, signal))
  const step = useRef<HTMLHeadingElement>(null)
  const focusStep = () => requestAnimationFrame(() => step.current?.focus())
  const wasWorking = useRef(false)
  const running = working(data?.job)
  useEffect(() => {
    // The panel that held the focus disappears when the job ends. Move to its result only in that case.
    if (wasWorking.current && !running && document.activeElement === document.body) focusStep()
    wasWorking.current = running
  }, [running])

  if (!data) {
    return (
      <div className="page"><h1 className="visually-hidden">Masalah {id}</h1>
        {error ? <Failed error={error} retry={() => void problem.refresh()} /> : <Loading rows={6} label="Memuat masalah" />}
      </div>
    )
  }
  const changed = async () => { await problem.refresh(); focusStep() }
  const others = data.tickets.slice(1)
  return (
    <div className="page problem">
      <header className="page-head">
        <a className="back button quiet" href={link("tiket", { situs: data.project.id })}><ArrowLeftIcon aria-hidden="true" />{data.project.name}</a>
        <h1>{data.title}</h1>
        <p className="problem-meta">
          <Status state={PROBLEM[data.status]} />
          <span>{data.reports > 1 ? data.reports + " laporan" : "1 laporan"}</span>
          <span className="ref">{data.id}</span>
          {data.regressions > 0 && <Tag tone="bad">Pernah muncul lagi {data.regressions} kali</Tag>}
        </p>
        <Path state={PROBLEM[data.status]} />
        {error && <Old error={error} />}
      </header>

      <div className="problem-body">
        <div className="problem-main">
          <section aria-labelledby="dialami">
            <h2 id="dialami">Yang dialami pelapor</h2>
            {data.tickets[0]
              ? <blockquote><p>{data.tickets[0].message}</p>
                  <footer>{ticket.data?.reporter.name ?? "Pelapor"}, <When at={data.tickets[0].created_at}>{ago(data.tickets[0].created_at)}</When>. <a href={link("tiket/" + data.tickets[0].id)}>Buka tiket</a></footer>
                </blockquote>
              : <p className="muted">Belum ada laporan yang terhubung.</p>}
            {others.length > 0 && (
              <details className="others">
                <summary>{others.length} laporan lain</summary>
                <ul>{others.map(item => (
                  <li key={item.id}><a href={link("tiket/" + item.id)}>{item.message}</a><Status state={TICKET[item.status]} /></li>
                ))}</ul>
              </details>
            )}
          </section>

          <section aria-labelledby="error-judul">
            <h2 id="error-judul">Error yang tercatat</h2>
            {data.signature ? <p className="signature"><code>{data.signature}</code></p>
              : <p className="muted">Tidak ada ciri teknis yang pasti, jadi laporan lain tidak digabung otomatis.</p>}
            {ticket.data?.signals && <details className="browser-evidence" open={!data.proposal && !data.traceback}><summary>Bukti dari browser</summary><Evidence signals={ticket.data.signals} /></details>}
            <Traceback problem={data} changed={() => problem.refresh()} />
          </section>

          <Current problem={data} heading={step} changed={changed} refresh={problem.refresh} />
        </div>

        <aside aria-label="Riwayat masalah" className="problem-side">
          {data.history.length > 0 && (
            <section>
              <h2>Usulan sebelumnya</h2>
              <ul className="history">{data.history.map(card => (
                <li key={card.id}><strong>{PROPOSAL[card.state]}</strong><span>{card.summary}</span><When at={card.created_at}>{ago(card.created_at)}</When></li>
              ))}</ul>
            </section>
          )}
          <section>
            <h2>Riwayat</h2>
            {data.timeline.length ? <Timeline events={data.timeline} /> : <p className="muted">Belum ada catatan.</p>}
          </section>
        </aside>
      </div>
    </div>
  )
}

type PartProps = {
  problem: ProblemDetail; heading: React.RefObject<HTMLHeadingElement | null>
  changed: () => Promise<void>; refresh: () => Promise<void>
}

function Current(props: PartProps) {
  const { problem, heading } = props
  if (working(problem.job)) return <Analysing job={problem.job!} {...props} />
  if (problem.proposal && (problem.status === "proposed" || problem.status === "fixing")) return <ProposalReview proposal={problem.proposal} {...props} />
  if (problem.status === "released" || problem.status === "verified") return <Released {...props} />
  if (problem.status === "fixing") {
    return (
      <section aria-labelledby="langkah" className="step">
        <h2 id="langkah" ref={heading} tabIndex={-1}>Dikerjakan tanpa usulan Tara</h2>
        <p>Setelah perbaikannya terpasang di situs, tandai di sini. Pertanyaan "Sudah bisa?" lalu tampil di halaman laporan pelapor.</p>
        <Release {...props} />
        <div className="alternative">
          <p>Belum berhasil, atau masalah ini terambil tanpa sengaja?</p>
          <Move {...props} to="reopen" label="Kembalikan ke daftar">
            Masalah ini bisa dicari lagi penyebabnya, dan tiketnya kembali ke Perlu perbaikan. Alasanmu hanya dibaca tim.
          </Move>
        </div>
      </section>
    )
  }
  if (problem.status === "closed") {
    const { closed } = problem
    return (
      <section aria-labelledby="langkah" className="step">
        <h2 id="langkah" ref={heading} tabIndex={-1}>Masalah ini sudah ditutup</h2>
        {closed && <><p>Ditutup {moment(closed.at)} oleh {closed.by}.</p>
          <figure className="answer"><figcaption>Alasan yang dibaca pelapor</figcaption><blockquote>{closed.reason}</blockquote></figure></>}
        <div className="alternative">
          <p>Kalau error teknisnya sama persis, laporan baru masuk ke petugas bersama alasan ini. Masalahnya tidak terbuka sendiri.</p>
          <Move {...props} to="reopen" label="Buka lagi">
            Masalah ini kembali ke daftar yang perlu dikerjakan. Tiket yang ikut ditutup kembali ke Perlu perbaikan, dan pelapornya melihat status itu. Alasanmu hanya dibaca tim.
          </Move>
        </div>
      </section>
    )
  }
  return <Start {...props} />
}

function Start({ problem, heading, changed, refresh }: PartProps) {
  const { session } = useAuth()
  const [instruction, setInstruction] = useDraft("analyse/" + problem.id)
  const start = useAction()
  const take = useAction()
  const failed = problem.job?.state === "failed" ? problem.job : null
  const { ok, reason } = problem.can_analyse
  const project = useData("project/" + problem.project.id, signal => api.project(problem.project.id, signal))
  const access = project.data?.code_access
  const closing = reporters(problem, "code", "it")
  const submit = (event: FormEvent) => {
    event.preventDefault()
    void start.run(async () => { await api.analyse(problem.id, instruction.trim() || undefined); setInstruction(""); await changed() })
  }
  return (
    <>
      {problem.handoff && <HandoffResult handoff={problem.handoff} />}
      <section aria-labelledby="langkah" className="step">
        <h2 id="langkah" ref={heading} tabIndex={-1}>{problem.handoff || failed ? "Lanjutkan pencarian" : "Cari penyebabnya di kode"}</h2>
        {failed && <Notice tone="bad" title="Pencarian terakhir gagal"><p>{failed.error ?? "Tara berhenti sebelum selesai."} Tidak ada kode yang berubah.</p></Notice>}
        {!failed && problem.history[0]?.state === "stale" && <Notice tone="wait"><p>Usulan sebelumnya tidak berlaku lagi karena keadaannya sudah berubah. Tara bisa menyusun yang baru.</p></Notice>}
        {problem.job?.state === "cancelled" && <Notice><p>Pencarian terakhir dibatalkan.</p></Notice>}
        <p>Tara membaca repository situs ini pada satu versi, mencari baris penyebabnya, lalu menyusun usulan perbaikan. Tidak ada yang diubah.</p>
        {access === "local" && <p className="hint">Kode hanya dibaca model di jaringanmu sendiri.</p>}
        {access === "cloud" && active(session.models.cloud) && <p className="hint">Yang membaca kode: {processor(session.models.cloud)}.</p>}
        {ok
          ? <form onSubmit={submit} className="stack">
              <Field label="Petunjuk untuk Tara (opsional)" hint="Misalnya bagian yang baru saja kamu ubah.">
                {props => <textarea {...props} rows={2} maxLength={500} value={instruction} onChange={event => setInstruction(event.target.value)} />}
              </Field>
              <ErrorText>{start.error}</ErrorText>
              <div className="actions"><Button type="submit" busy={start.busy} icon={<MagnifyingGlassIcon aria-hidden="true" />}>{failed ? "Coba cari lagi" : "Cari penyebab di kode"}</Button></div>
            </form>
          : <Notice tone="wait" title="Pencarian belum bisa dimulai">
              <p>{reason ?? "Akses kode untuk situs ini belum menyala."}</p>
              {access === "off" && session.role === "owner" && <p><a href={link("situs/" + problem.project.id + "/kode")}>Buka pengaturan akses kode</a></p>}
            </Notice>}
        <div className="alternative">
          <p>Sudah tahu penyebabnya? Ambil masalah ini dan kerjakan dengan caramu sendiri.</p>
          <Button type="button" kind="plain" busy={take.busy} onClick={() => void take.run(async () => { await api.take(problem.id); await changed() })}>Kerjakan sendiri</Button>
          <ErrorText>{take.error}</ErrorText>
        </div>
        <details className="alternative-release">
          <summary>Perbaikannya sudah terpasang?</summary>
          <Release problem={problem} changed={changed} refresh={refresh} heading={heading} />
        </details>
        <div className="alternative">
          <p>Ternyata bukan kerusakan di situsmu, misalnya error dari ekstensi browser?</p>
          <Move problem={problem} changed={changed} to="close" label="Tutup masalah">
            {closing.count > 0 ? `Tiket yang masih terbuka ikut ditutup, dan ${closing.words} akan membaca alasanmu.`
              : "Tidak ada tiket terbuka yang ikut ditutup."} Kalau error teknisnya sama persis, laporan baru masuk ke petugas bersama alasan ini.
          </Move>
        </div>
      </section>
    </>
  )
}

function Analysing({ job, heading, refresh }: PartProps & { job: Job }) {
  const { busy, error, run } = useAction()
  const now = useNow(true)
  const base = useRef({ elapsed: job.elapsed, at: Date.now() })
  if (base.current.elapsed !== job.elapsed) base.current = { elapsed: job.elapsed, at: Date.now() }
  const elapsed = job.state === "running" ? base.current.elapsed + Math.max(0, now - base.current.at) / 1000 : 0
  const at = STAGES.indexOf(job.stage)
  return (
    <section aria-labelledby="langkah" className="step analysing">
      <Tara mood="thinking" size={96} />
      <div>
        <h2 id="langkah" ref={heading} tabIndex={-1}>{job.state === "queued" ? "Menunggu giliran" : "Sedang mencari penyebab"}</h2>
        <p className="visually-hidden" role="status">{job.stage}</p>
        <ol className="stages">
          {STAGES.map((stage, index) => (
            <li key={stage} className={index < at ? "done" : index === at ? "here" : ""} aria-current={index === at ? "step" : undefined}>
              <span className="stage-mark" aria-hidden="true">{index < at ? <CheckIcon weight="bold" /> : index + 1}</span>{stage}
              {index < at && <span className="visually-hidden"> (selesai)</span>}
            </li>
          ))}
        </ol>
        <div className="stage-foot">
          <p>{job.state === "queued" ? "Dimulai begitu pencarian lain selesai." : <><span className="elapsed" aria-hidden="true">{clock(elapsed)}</span> berjalan, paling lama 10 menit. Kamu boleh menutup halaman ini.</>}</p>
          <Button type="button" kind="plain" busy={busy} icon={<StopIcon aria-hidden="true" />}
            onClick={() => void run(async () => { await api.cancelJob(job.id); await refresh(); toast("Pencarian dibatalkan"); requestAnimationFrame(() => heading.current?.focus()) })}>
            Batalkan
          </Button>
        </div>
        <ErrorText>{error}</ErrorText>
      </div>
    </section>
  )
}

function HandoffResult({ handoff }: { handoff: Handoff }) {
  return (
    <section aria-labelledby="hasil" className="handoff">
      <h2 id="hasil">Belum ada usulan perbaikan</h2>
      <p>Tara sudah memeriksa, tetapi buktinya belum cukup untuk mengusulkan perubahan. Ini hasilnya sebagai titik awal.</p>
      <p className="summary">{handoff.summary}</p>
      <Citations citations={handoff.citations} />
      {handoff.checked.length > 0 && <><h3>Yang sudah diperiksa</h3><ul className="plain-list">{handoff.checked.map((item, index) => <li key={index}>{item}</li>)}</ul></>}
      <FilesRead files={handoff.files_read} />
      <p className="hint">Selesai {moment(handoff.at)}.</p>
    </section>
  )
}

export function FilesRead({ files }: { files: string[] }) {
  if (!files.length) return null
  return (
    <details className="files-read"><summary>{files.length} berkas dibaca</summary>
      <ul>{files.map(file => <li key={file}><code>{file}</code></li>)}</ul>
    </details>
  )
}

function Traceback({ problem, changed }: { problem: ProblemDetail; changed: () => Promise<void> }) {
  const [text, setText] = useDraft("traceback/" + problem.id)
  const [open, setOpen] = useState(Boolean(text))
  const { busy, error, run } = useAction()
  const button = useRef<HTMLButtonElement>(null)
  const submit = (event: FormEvent) => {
    event.preventDefault()
    void run(async () => {
      await api.traceback(problem.id, text)
      setText("")
      setOpen(false)
      await changed()
      toast("Jejak error disimpan")
      requestAnimationFrame(() => button.current?.focus())
    })
  }
  const allowed = problem.status === "open"
  return (
    <div className="traceback">
      {problem.traceback && <><h3>Jejak error dari server</h3><pre className="raw" tabIndex={0} aria-label="Jejak error dari server">{problem.traceback}</pre></>}
      {allowed && !open && <Button ref={button} type="button" kind="plain" onClick={() => setOpen(true)}>{problem.traceback ? "Ganti jejak error" : "Tempel jejak error dari server"}</Button>}
      {allowed && open && (
        <form onSubmit={submit} className="stack">
          <Field label="Jejak error (traceback)" hint="Salin dari log server. Email, nomor, dan rahasia yang dikenali akan disamarkan sebelum disimpan. Tetap periksa dulu isinya.">
            {props => <textarea {...props} className="mono" rows={7} required maxLength={20000} autoFocus spellCheck={false} value={text} onChange={event => setText(event.target.value)} />}
          </Field>
          <ErrorText>{error}</ErrorText>
          <div className="actions">
            <Button type="submit" busy={busy}>Simpan jejak error</Button>
            <Button type="button" kind="quiet" onClick={() => { setOpen(false); requestAnimationFrame(() => button.current?.focus()) }}>Batal</Button>
          </div>
        </form>
      )}
    </div>
  )
}

/** The page holds the newest 200 reports, so a larger problem only gives a lower bound. */
function reporters(problem: ProblemDetail, ...states: TicketStatus[]) {
  const count = problem.tickets.filter(ticket => states.includes(ticket.status)).length
  return { count, words: (problem.reports > problem.tickets.length ? "sedikitnya " : "") + number(count) + " pelapor" }
}

/** Moving a problem back or closing it needs a reason. Reporters only read the reason for closing. */
export function Move({ problem, changed, to, label, children }: {
  problem: ProblemDetail; changed: () => Promise<void>; to: "reopen" | "close"; label: string; children: ReactNode
}) {
  const [open, setOpen] = useState(false)
  const [reason, setReason] = useDraft(to + "/" + problem.id)
  const { busy, error, run } = useAction()
  const submit = (event: FormEvent) => {
    event.preventDefault()
    void run(async () => {
      try {
        await (to === "close" ? api.closeProblem(problem.id, reason.trim()) : api.reopen(problem.id, reason.trim(), problem.status))
      } catch (error) {
        if (!(error instanceof ApiError && error.status === 409)) throw error
        // This page was out of date. The reason stays as a draft in case it still applies.
        setOpen(false)
        toast(error.message)
        await changed()
        return
      }
      setReason("")
      setOpen(false)
      toast(to === "close" ? "Masalah ditutup" : "Masalah kembali ke daftar")
      await changed()
    })
  }
  return (
    <>
      <Button type="button" kind="plain" onClick={() => setOpen(true)}>{label}</Button>
      {open && (
        <Dialog title={label + "?"} onClose={() => setOpen(false)}>
          <form onSubmit={submit} className="stack">
            <p>{children}</p>
            <Field label={to === "close" ? "Alasan untuk pelapor dan tim" : "Alasan untuk tim"}>
              {props => <textarea {...props} rows={3} required minLength={3} maxLength={to === "close" ? 300 : 500} value={reason} onChange={event => setReason(event.target.value)} />}
            </Field>
            <ErrorText>{error}</ErrorText>
            <div className="actions">
              <Button type="submit" busy={busy}>{label}</Button>
              <Button type="button" kind="quiet" onClick={() => setOpen(false)}>Batal</Button>
            </div>
          </form>
        </Dialog>
      )}
    </>
  )
}

export function Release({ problem, changed }: PartProps) {
  const [version, setVersion] = useState("")
  const [asking, setAsking] = useState(false)
  const { busy, error, run } = useAction()
  const asked = reporters(problem, "code", "fixing", "it")
  return (
    <>
      <form className="release" onSubmit={event => { event.preventDefault(); setAsking(true) }}>
        <Field label="Versi (opsional)">{props => <input {...props} maxLength={60} placeholder="misalnya 2.4.1" value={version} onChange={event => setVersion(event.target.value)} />}</Field>
        <Button type="submit">Tandai sudah dirilis</Button>
      </form>
      {asking && (
        <Dialog title="Perbaikannya sudah terpasang?" onClose={() => setAsking(false)}>
          <div className="stack">
            <p>{asked.count > 0 ? `Pertanyaan "Sudah bisa?" akan tampil di halaman laporan ${asked.words}.`
              : "Tidak ada pelapor yang sedang menunggu, jadi tidak ada yang ditanya."} Lanjutkan hanya kalau versi barunya sudah bisa dipakai di situs.</p>
            <ErrorText>{error}</ErrorText>
            <div className="actions">
              <Button type="button" busy={busy} onClick={() => void run(async () => {
                await api.release(problem.id, version.trim() || undefined)
                setAsking(false)
                toast("Ditandai sudah dirilis")
                await changed()
              })}>Ya, sudah dirilis</Button>
              <Button type="button" kind="quiet" onClick={() => setAsking(false)}>Batal</Button>
            </div>
          </div>
        </Dialog>
      )}
    </>
  )
}

function Released({ problem, heading, changed }: PartProps) {
  const [note, setNote] = useDraft("verify/" + problem.id)
  const { busy, error, run } = useAction()
  const verified = problem.status === "verified"
  const asked = reporters(problem, "released", "unconfirmed")
  const { released } = problem
  return (
    <section aria-labelledby="langkah" className="step">
      <h2 id="langkah" ref={heading} tabIndex={-1}>{verified ? "Perbaikan sudah dipastikan" : "Menunggu kepastian"}</h2>
      {released && <p>Dirilis {moment(released.at)} oleh {released.by}{released.version && <> dalam versi <code>{released.version}</code></>}.</p>}
      {verified
        ? <p>Pelapor atau tim sudah mencobanya setelah rilis dan hasilnya benar. Kalau ada laporan baru dengan error teknis yang sama persis, masalah ini terbuka kembali.</p>
        : <>
            <p>{asked.count > 0 && `Pertanyaan "Sudah bisa?" sekarang tampil di halaman laporan pelapor. `}Masalah selesai kalau ada yang menjawab ya, atau kamu mencatat hasil pengujian sendiri.</p>
            <form className="stack" onSubmit={event => {
              event.preventDefault()
              void run(async () => { await api.verify(problem.id, note.trim()); setNote(""); toast("Hasil pengujian dicatat"); await changed() })
            }}>
              <Field label="Apa yang kamu uji, dan hasilnya?" hint="Contoh: Checkout 3 barang di versi 2.4.1 dari Chrome, pesanan masuk.">
                {props => <textarea {...props} rows={3} required minLength={10} maxLength={500} value={note} onChange={event => setNote(event.target.value)} />}
              </Field>
              <ErrorText>{error}</ErrorText>
              <div className="actions"><Button type="submit" busy={busy}>Catat pengujian berhasil</Button></div>
            </form>
          </>}
      {problem.proposal && <details className="files-read"><summary>Usulan yang dirilis</summary><p>{problem.proposal.summary}</p></details>}
      <div className="alternative">
        <p>Versi yang dirilis ternyata belum memperbaikinya, atau masalah ini salah ditandai?</p>
        <Move problem={problem} changed={changed} to="reopen" label="Masih bermasalah">
          Masalah ini kembali ke daftar, dan tiketnya kembali ke Perlu perbaikan, kecuali yang pelapornya sudah menjawab Ya. Pelapornya membaca lagi bahwa laporan ini perlu diperbaiki tim pengembang. {problem.proposal ? "Alasanmu dibaca tim dan dipakai Tara saat mencari lagi." : "Alasanmu hanya dibaca tim."}
        </Move>
      </div>
    </section>
  )
}
