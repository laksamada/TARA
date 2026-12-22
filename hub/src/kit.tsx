import { useState, type FormEvent } from "react"
import { ArrowSquareOutIcon } from "@phosphor-icons/react"
import { api, type KitAction, type KitSite } from "./api"
import { put, useData } from "./data"
import { link } from "./route"
import { Button, ErrorText, Failed, Field, Loading, Notice, toast, useAction } from "./ui"

const STEPS = [
  <>Tambah situs Toko Melati lewat <a href={link("situs/baru")}>Tambah situs</a>. Pakai alamat toko di bawah.</>,
  <>Salin kode pemasangannya, tempel di kotak Toko Melati, lalu buka tokonya dan cek pemasangan di Tara.</>,
  <>Tempel kode yang sama di Salinan Toko Melati. Formulirnya harus menolak, karena alamat itu tidak terdaftar.</>,
  <>Klik Bayar di toko. Pesanan gagal. Kirim laporan dan simpan halaman statusnya.</>,
  <>Laporkan hal yang sama dari jendela lain. Kedua laporan harus masuk ke masalah yang sama.</>,
  <>Hubungkan folder <code>toko</code> cabang <code>main</code> di pengaturan kode, lalu nyalakan akses kode.</>,
  <>Buka masalahnya dan cari penyebab di kode. Kembalikan usulan pertama dengan alasan.</>,
  <>Cari lagi, klik Ubah kode di bawah, lalu setujui. Usulan itu harus dinyatakan kedaluwarsa.</>,
  <>Cari sekali lagi, setujui, dan unduh patchnya. Klik Pasang usulan, lalu tandai sudah dirilis.</>,
  <>Di halaman status, pilih Masih bermasalah. Masalahnya terbuka lagi. Tandai dirilis lagi, lalu pilih Ya, sudah.</>,
  <>Di Kantor Sejahtera, kirim cuti tanpa alasan dan laporkan. Tara menjawab dengan catatan situs. Isi alasannya dan kirim. Cuti tersimpan, tetapi buktinya gagal.</>,
  <>Matikan model, lalu kirim laporan baru tanpa error. Laporannya harus tetap tersimpan dan menunggu petugas.</>,
]

export function KitPage() {
  const state = useData("kit", api.kitState, true)
  const { busy, error, run } = useAction()
  const [doing, setDoing] = useState("")
  const act = (action: KitAction, done: string) => {
    setDoing(action)
    void run(async () => { put("kit", await api.kitAction(action)); toast(done) })
  }
  const down = state.data?.model === "down"
  return (
    <div className="page narrow">
      <header className="page-head"><h1>Panel uji</h1>
        <p>Halaman ini hanya ada di paket uji di komputermu. Semua situs dan jawaban model di sini adalah contoh.</p>
      </header>
      {state.loading && <Loading rows={3} />}
      {!state.data && state.error && <Failed error={state.error} retry={() => void state.refresh()} />}
      {state.data && <>
        <details className="kit-steps"><summary>12 langkah untuk mencoba semuanya</summary>
          <ol>{STEPS.map((step, index) => <li key={index}>{step}</li>)}</ol>
        </details>
        <ul className="kit-sites">{state.data.sites.map(site => <SiteBox key={site.id} site={site} />)}</ul>
        <section className="block kit-model">
          <div><h2>Model contoh {down ? "mati" : "menyala"}</h2>
            <p>{down ? "Laporan baru langsung diserahkan ke petugas, dan pencarian kode gagal dengan pesan yang jelas."
              : "Jawabannya sudah ditulis sebelumnya, jadi ini tidak menguji kepintaran model."}</p></div>
          {down ? <Button type="button" kind="plain" busy={busy && doing === "model_up"} onClick={() => act("model_up", "Model menyala")}>Nyalakan model</Button>
            : <Button type="button" kind="plain" busy={busy && doing === "model_down"} onClick={() => act("model_down", "Model mati")}>Matikan model</Button>}
          <ErrorText>{error}</ErrorText>
        </section>
      </>}
      <Notice><p>Akun dan kata sandi contoh ada di <code>var/kit/accounts.txt</code>. Catatan error tiap situs ada di <code>var/kit/logs</code>.</p></Notice>
    </div>
  )
}

function SiteBox({ site }: { site: KitSite }) {
  const { busy, error, run } = useAction()
  const [doing, setDoing] = useState("")
  const [draft, setDraft] = useState<string | null>(null)
  const act = (action: KitAction, done: string, html?: string) => {
    setDoing(action)
    void run(async () => {
      put("kit", await api.kitAction(action, site.id, html))
      if (action === "snippet") setDraft(null)
      toast(done)
    })
  }
  const text = draft ?? site.snippet
  const save = (event: FormEvent) => { event.preventDefault(); act("snippet", text.trim() ? "Kode tersimpan. Muat ulang situsnya." : "Kode dilepas dari situs", text) }
  return (
    <li aria-labelledby={"situs-" + site.id}>
      <div className="kit-head">
        <div><h2 id={"situs-" + site.id}>{site.name}</h2><p>{site.note}</p></div>
        <a className="button plain" href={site.url} target="_blank" rel="noreferrer"><ArrowSquareOutIcon aria-hidden="true" />Buka {site.url.replace("http://", "")}</a>
      </div>
      {!site.running && <p className="field-error">Situs ini sedang tidak berjalan. Jalankan ulang paket uji.</p>}
      <form onSubmit={save} className="stack">
        <Field label={`Kode pemasangan di ${site.name}`} hint="Tempel tag script dari halaman Pasang di Tara. Kosongkan untuk melepasnya." error={doing === "snippet" ? error : null}>
          {props => <textarea {...props} className="mono" rows={3} spellCheck={false} autoCapitalize="none" value={text} onChange={event => setDraft(event.target.value)} />}
        </Field>
        <div className="actions"><Button type="submit" kind="plain" busy={busy && doing === "snippet"}>Simpan kode</Button></div>
      </form>
      {site.id !== "c" && <div className="kit-code">
        <p>Repository <code>{site.repo}</code>, versi <code>{site.commit}</code>. {site.approved ? <>Usulan <code>{site.approved}</code> sudah disetujui dan belum dipasang.</>
          : site.installed ? <>Usulan <code>{site.installed}</code> sudah terpasang.</> : "Belum ada usulan yang terpasang."}</p>
        <div className="actions">
          <Button type="button" kind={site.approved ? "main" : "plain"} busy={busy && doing === "release_fix"} onClick={() => act("release_fix", "Usulan terpasang. Tandai rilis di halaman masalahnya.")}>Pasang usulan</Button>
          <Button type="button" kind="quiet" busy={busy && doing === "change_code"} onClick={() => act("change_code", "Kode berubah")}>Ubah kode</Button>
        </div>
        <p className="hint">Ubah kode menambah satu komentar di <code>{site.file}</code>, seperti rekan yang bekerja di berkas yang sama.</p>
        {doing !== "snippet" && <ErrorText>{error}</ErrorText>}
      </div>}
    </li>
  )
}
