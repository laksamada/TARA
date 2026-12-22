import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react"
import { TrashIcon } from "@phosphor-icons/react"
import { api, type Note, type Project, type ProjectChange, type ProjectSummary, type Role } from "./api"
import { peek, put, useData, type Loaded } from "./data"
import { LiveCheck, Snippets } from "./install"
import { toOrigin } from "./newsite"
import { go, link } from "./route"
import { CodeAccess } from "./site-code"
import { IDENTIFY } from "./snippets"
import { Button, can, Dialog, Empty, ErrorText, Failed, Field, Loading, Notice, Old, Snippet, Tag, toast, useAction, useAuth, When } from "./ui"
import { ago, dollars, host, number, siteState } from "./words"

export type SiteProps = { project: Project; update: (project: Project) => void; refresh: () => Promise<void>; owner: boolean; query: URLSearchParams }
type Section = { name: string; roles: Role[]; view: (props: SiteProps) => ReactNode }
const SECTIONS: Record<string, Section> = {
  umum: { name: "Umum", roles: ["owner", "developer", "it"], view: props => <General {...props} /> },
  pasang: { name: "Pemasangan", roles: ["owner", "developer", "it"], view: ({ project }) => <Setup project={project} /> },
  kode: { name: "Akses kode", roles: ["owner", "developer"], view: props => <CodeAccess {...props} /> },
  catatan: { name: "Catatan jawaban", roles: ["owner", "developer", "it"], view: ({ project }) => <Notes project={project} /> },
  identitas: { name: "Identitas pelapor", roles: ["owner"], view: props => <Identity {...props} /> },
  batas: { name: "Batas dan biaya", roles: ["owner"], view: props => <Limits {...props} /> },
  notifikasi: { name: "Notifikasi", roles: ["owner"], view: props => <Alerts {...props} /> },
  bahaya: { name: "Matikan atau hapus", roles: ["owner"], view: props => <Danger {...props} /> },
}

export function SitePage({ id, section, query, projects }: { id: string; section: string; query: URLSearchParams; projects: Loaded<ProjectSummary[]> }) {
  const { session } = useAuth()
  const project = useData("project/" + id, signal => api.project(id, signal))
  const nav = useRef<HTMLElement>(null)
  const { data } = project
  useEffect(() => { nav.current?.querySelector("[aria-current]")?.scrollIntoView({ block: "nearest", inline: "center" }) }, [section, Boolean(data)])
  if (!data) {
    return <div className="page"><h1 className="visually-hidden">Situs</h1>
      {project.error ? <Failed error={project.error} retry={() => void project.refresh()} /> : <Loading rows={6} label="Memuat situs" />}</div>
  }
  const current = SECTIONS[section]
  const state = siteState(data)
  const refresh = async () => { await Promise.all([project.refresh(), projects.refresh()]) }
  const update = (next: Project) => { put("project/" + id, next); void projects.refresh() }
  return (
    <div className="page site">
      <header className="page-head">
        <h1>{data.name} {data.sample && <Tag>Contoh</Tag>}</h1>
        <p className="site-sub"><span className={"site-state " + state.look}>{state.name}</span>{data.origins[0] && <span>{host(data.origins[0])}</span>}<a href={link("tiket", { situs: id })}>Buka tiketnya</a></p>
        {project.error && <Old error={project.error} />}
      </header>
      <div className="site-body">
        <nav ref={nav} aria-label="Pengaturan situs" className="subnav">
          {Object.entries(SECTIONS).filter(([, item]) => item.roles.includes(session.role)).map(([key, item]) => (
            <a key={key} href={link("situs/" + id + (key === "umum" ? "" : "/" + key))} aria-current={key === section ? "page" : undefined}>{item.name}</a>
          ))}
        </nav>
        <section className="site-section" aria-labelledby="bagian">
          {current && <h2 id="bagian">{current.name}</h2>}
          {!current ? <Empty title="Bagian ini tidak ada" />
            : current.roles.includes(session.role)
              ? <div key={section}>{current.view({ project: data, update, refresh, owner: can(session.role, "owner"), query })}</div>
              : <p>Peranmu tidak bisa membuka bagian ini. Minta bantuan pemilik organisasi.</p>}
        </section>
      </div>
    </div>
  )
}

function Setup({ project }: { project: Project }) {
  return (
    <>
      <div className="block"><h3>Status</h3><LiveCheck project={project} /></div>
      <div className="block"><h3>Kode pemasangan</h3>
        <Snippets project={project} />
        <p className="hint">Kunci situs <code>{project.site_key}</code> memang terlihat publik. Yang membatasi laporan adalah daftar alamat situs.</p>
      </div>
    </>
  )
}

function General({ project, update, refresh, owner }: SiteProps) {
  const team = useData(owner ? "team" : null, api.team)
  const [name, setName] = useState(project.name)
  const [contact, setContact] = useState(project.contact.id)
  const save = useAction()
  const capture = useAction()
  const changed = name.trim() !== project.name || contact !== project.contact.id
  const people = team.data?.members.filter(member => member.projects === null || member.projects.includes(project.id))
  return (
    <>
      {owner
        ? <form className="block stack" onSubmit={event => {
            event.preventDefault()
            void save.run(async () => {
              const change: ProjectChange = {}
              if (name.trim() !== project.name) change.name = name.trim()
              if (contact !== project.contact.id) change.contact_id = contact
              update(await api.changeProject(project.id, change))
              toast("Tersimpan")
            })
          }}>
            <Field label="Nama situs">{props => <input {...props} required maxLength={80} value={name} onChange={event => setName(event.target.value)} />}</Field>
            <Field label="Penanggung jawab" hint="Namanya disebut ke pelapor saat laporan menunggu diperiksa orang.">
              {props => <select {...props} value={contact} onChange={event => setContact(event.target.value)}>
                {!people?.some(member => member.id === project.contact.id) && <option value={project.contact.id}>{project.contact.name}</option>}
                {people?.map(member => <option key={member.id} value={member.id}>{member.name}</option>)}
              </select>}
            </Field>
            <ErrorText>{save.error}</ErrorText>
            <div className="actions"><Button type="submit" busy={save.busy} disabled={!changed}>Simpan perubahan</Button></div>
          </form>
        : <dl className="facts block"><div><dt>Penanggung jawab</dt><dd>{project.contact.name}</dd></div></dl>}
      <Origins project={project} owner={owner} refresh={refresh} />
      <div className="block">
        <h3>Halaman laporan cadangan</h3>
        <p>Bagikan alamat ini supaya orang tetap bisa melapor saat situsmu tidak bisa dibuka.</p>
        <Snippet label="Alamat halaman laporan" code={project.report_url} />
        <p><a href={project.report_url} target="_blank" rel="noreferrer noopener">Buka halaman laporan</a></p>
      </div>
      <div className="block">
        <h3>Catatan teknis dari browser</h3>
        <p>Tara bisa melampirkan paling banyak 5 pesan error dan 10 alamat permintaan yang gagal. Isi formulir, cookie, dan kata sandi tidak pernah diambil.</p>
        {owner
          ? <label className="switch"><input type="checkbox" role="switch" checked={project.capture_errors} disabled={capture.busy}
              onChange={event => { const next = event.target.checked; void capture.run(async () => { update(await api.changeProject(project.id, { capture_errors: next })); toast(next ? "Catatan teknis menyala" : "Catatan teknis dimatikan") }) }} />
              <span>Lampirkan catatan teknis</span></label>
          : <p>{project.capture_errors ? "Menyala." : "Dimatikan."}</p>}
        <ErrorText>{capture.error}</ErrorText>
      </div>
    </>
  )
}

function Origins({ project, owner, refresh }: { project: Project; owner: boolean; refresh: () => Promise<void> }) {
  const [text, setText] = useState("")
  const [wrong, setWrong] = useState(false)
  const { busy, error, run } = useAction()
  const input = useRef<HTMLInputElement>(null)
  const submit = (event: FormEvent) => {
    event.preventDefault()
    const origin = toOrigin(text)
    setWrong(!origin)
    if (origin) void run(async () => { await api.addOrigin(project.id, origin); setText(""); await refresh(); toast("Alamat ditambahkan") })
  }
  return (
    <div className="block">
      <h3>Alamat situs</h3>
      <p>Laporan hanya diterima dari alamat ini. Alamat dengan www dan tanpa www dihitung berbeda.</p>
      <ul className="lines">
        {project.origins.map(origin => (
          <li key={origin}><code>{origin}</code>
            {owner && project.origins.length > 1 && <button type="button" className="icon-button" aria-label={"Hapus alamat " + origin} aria-disabled={busy || undefined}
              onClick={() => void run(async () => { await api.removeOrigin(project.id, origin); await refresh(); toast("Alamat dihapus"); input.current?.focus() })}><TrashIcon aria-hidden="true" /></button>}
          </li>
        ))}
      </ul>
      {owner && (
        <form onSubmit={submit} className="inline-form">
          <Field label="Tambah alamat" error={wrong ? "Tulis alamat lengkap, misalnya www.tokoku.com." : null}>
            {props => <input {...props} ref={input} required inputMode="url" autoCapitalize="none" spellCheck={false} value={text} onChange={event => setText(event.target.value)} />}
          </Field>
          <Button type="submit" kind="plain" busy={busy}>Tambahkan</Button>
        </form>
      )}
      <ErrorText>{error}</ErrorText>
    </div>
  )
}

function Notes({ project }: { project: Project }) {
  const notes = useData("notes/" + project.id, signal => api.notes(project.id, signal))
  const [editing, setEditing] = useState<Note | "new" | null>(null)
  const [removing, setRemoving] = useState<Note | null>(null)
  const { busy, error, run, clear } = useAction()
  const count = notes.data?.length ?? 0
  return (
    <>
      <p>Tulis jawaban untuk pertanyaan yang sering muncul. Kalau sebuah laporan cocok, Tara mengirim catatan ini apa adanya ke pelapor.</p>
      {notes.loading && <Loading rows={3} label="Memuat catatan" />}
      {!notes.data && notes.error && <Failed error={notes.error} retry={() => void notes.refresh()} />}
      {notes.data && <>
        {count === 0 && <Empty title="Belum ada catatan">Mulai dari satu hal yang paling sering ditanyakan, misalnya cara mengganti alamat email.</Empty>}
        <ul className="notes">
          {notes.data.map(note => (
            <li key={note.id}>
              <h3>{note.title}</h3><p>{note.body}</p>
              <div className="actions"><span className="hint">Diubah <When at={note.updated_at}>{ago(note.updated_at)}</When></span>
                <Button type="button" kind="quiet" onClick={() => setEditing(note)}>Ubah<span className="visually-hidden"> {note.title}</span></Button>
                <Button type="button" kind="quiet" onClick={() => { clear(); setRemoving(note) }}>Hapus<span className="visually-hidden"> {note.title}</span></Button>
              </div>
            </li>
          ))}
        </ul>
        <div className="actions"><Button type="button" disabled={count >= 30} onClick={() => setEditing("new")}>Tulis catatan</Button><span className="hint">{count} dari 30</span></div>
      </>}
      {editing && <NoteForm project={project.id} note={editing === "new" ? null : editing} close={() => setEditing(null)} saved={notes.refresh} />}
      {removing && (
        <Dialog title="Hapus catatan ini?" onClose={() => setRemoving(null)}>
          <div className="stack">
            <p>"{removing.title}" tidak akan dipakai lagi. Pelapor yang sudah menerimanya tetap bisa membacanya.</p>
            <ErrorText>{error}</ErrorText>
            <div className="actions">
              <Button type="button" kind="danger" busy={busy} onClick={() => void run(async () => { await api.deleteNote(project.id, removing.id); setRemoving(null); await notes.refresh(); toast("Catatan dihapus") })}>Hapus catatan</Button>
              <Button type="button" kind="quiet" onClick={() => setRemoving(null)}>Batal</Button>
            </div>
          </div>
        </Dialog>
      )}
    </>
  )
}

function NoteForm({ project, note, close, saved }: { project: string; note: Note | null; close: () => void; saved: () => Promise<void> }) {
  const [title, setTitle] = useState(note?.title ?? "")
  const [body, setBody] = useState(note?.body ?? "")
  const { busy, error, run } = useAction()
  return (
    <Dialog title={note ? "Ubah catatan" : "Catatan baru"} onClose={close} wide>
      <form className="stack" onSubmit={event => {
        event.preventDefault()
        void run(async () => {
          if (note) await api.changeNote(project, note.id, title.trim(), body.trim())
          else await api.addNote(project, title.trim(), body.trim())
          close()
          await saved()
          toast("Catatan disimpan")
        })
      }}>
        <Field label="Pertanyaan atau judul" hint="Hanya tim yang melihat judul ini.">
          {props => <input {...props} required minLength={3} maxLength={120} value={title} onChange={event => setTitle(event.target.value)} />}
        </Field>
        <Field label="Jawaban untuk pelapor" hint={`${body.length} dari 800 huruf`}>
          {props => <textarea {...props} rows={6} required minLength={3} maxLength={800} value={body} onChange={event => setBody(event.target.value)} />}
        </Field>
        <ErrorText>{error}</ErrorText>
        <div className="actions"><Button type="submit" busy={busy}>Simpan catatan</Button><Button type="button" kind="quiet" onClick={close}>Batal</Button></div>
      </form>
    </Dialog>
  )
}

const identityNode = (key: string) => `import { createHmac } from "node:crypto"

// Jalankan di server, setelah pengguna masuk.
export function taraIdentity(user) {
  const now = Math.floor(Date.now() / 1000)
  const encode = data => Buffer.from(JSON.stringify(data)).toString("base64url")
  const body = encode({ alg: "HS256", typ: "JWT" }) + "." + encode({
    aud: "${key}", sub: String(user.id), name: user.name, iat: now, exp: now + 300,
  })
  const mark = createHmac("sha256", process.env.TARA_IDENTITY_SECRET).update(body).digest("base64url")
  return body + "." + mark
}`
const identityPython = (key: string) => `import base64, hashlib, hmac, json, os, time

def _b64(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()

# Jalankan di server, setelah pengguna masuk.
def tara_identity(user):
    now = int(time.time())
    parts = [{"alg": "HS256", "typ": "JWT"},
             {"aud": "${key}", "sub": str(user.id), "name": user.name, "iat": now, "exp": now + 300}]
    body = ".".join(_b64(json.dumps(part).encode()) for part in parts)
    secret = os.environ["TARA_IDENTITY_SECRET"].encode()
    return body + "." + _b64(hmac.new(secret, body.encode(), hashlib.sha256).digest())`

function Identity({ project, refresh }: SiteProps) {
  const { guarded } = useAuth()
  const [secret, setSecret] = useState<string | null>(null)
  const [asking, setAsking] = useState<"rotate" | "disable" | null>(null)
  const { busy, error, run } = useAction()
  const act = (action: "rotate" | "disable") => run(() => guarded(async () => {
    const result = await api.identity(project.id, action)
    setAsking(null)
    setSecret(result.secret)
    await refresh()
    if (action === "disable") toast("Identitas pelapor dimatikan")
  }))
  return (
    <>
      <p>Kalau situsmu punya halaman masuk, server situs bisa memberi tahu Tara siapa yang melapor. Pelapor lalu bisa melihat semua laporannya tanpa menyimpan tautan. Ini opsional.</p>
      <p><strong>Status: {project.identity_enabled ? "menyala" : "mati"}.</strong></p>
      {secret && (
        <Notice tone="wait" title="Simpan rahasia ini sekarang">
          <p>Rahasia hanya ditampilkan sekali. Simpan di pengaturan server situsmu sebagai <code>TARA_IDENTITY_SECRET</code>, jangan di kode browser.</p>
          <Snippet label="Rahasia identitas" code={secret} />
        </Notice>
      )}
      <div className="actions">
        {project.identity_enabled
          ? <><Button type="button" kind="plain" onClick={() => setAsking("rotate")}>Ganti rahasia</Button><Button type="button" kind="quiet" onClick={() => setAsking("disable")}>Matikan</Button></>
          : <Button type="button" busy={busy} onClick={() => void act("rotate")}>Nyalakan dan buat rahasia</Button>}
      </div>
      {!asking && <ErrorText>{error}</ErrorText>}
      <div className="block"><h3>Buat token di server situsmu</h3>
        <p>Token berlaku 5 menit dan paling lama 10 menit. Kirim lewat endpoint yang hanya bisa dibuka pengguna yang sudah masuk.</p>
        <Snippet label="Node.js" code={identityNode(project.site_key)} />
        <Snippet label="Python" code={identityPython(project.site_key)} />
      </div>
      <div className="block"><h3>Serahkan token di halaman</h3>
        <p>Tempel kode ini di semua halaman yang memakai Tara. Tara memanggil fungsi itu saat formulir dibuka dan sebelum laporan dikirim, jadi tokennya selalu baru.</p>
        <Snippet label="Di browser" code={IDENTIFY} />
        <ul className="plain-list">
          <li>Kembalikan <code>null</code> hanya kalau tidak ada yang masuk. Fungsi yang gagal atau belum selesai setelah 4 detik berarti "belum tahu", dan laporan tetap terkirim tanpa identitas.</li>
          <li>Kalau situsmu mengeluarkan pengguna tanpa memuat ulang halaman, panggil <code>Tara.logout()</code> saat itu. Laporan orang sebelumnya langsung hilang dari layar.</li>
          <li>Supaya laporan mencatat versi situs, panggil <code>{'Tara.setContext({ release: "2.4.1" })'}</code> setelah Tara siap, misalnya di dalam <code>connectTara</code>. Ini tidak memerlukan identitas.</li>
        </ul>
      </div>
      {asking && (
        <Dialog title={asking === "rotate" ? "Ganti rahasia identitas?" : "Matikan identitas pelapor?"} onClose={() => setAsking(null)}>
          <div className="stack">
            <p>{asking === "rotate" ? "Token yang dibuat dengan rahasia lama langsung ditolak. Siapkan server situsmu untuk memakai rahasia baru." : "Pelapor tetap bisa mengirim laporan, tetapi namanya tidak lagi dipastikan oleh situsmu."}</p>
            <ErrorText>{error}</ErrorText>
            <div className="actions"><Button type="button" busy={busy} onClick={() => void act(asking)}>{asking === "rotate" ? "Ganti rahasia" : "Matikan identitas"}</Button>
              <Button type="button" kind="quiet" onClick={() => setAsking(null)}>Batal</Button></div>
          </div>
        </Dialog>
      )}
    </>
  )
}

function Limits({ project, update }: SiteProps) {
  const { session } = useAuth()
  const [cap, setCap] = useState(String(project.ticket_cap))
  const [budget, setBudget] = useState(String(project.budget_usd))
  const { busy, error, run } = useAction()
  const changed = Number(cap) !== project.ticket_cap || Number(budget) !== project.budget_usd
  return (
    <form className="stack" onSubmit={event => {
      event.preventDefault()
      void run(async () => { update(await api.changeProject(project.id, { ticket_cap: Number(cap), budget_usd: Number(budget) })); toast("Batas disimpan") })
    }}>
      <p>Batas ini hanya berlaku untuk {project.name}. Situs lain tidak terpengaruh.</p>
      <Field label="Laporan per hari" hint="Setelah batas ini, pelapor diminta mencoba lagi besok.">
        {props => <input {...props} className="short" type="number" inputMode="numeric" required min={1} max={5000} step={1} value={cap} onChange={event => setCap(event.target.value)} />}
      </Field>
      <Field label="Biaya model per hari (US$)" hint={`Terpakai hari ini ${dollars(project.spent_today_usd)} dari ${dollars(project.budget_usd)}. Setelah batas ini, laporan langsung ke petugas dan pencarian kode berhenti sampai besok (UTC).`}>
        {props => <input {...props} className="short" type="number" inputMode="decimal" required min={0} max={50} step={0.05} value={budget} onChange={event => setBudget(event.target.value)} />}
      </Field>
      {session.models.stopped && <Notice tone="wait"><p>Semua model sedang dihentikan oleh pengelola server, jadi tidak ada biaya baru.</p></Notice>}
      <ErrorText>{error}</ErrorText>
      <div className="actions"><Button type="submit" busy={busy} disabled={!changed}>Simpan batas</Button></div>
    </form>
  )
}

function Alerts({ project, refresh }: SiteProps) {
  const [url, setUrl] = useState("")
  const save = useAction()
  const test = useAction()
  return (
    <>
      <p>Tara bisa mengirim kabar singkat ke saluran Slack atau Discord saat ada laporan yang menunggu orang. Isi laporan tidak ikut dikirim.</p>
      {project.alert_host && (
        <div className="block">
          <p><strong>Terhubung ke {project.alert_host}.</strong></p>
          <div className="actions">
            <Button type="button" kind="plain" busy={test.busy} onClick={() => void test.run(async () => { await api.testAlert(project.id); toast("Pesan uji terkirim") })}>Kirim pesan uji</Button>
            <Button type="button" kind="quiet" busy={save.busy} onClick={() => void save.run(async () => { await api.alert(project.id, null); await refresh(); toast("Notifikasi dimatikan") })}>Matikan notifikasi</Button>
          </div>
          <ErrorText>{test.error}</ErrorText>
        </div>
      )}
      <form className="stack" onSubmit={event => {
        event.preventDefault()
        void save.run(async () => { await api.alert(project.id, url.trim()); setUrl(""); await refresh(); toast("Webhook disimpan") })
      }}>
        <Field label={project.alert_host ? "Ganti webhook" : "Alamat webhook"} hint="Diawali https://hooks.slack.com/services/ atau https://discord.com/api/webhooks/. Alamat lengkapnya tidak akan ditampilkan lagi.">
          {props => <input {...props} type="url" required autoComplete="off" spellCheck={false} value={url} onChange={event => setUrl(event.target.value)} />}
        </Field>
        <ErrorText>{save.error}</ErrorText>
        <div className="actions"><Button type="submit" busy={save.busy}>Simpan webhook</Button></div>
      </form>
    </>
  )
}

function Danger({ project, update }: SiteProps) {
  const { guarded } = useAuth()
  const [asking, setAsking] = useState<"rotate" | "disable" | "delete" | null>(null)
  const [typed, setTyped] = useState("")
  const { busy, error, run, clear } = useAction()
  const off = project.status === "disabled"
  const key = (action: "rotate" | "disable" | "enable") => run(() => guarded(async () => {
    update(await api.siteKey(project.id, action))
    setAsking(null)
    toast(action === "rotate" ? "Kunci baru dibuat. Pasang ulang kodenya." : action === "disable" ? "Laporan dimatikan" : "Laporan menyala lagi")
    if (action === "rotate") go(link("situs/" + project.id + "/pasang"))
  }))
  const ask = (what: typeof asking) => { clear(); setTyped(""); setAsking(what) }
  return (
    <>
      <div className="block risk"><h3>{off ? "Terima laporan lagi" : "Berhenti menerima laporan"}</h3>
        <p>{off ? "Formulir laporan bisa dipakai lagi tanpa mengubah kode." : "Tombolnya tetap terlihat, tetapi formulirnya tidak menerima laporan dan halaman laporan ditutup. Tiket lama tetap ada."}</p>
        <Button type="button" kind="plain" busy={busy && !asking} onClick={() => { if (off) void key("enable"); else ask("disable") }}>{off ? "Nyalakan laporan" : "Matikan laporan"}</Button>
        {!asking && <ErrorText>{error}</ErrorText>}
      </div>
      <div className="block risk"><h3>Ganti kunci situs</h3>
        <p>Pakai kalau kode Tara dipasang di tempat yang tidak seharusnya. Kode lama langsung berhenti bekerja sampai kamu memasang yang baru.</p>
        <Button type="button" kind="plain" onClick={() => ask("rotate")}>Ganti kunci</Button>
      </div>
      <div className="block risk"><h3>Hapus situs</h3>
        <p>Menghapus semua tiket, masalah, usulan, dan catatan {project.name}. Tidak bisa dikembalikan.</p>
        <Button type="button" kind="danger" onClick={() => ask("delete")}>Hapus situs ini</Button>
      </div>
      {asking && (
        <Dialog title={{ rotate: "Ganti kunci situs?", disable: "Matikan laporan?", delete: "Hapus " + project.name + "?" }[asking]} onClose={() => setAsking(null)}>
          <form className="stack" onSubmit={event => {
            event.preventDefault()
            if (asking !== "delete") { void key(asking); return }
            void run(() => guarded(async () => { await api.deleteProject(project.id, typed)
              put("projects", peek<ProjectSummary[]>("projects")?.filter(other => other.id !== project.id))
              toast("Situs dihapus"); go("#/", true) }))
          }}>
            {asking === "delete" && <>
              <p>{project.open > 0 ? `${number(project.open)} tiket masih terbuka. ` : ""}Semua data situs ini dihapus permanen, dan pelapor tidak bisa membuka laporannya lagi.</p>
              <Field label={<>Ketik <strong>{project.name}</strong> untuk melanjutkan</>}>{props => <input {...props} required autoComplete="off" value={typed} onChange={event => setTyped(event.target.value)} />}</Field>
            </>}
            {asking === "rotate" && <p>Kode yang sekarang terpasang langsung berhenti bekerja. Siapkan waktu untuk memasang kode baru.</p>}
            {asking === "disable" && <p>Pengunjung tidak bisa mengirim laporan sampai kamu menyalakannya lagi.</p>}
            <ErrorText>{error}</ErrorText>
            <div className="actions">
              <Button type="submit" kind={asking === "delete" ? "danger" : "main"} busy={busy} disabled={asking === "delete" && typed !== project.name}>
                {{ rotate: "Ganti kunci", disable: "Matikan laporan", delete: "Hapus permanen" }[asking]}
              </Button>
              <Button type="button" kind="quiet" onClick={() => setAsking(null)}>Batal</Button>
            </div>
          </form>
        </Dialog>
      )}
    </>
  )
}
