import { useEffect, useState, type FormEvent } from "react"
import { GithubLogoIcon } from "@phosphor-icons/react"
import { api, type CodeAccess as Access } from "./api"
import { useData } from "./data"
import { go, link } from "./route"
import type { SiteProps } from "./site"
import { Button, Dialog, ErrorText, Field, Loading, Notice, Tag, toast, useAction, useAuth } from "./ui"
import { active, moment, processor, reader } from "./words"

const KIND = { github: "GitHub", local: "Folder di server ini", sample: "Repository contoh bawaan Tara" }

export function CodeAccess({ project, update, refresh, owner, query }: SiteProps) {
  const { session, guarded } = useAuth()
  const { repo } = project
  const [choice, setChoice] = useState<Access>(project.code_access)
  useEffect(() => setChoice(project.code_access), [project.code_access])
  const save = useAction()
  const { models } = session
  const cloudReady = active(models.cloud)
  const options: { value: Access; name: string; text: string; blocked: string | null }[] = [
    { value: "off", name: "Mati", text: "Tara tidak membaca kode. Tiket tetap berjalan, dan developer mencari penyebabnya sendiri.", blocked: null },
    { value: "local", name: "Lokal saja", text: "Dibaca model di komputer atau jaringanmu sendiri. Kode tidak dikirim ke perusahaan lain. Perlu model lokal yang sudah berjalan.",
      blocked: !repo ? "Hubungkan repository dulu." : !models.local ? "Server ini belum terhubung ke model lokal." : null },
    { value: "cloud", name: "Cloud tanpa penyimpanan",
      text: !cloudReady ? "Potongan kode dikirim ke model di luar servermu, dengan syarat tidak disimpan dan tidak dipakai melatih model."
        : models.cloud === "scripted" ? "Mode uji. Jawabannya sudah disiapkan di server ini, dan kode tidak dikirim ke mana pun."
          : `Yang membaca kode: ${processor(models.cloud)}. Syaratnya tidak disimpan dan tidak dipakai melatih model, tetapi mereka tetap pihak ketiga.`,
      blocked: !repo ? "Hubungkan repository dulu." : !cloudReady ? "Pengelola server belum mengaktifkan model cloud untuk kode." : null },
  ]
  const submit = (event: FormEvent) => {
    event.preventDefault()
    const apply = async () => {
      update(await api.changeProject(project.id, { code_access: choice }))
      toast(choice === "off" ? "Akses kode dimatikan" : "Akses kode menyala")
    }
    void save.run(() => (choice === "off" ? apply() : guarded(apply)))
  }
  return (
    <>
      <p>Kalau dinyalakan, developer bisa meminta Tara mencari baris penyebab masalah dan menyusun usulan perbaikan. Tidak ada yang berjalan sendiri.</p>
      {models.stopped && <Notice tone="wait"><p>Pengelola server sedang menghentikan semua model dan pembacaan kode. Pilihan di sini tetap tersimpan.</p></Notice>}

      <div className="block"><h3>Repository</h3>
        {repo
          ? <dl className="facts">
              <div><dt>Terhubung ke</dt><dd><code>{repo.name}</code> {repo.kind === "sample" && <Tag>Contoh</Tag>}</dd></div>
              <div><dt>Cabang</dt><dd><code>{repo.branch}</code></dd></div>
              <div><dt>Sumber</dt><dd>{KIND[repo.kind]}, sejak {moment(repo.connected_at)}</dd></div>
              <div><dt>Izin</dt><dd>Hanya membaca</dd></div>
            </dl>
          : <p>Belum ada repository yang terhubung.</p>}
        {owner && <Connect project={project.id} connected={Boolean(repo)} picking={query.has("pilih")} update={update} refresh={refresh} />}
      </div>

      <form className="block" onSubmit={submit}>
        <fieldset className="choices access" disabled={!owner}>
          <legend>Siapa yang boleh membaca kode</legend>
          {options.map(option => (
            <label key={option.value} data-blocked={option.blocked ? "" : undefined}>
              <input type="radio" name="akses" checked={choice === option.value} disabled={Boolean(option.blocked) && project.code_access !== option.value} onChange={() => setChoice(option.value)} />
              <span><strong>{option.name}{project.code_access === option.value && <Tag tone={option.value === "off" ? "plain" : "good"}>Sekarang</Tag>}</strong>
                <small>{option.text}</small>
                {option.blocked && <small className="why">Belum bisa dipilih. {option.blocked}</small>}
              </span>
            </label>
          ))}
        </fieldset>
        {choice === "cloud" && project.code_access !== "cloud" && models.cloud !== "scripted" && (
          <Notice tone="wait" title="Kode akan keluar dari servermu"><p>Setiap pencarian mengirim berkas yang relevan dari <code>{repo?.name}</code> dan paling banyak 500 nama berkas. Isi laporan, error yang tercatat, jejak error, petunjuk dari developer, dan alasan usulan sebelumnya dikembalikan ikut dikirim. Pastikan kamu berhak membagikannya.</p></Notice>
        )}
        {owner
          ? <><ErrorText>{save.error}</ErrorText>
              <div className="actions"><Button type="submit" busy={save.busy} disabled={choice === project.code_access}>{choice === "off" ? "Matikan akses kode" : "Simpan pilihan"}</Button></div></>
          : <p className="hint">Hanya pemilik yang bisa mengubah pilihan ini.</p>}
      </form>

      <div className="block"><h3>Siapa yang membaca laporan</h3>
        <p>{reader(models.triage)}</p>
        <p className="hint">Ini diatur pengelola server dan tidak berubah oleh pilihan akses kode di atas.</p>
      </div>
      <div className="block"><h3>Yang tidak pernah dibaca dari repository</h3>
        <ul className="plain-list">
          <li>Berkas <code>.env</code>, kunci, sertifikat, dan berkas kredensial</li>
          <li>Database, hasil dump, arsip, dan berkas biner</li>
          <li><code>node_modules</code>, hasil build, dan kode yang sudah diperkecil</li>
          <li>Berkas lain yang ternyata berisi kata sandi atau kunci. Namanya dicatat di hasil pencarian, isinya tidak</li>
        </ul>
      </div>
      <div className="block"><h3>Cara mematikan</h3>
        <p>Pilih Mati di atas. Pencarian yang sedang berjalan langsung dihentikan. Usulan yang sudah ada tetap tersimpan. Melepas repository juga mematikan akses kode.</p>
      </div>
    </>
  )
}

const viaGitHub = (connected: boolean) => connected ? "Ganti lewat GitHub" : "Hubungkan GitHub"

function Connect({ project, connected, picking, update, refresh }: {
  project: string; connected: boolean; picking: boolean; update: SiteProps["update"]; refresh: () => Promise<void>
}) {
  const { session, guarded } = useAuth()
  const [local, setLocal] = useState(false)
  const [leaving, setLeaving] = useState(false)
  const { busy, error, run } = useAction()
  if (picking) return <Pick project={project} connected={connected} update={update} />
  return (
    <>
      <div className="actions">
        <Button type="button" kind={connected ? "plain" : "main"} busy={busy && !leaving} disabled={!session.github.configured} icon={<GithubLogoIcon aria-hidden="true" />}
          onClick={() => void run(() => guarded(async () => { location.assign((await api.githubRepo(project)).url) }))}>{viaGitHub(connected)}</Button>
        <Button type="button" kind="plain" disabled={!session.local_repos} onClick={() => setLocal(true)}>Pakai folder di server</Button>
        {connected && <Button type="button" kind="quiet" onClick={() => setLeaving(true)}>Lepas repository</Button>}
      </div>
      {!session.github.configured && <p className="hint">GitHub belum disiapkan oleh pengelola server ini.</p>}
      {!session.local_repos && <p className="hint">Folder di server belum diizinkan. Pengelola server bisa mengisi <code>TARA_LOCAL_REPOS</code> dengan folder induknya.</p>}
      {!leaving && <ErrorText>{error}</ErrorText>}
      {local && <LocalFolder project={project} close={() => setLocal(false)} update={update} />}
      {leaving && (
        <Dialog title="Lepas repository?" onClose={() => setLeaving(false)}>
          <div className="stack">
            <p>Akses kode ikut dimatikan. Usulan yang masih menunggu tidak bisa disetujui lagi.</p>
            <ErrorText>{error}</ErrorText>
            <div className="actions">
              <Button type="button" busy={busy} onClick={() => void run(async () => { await api.removeRepo(project); await refresh(); setLeaving(false); toast("Repository dilepas") })}>Lepas repository</Button>
              <Button type="button" kind="quiet" onClick={() => setLeaving(false)}>Batal</Button>
            </div>
          </div>
        </Dialog>
      )}
    </>
  )
}

function LocalFolder({ project, close, update }: { project: string; close: () => void; update: SiteProps["update"] }) {
  const { guarded } = useAuth()
  const [path, setPath] = useState("")
  const [branch, setBranch] = useState("main")
  const { busy, error, run } = useAction()
  return (
    <Dialog title="Pakai folder di server" onClose={close}>
      <form className="stack" onSubmit={event => {
        event.preventDefault()
        void run(() => guarded(async () => { update(await api.localRepo(project, path.trim(), branch.trim())); close(); toast("Repository terhubung") }))
      }}>
        <p>Untuk repository Git yang ada di komputer tempat Tara berjalan. Pengelola server menentukan folder induk yang boleh dibaca.</p>
        <Field label="Folder" hint="Ditulis dari folder induk, misalnya toko/web.">{props => <input {...props} className="mono" required spellCheck={false} value={path} onChange={event => setPath(event.target.value)} />}</Field>
        <Field label="Cabang">{props => <input {...props} className="mono" required spellCheck={false} value={branch} onChange={event => setBranch(event.target.value)} />}</Field>
        <ErrorText>{error}</ErrorText>
        <div className="actions"><Button type="submit" busy={busy}>Hubungkan folder</Button><Button type="button" kind="quiet" onClick={close}>Batal</Button></div>
      </form>
    </Dialog>
  )
}

function Pick({ project, connected, update }: { project: string; connected: boolean; update: SiteProps["update"] }) {
  const { session, guarded } = useAuth()
  const choices = useData("choices/" + project, signal => api.repoChoices(project, signal))
  const [id, setId] = useState("")
  const [branch, setBranch] = useState("")
  const { busy, error, run } = useAction()
  const back = link("situs/" + project + "/kode")
  const { install_url } = session.github
  const missing = install_url && <p className="hint">Repository tidak ada di daftar? <a href={install_url} target="_blank" rel="noreferrer">Pasang atau atur aplikasinya di GitHub</a>. Setelah itu <a href={back}>kembali ke pengaturan kode</a> dan tekan {viaGitHub(connected)} lagi.</p>
  if (choices.loading) return <Loading rows={2} label="Memuat repository dari GitHub" />
  if (!choices.data?.repos.length) {
    return <Notice tone="wait"><p>{choices.error?.message ?? "Pemasangan GitHub ini belum memberi akses ke repository mana pun."}</p><p><a href={back}>Hubungkan ulang</a></p>{missing}</Notice>
  }
  return (
    <form className="stack" onSubmit={event => {
      event.preventDefault()
      void run(() => guarded(async () => { update(await api.selectRepo(project, Number(id), branch.trim())); go(back, true); toast("Repository terhubung") }))
    }}>
      <Field label="Repository situs ini">
        {props => <select {...props} required value={id} onChange={event => { setId(event.target.value); setBranch(choices.data!.repos.find(repo => String(repo.id) === event.target.value)?.branch ?? "") }}>
          <option value="">Pilih repository</option>
          {choices.data!.repos.map(repo => <option key={repo.id} value={repo.id}>{repo.name}</option>)}
        </select>}
      </Field>
      {missing}
      <Field label="Cabang yang terpasang di situs">{props => <input {...props} className="mono" required spellCheck={false} value={branch} onChange={event => setBranch(event.target.value)} />}</Field>
      <ErrorText>{error}</ErrorText>
      <div className="actions"><Button type="submit" busy={busy}>Hubungkan repository</Button><a className="button quiet" href={back}>Batal</a></div>
    </form>
  )
}
