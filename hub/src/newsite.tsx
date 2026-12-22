import { useState, type FormEvent } from "react"
import { CheckIcon } from "@phosphor-icons/react"
import { api, type ProjectSummary } from "./api"
import { put, useData, type Loaded } from "./data"
import { LiveCheck, Snippets } from "./install"
import { go, link } from "./route"
import { Button, ErrorText, Failed, Field, Loading, useAction } from "./ui"
import { host } from "./words"

const STEPS = ["Nama dan alamat", "Pasang kode", "Periksa"]

/** People type "tokoku.com/kontak". The server wants "https://tokoku.com". */
export function toOrigin(text: string) {
  const value = text.trim()
  if (!value) return null
  try {
    const local = /^(localhost|127\.0\.0\.1)(:|\/|$)/.test(value)
    const url = new URL(/^[a-z]+:\/\//i.test(value) ? value : (local ? "http://" : "https://") + value)
    const named = url.hostname.includes(".") || url.hostname === "localhost"
    return named && (url.protocol === "https:" || url.protocol === "http:") ? url.origin : null
  } catch { return null }
}

export function NewSite({ query, projects }: { query: URLSearchParams; projects: Loaded<ProjectSummary[]> }) {
  const id = query.get("id")
  const step = id ? (query.get("langkah") === "3" ? 3 : 2) : 1
  const project = useData(id ? "project/" + id : null, signal => api.project(id!, signal))
  return (
    <div className="page narrow">
      <header className="page-head"><h1>{project.data ? "Pasang di " + project.data.name : "Tambah situs"}</h1></header>
      <ol className="steps">
        {STEPS.map((name, index) => (
          <li key={name} className={index + 1 < step ? "done" : index + 1 === step ? "here" : ""} aria-current={index + 1 === step ? "step" : undefined}>
            <span className="stage-mark" aria-hidden="true">{index + 1 < step ? <CheckIcon weight="bold" /> : index + 1}</span>{name}
          </li>
        ))}
      </ol>
      {step === 1 && <Name created={() => void projects.refresh()} />}
      {id && !project.data && (project.error ? <Failed error={project.error} retry={() => void project.refresh()} /> : <Loading rows={4} />)}
      {project.data && step === 2 && (
        <section aria-labelledby="langkah-2" className="stack">
          <h2 id="langkah-2">Pasang satu kode ini</h2>
          <Snippets project={project.data} />
          <div className="actions wizard-foot">
            <a className="button main" href={link("situs/baru", { id, langkah: "3" })}>Sudah dipasang, periksa</a>
            <a className="button quiet" href={link("situs/" + project.data.id)}>Lanjutkan nanti</a>
          </div>
        </section>
      )}
      {project.data && step === 3 && (
        <section aria-labelledby="langkah-3" className="stack">
          <h2 id="langkah-3">Buka {project.data.origins[0] ? host(project.data.origins[0]) : "situsmu"}, Tara akan mengenalinya</h2>
          <LiveCheck project={project.data} watch />
          <div className="actions wizard-foot">
            <a className="button plain" href={link("tiket", { situs: project.data.id })}>Buka tiket situs ini</a>
            <a className="button quiet" href={link("situs/baru", { id, langkah: "2" })}>Lihat kodenya lagi</a>
          </div>
        </section>
      )}
    </div>
  )
}

function Name({ created }: { created: () => void }) {
  const [name, setName] = useState("")
  const [address, setAddress] = useState("")
  const [wrong, setWrong] = useState(false)
  const { busy, error, run } = useAction()
  const origin = toOrigin(address)
  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (!origin) { setWrong(true); return }
    void run(async () => {
      const project = await api.createProject(name.trim(), origin)
      put("project/" + project.id, project)
      created()
      go(link("situs/baru", { id: project.id, langkah: "2" }))
    })
  }
  return (
    <form onSubmit={submit} className="stack">
      <Field label="Nama situs" hint="Nama yang dikenali timmu.">
        {props => <input {...props} required maxLength={80} autoFocus value={name} onChange={event => setName(event.target.value)} />}
      </Field>
      <Field label="Alamat situs" error={wrong && !origin ? "Tulis alamat lengkap, misalnya tokoku.com." : null}
        hint={origin ? <>Laporan diterima dari <code>{origin}</code>. Alamat lain, termasuk www, bisa ditambahkan nanti.</> : "Misalnya tokoku.com. Tara hanya menerima laporan dari alamat yang terdaftar."}>
        {props => <input {...props} required inputMode="url" autoCapitalize="none" spellCheck={false} value={address}
          onChange={event => setAddress(event.target.value)} onBlur={() => setWrong(Boolean(address))} />}
      </Field>
      <ErrorText>{error}</ErrorText>
      <div className="actions"><Button type="submit" busy={busy}>Simpan dan lanjut</Button></div>
    </form>
  )
}
