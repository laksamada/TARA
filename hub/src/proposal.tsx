import { useState, type FormEvent } from "react"
import { DownloadSimpleIcon, FlaskIcon } from "@phosphor-icons/react"
import { api, ApiError, type Citation, type ProblemDetail, type Proposal } from "./api"
import { useData } from "./data"
import { Diff } from "./diff"
import { FilesRead, Move, Release } from "./problem"
import { Button, Dialog, ErrorText, Field, Loading, Notice, Snippet, toast, useAction, useAuth } from "./ui"
import { useDraft } from "./ticket"
import { ago, CONFIDENCE, moment, place } from "./words"

type Props = {
  proposal: Proposal; problem: ProblemDetail; heading: React.RefObject<HTMLHeadingElement | null>
  changed: () => Promise<void>; refresh: () => Promise<void>
}

export function Citations({ citations }: { citations: Citation[] }) {
  if (!citations.length) return null
  return (
    <ul className="citations">
      {citations.map((item, index) => (
        <li key={index}>
          <p><code>{place(item)}</code></p>
          <pre tabIndex={0} aria-label={"Kode di " + place(item)}><code>{item.snippet}</code></pre>
          <p className="hint">Cocok dengan bukti: <code>{item.signal}</code></p>
        </li>
      ))}
    </ul>
  )
}

export function ProposalReview(props: Props) {
  const { proposal, heading } = props
  const [dialog, setDialog] = useState<"approve" | "reject" | "stale" | null>(null)
  const ready = proposal.state === "ready"
  return (
    <>
      <section aria-labelledby="penyebab">
        <h2 id="penyebab" ref={ready ? heading : undefined} tabIndex={-1}>Penyebab yang ditemukan</h2>
        {proposal.scripted && <Notice tone="wait" title="Mode uji"><p>Usulan ini jawaban contoh yang sudah disiapkan, bukan hasil model sungguhan.</p></Notice>}
        <p className="summary">{proposal.summary}</p>
        <Citations citations={proposal.citations} />
      </section>

      <section aria-labelledby="perubahan">
        <h2 id="perubahan">Perubahan yang diusulkan</h2>
        <p className="hint">Untuk cabang <code>{proposal.branch}</code> pada versi <code>{proposal.base_commit.slice(0, 10)}</code>. Dibuat {ago(proposal.created_at)}.</p>
        <Diff diff={proposal.diff} files={proposal.files} />
      </section>

      <section aria-labelledby="alasan" className="model-reason">
        <h2 id="alasan">Alasan dari model</h2>
        <p className="hint">Ini saran, bukan fakta. Keyakinan model {CONFIDENCE[proposal.confidence]}.</p>
        <p>{proposal.reason}</p>
        <FilesRead files={proposal.files_read} />
        <p className="hint">{proposal.scripted ? "Jawaban ini sudah disiapkan untuk pengujian. Tidak ada kode yang dikirim ke model." : <>Diproses oleh {proposal.processor} dengan <code>{proposal.model}</code>.</>}</p>
      </section>

      <section aria-labelledby="uji">
        <h2 id="uji">Yang perlu kamu uji</h2>
        {proposal.tests.length ? <ul className="plain-list">{proposal.tests.map((test, index) => <li key={index}>{test}</li>)}</ul>
          : <p className="muted">Model tidak memberi langkah uji. Ulangi langkah pelapor, lalu coba satu kasus lain yang mirip.</p>}
      </section>

      {ready && (
        <div className="decision">
          <p><FlaskIcon weight="fill" aria-hidden="true" /><span><strong>Belum diuji.</strong><span className="more-words"> Tara tidak menjalankan kode situsmu.</span></span></p>
          <div className="actions">
            <Button type="button" kind="plain" onClick={() => setDialog("reject")}>Kembalikan dengan alasan</Button>
            <Button type="button" onClick={() => setDialog("approve")}>Setujui</Button>
          </div>
        </div>
      )}
      {proposal.state === "approved" && <Approved {...props} />}

      {dialog === "approve" && <Approve {...props} close={() => setDialog(null)} stale={() => setDialog("stale")} />}
      {dialog === "reject" && <Reject {...props} close={() => setDialog(null)} />}
      {dialog === "stale" && <Stale {...props} close={() => { setDialog(null); void props.refresh() }} />}
    </>
  )
}

function Approve({ proposal, problem, changed, close, stale }: Props & { close: () => void; stale: () => void }) {
  const auth = useAuth()
  const project = useData("project/" + problem.project.id, signal => api.project(problem.project.id, signal))
  const [need, setNeed] = useState(() => !auth.fresh())
  const [password, setPassword] = useState("")
  const { busy, error, run } = useAction()
  const submit = async (event: FormEvent) => {
    event.preventDefault()
    await run(async () => {
      if (need) {
        auth.confirmed((await api.reauth(password)).until)
        setNeed(false)
        setPassword("")
      }
      try {
        await api.approve(proposal)
      } catch (problem) {
        if (problem instanceof ApiError && problem.code === "stale") { stale(); return }
        if (problem instanceof ApiError && problem.code === "reauth") setNeed(true)
        throw problem
      }
      close()
      toast("Usulan disetujui")
      await changed()
    })
  }
  const sensitive = proposal.files.filter(file => file.sensitive)
  return (
    <Dialog title="Setujui perubahan ini?" onClose={close}>
      <form onSubmit={submit} className="stack">
        <dl className="facts">
          <div><dt>Repository</dt><dd>{project.data?.repo ? <code>{project.data.repo.name}</code> : project.error ? "Tidak bisa dibaca" : <Loading rows={1} />}</dd></div>
          <div><dt>Cabang</dt><dd><code>{proposal.branch}</code></dd></div>
          <div><dt>Berkas</dt><dd><ul className="file-list">{proposal.files.map(file => (
            <li key={file.path}><code>{file.path}</code> <span>+{file.added} −{file.removed}</span></li>
          ))}</ul></dd></div>
        </dl>
        {sensitive.length > 0 && <Notice tone="wait"><p>{sensitive.length === 1 ? "Satu berkas menyangkut" : sensitive.length + " berkas menyangkut"} login, pembayaran, atau hak akses.</p></Notice>}
        <p>Tara tidak mengubah repository-mu. Setelah disetujui, kamu mengunduh patch, mengujinya, lalu merilisnya sendiri. Perubahan ini <strong>belum diuji</strong>.</p>
        {need && (
          <Field label="Kata sandimu" hint="Diminta lagi karena sudah lebih dari 15 menit.">
            {props => <input {...props} type="password" autoComplete="current-password" required value={password} onChange={event => setPassword(event.target.value)} />}
          </Field>
        )}
        <ErrorText>{error}</ErrorText>
        <div className="actions">
          <Button type="submit" busy={busy}>Setujui perubahan</Button>
          <Button type="button" kind="quiet" onClick={close}>Batal</Button>
        </div>
      </form>
    </Dialog>
  )
}

function Reject({ proposal, changed, close }: Props & { close: () => void }) {
  const [reason, setReason] = useDraft("reject/" + proposal.id)
  const { busy, error, run } = useAction()
  const submit = (event: FormEvent) => {
    event.preventDefault()
    void run(async () => {
      await api.reject(proposal.id, reason.trim())
      setReason("")
      close()
      toast("Usulan dikembalikan")
      await changed()
    })
  }
  return (
    <Dialog title="Kembalikan usulan" onClose={close}>
      <form onSubmit={submit} className="stack">
        <Field label="Apa yang belum tepat?" hint="Alasan ini tersimpan di riwayat masalah dan dipakai Tara saat mencari lagi.">
          {props => <textarea {...props} rows={4} required minLength={3} maxLength={500} value={reason} onChange={event => setReason(event.target.value)} />}
        </Field>
        <ErrorText>{error}</ErrorText>
        <div className="actions">
          <Button type="submit" busy={busy}>Kembalikan</Button>
          <Button type="button" kind="quiet" onClick={close}>Batal</Button>
        </div>
      </form>
    </Dialog>
  )
}

function Stale({ problem, changed, close }: Props & { close: () => void }) {
  const { busy, error, run } = useAction()
  return (
    <Dialog title="Kodenya sudah berubah" onClose={close}>
      <div className="stack">
        <p>Berkas yang disentuh usulan ini diubah setelah Tara membacanya. Menyetujuinya sekarang bisa menimpa perubahan orang lain, jadi usulan ini tidak bisa dipakai lagi.</p>
        <p>Tara bisa membaca versi terbaru dan menyusun usulan baru.</p>
        <ErrorText>{error}</ErrorText>
        <div className="actions">
          <Button type="button" busy={busy} onClick={() => void run(async () => { await api.analyse(problem.id); close(); await changed() })}>Cari lagi di versi terbaru</Button>
          <Button type="button" kind="quiet" onClick={close}>Nanti saja</Button>
        </div>
      </div>
    </Dialog>
  )
}

function Approved({ proposal, problem, heading, changed, refresh }: Props) {
  const { busy, error, run } = useAction()
  const project = useData("project/" + problem.project.id, signal => api.project(problem.project.id, signal))
  const sample = project.data?.repo?.kind === "sample"
  const file = proposal.id + ".patch"
  const download = () => run(async () => {
    const url = URL.createObjectURL(await api.patchFile(proposal.id))
    const anchor = document.createElement("a")
    anchor.href = url
    anchor.download = file
    anchor.click()
    window.setTimeout(() => URL.revokeObjectURL(url), 10_000)
  })
  return (
    <section aria-labelledby="langkah" className="step">
      <h2 id="langkah" ref={heading} tabIndex={-1}>Disetujui, belum dirilis</h2>
      <p>{proposal.decided && <>Disetujui {proposal.decided.by}, {moment(proposal.decided.at)}. </>}Usulan ini <strong>belum diuji</strong>.{!sample && " Pasang di salinan kode, uji, lalu rilis seperti biasa."}</p>
      <ol className="handover">
        <li><h3>Unduh patch</h3>
          <Button type="button" busy={busy} icon={<DownloadSimpleIcon aria-hidden="true" />} onClick={() => void download()}>Unduh patch</Button>
          <ErrorText>{error}</ErrorText>
        </li>
        {!sample && <li><h3>Terapkan di repository</h3>
          <p>Pindahkan berkasnya ke folder utama repository, di cabang <code>{proposal.branch}</code>, lalu jalankan:</p>
          <Snippet label="Perintah untuk menerapkan patch" code={"git apply " + file} />
        </li>}
        <li><h3>{sample ? "Tandai sudah dirilis" : "Uji dan rilis"}</h3>
          <p>{sample ? "Toko latihan memakai perbaikannya begitu masalah ini ditandai sudah dirilis. Tidak ada yang perlu kamu pasang."
            : "Setelah versi baru terpasang di situs, tandai di sini."} Pertanyaan "Sudah bisa?" lalu tampil di halaman laporan pelapor.</p>
          <Release problem={problem} heading={heading} changed={changed} refresh={refresh} />
        </li>
      </ol>
      <div className="alternative">
        <p>Perbaikannya tidak lolos uji? Kembalikan supaya penyebabnya bisa dicari lagi.</p>
        <Move problem={problem} changed={changed} to="reopen" label="Kembalikan ke daftar">
          Usulan yang sudah disetujui tidak berlaku lagi, dan tiketnya kembali ke Perlu perbaikan. Alasanmu dibaca tim dan dipakai Tara saat mencari lagi.
        </Move>
      </div>
    </section>
  )
}
