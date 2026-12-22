import { useEffect, useState, type FormEvent, type ReactNode } from "react"
import { api, type Session } from "./api"
import { useData } from "./data"
import { go, link, useRoute } from "./route"
import { Brand } from "./shell"
import { Button, ErrorText, Field, Loading, Notice, useAction } from "./ui"
import { Tara } from "./Tara"
import { moment, ROLE, ROLE_CAN } from "./words"

const PASSWORD_HINT = "Minimal 10 karakter. Beberapa kata acak lebih mudah diingat."
type Enter = (session: Session) => void

function Door({ title, children }: { title: string; children: ReactNode }) {
  useEffect(() => { document.title = title + " | Tara" }, [title])
  return (
    <div className="door">
      <main id="isi" tabIndex={-1}>
        <p className="brand"><Brand /></p>
        <h1>{title}</h1>
        {children}
      </main>
      <aside aria-label="Tentang Tara">
        <Tara mood="wave" size={280} />
        <p className="lead">Semua laporan masalah, dari semua situsmu.</p>
        <p>Kamu tahu apa yang rusak, siapa yang menangani, dan kapan benar-benar beres.</p>
      </aside>
    </div>
  )
}

function useForm<T extends Record<string, string>>(start: T) {
  const [values, setValues] = useState(start)
  const bind = (name: keyof T & string) => ({
    name, value: values[name], required: true,
    onChange: (event: { target: { value: string } }) => setValues(old => ({ ...old, [name]: event.target.value })),
  })
  return { values, bind }
}

export function LoginPage({ signup, expired, enter }: { signup: boolean; expired: boolean; enter: Enter }) {
  const route = useRoute()
  const invite = route.query.get("undangan")
  const { values, bind } = useForm({ email: "", password: "" })
  const { busy, error, run } = useAction()
  const submit = (event: FormEvent) => {
    event.preventDefault()
    void run(async () => {
      const session = await api.login({ email: values.email.trim(), password: values.password })
      if (invite) go(link("undangan/" + encodeURIComponent(invite)), true)
      else if (route.path[0] === "masuk") go("#/", true)
      enter(session)
    })
  }
  return (
    <Door title="Masuk ke Tara">
      {expired && <Notice tone="wait"><p>Sesimu sudah berakhir. Masuk lagi untuk melanjutkan. Tulisan yang belum terkirim masih ada.</p></Notice>}
      <form onSubmit={submit} className="stack">
        <Field label="Email">{props => <input {...props} {...bind("email")} type="email" autoComplete="username" autoFocus />}</Field>
        <Field label="Kata sandi">{props => <input {...props} {...bind("password")} type="password" autoComplete="current-password" />}</Field>
        <ErrorText>{error}</ErrorText>
        <Button type="submit" busy={busy}>Masuk</Button>
      </form>
      <p className="aside-text">
        {signup
          ? <>Baru pertama memasang Tara? <a href={link("daftar")}>Buat akun pemilik</a></>
          : "Belum punya akun? Minta tautan undangan ke pemilik organisasimu. Lupa kata sandi? Minta tautan dari pemilik. Kalau kamu pemilik satu-satunya, minta pengelola server membuatnya."}
      </p>
    </Door>
  )
}

export function SignupPage({ open, enter }: { open: boolean; enter: Enter }) {
  const { values, bind } = useForm({ org: "", name: "", email: "", password: "" })
  const { busy, error, run } = useAction()
  if (!open) {
    return (
      <Door title="Pendaftaran ditutup">
        <p>Tara di alamat ini hanya menerima anggota lewat undangan. Minta tautannya ke pemilik organisasimu.</p>
        <p><a className="button plain" href={link("masuk")}>Ke halaman masuk</a></p>
      </Door>
    )
  }
  const submit = (event: FormEvent) => {
    event.preventDefault()
    void run(async () => {
      const session = await api.signup({ ...values, email: values.email.trim(), name: values.name.trim(), org: values.org.trim() })
      go("#/", true)
      enter(session)
    })
  }
  return (
    <Door title="Buat akun pemilik">
      <form onSubmit={submit} className="stack">
        <Field label="Nama organisasi" hint="Nama usaha, tim, atau namamu sendiri.">
          {props => <input {...props} {...bind("org")} autoComplete="organization" maxLength={80} autoFocus />}
        </Field>
        <Field label="Namamu">{props => <input {...props} {...bind("name")} autoComplete="name" maxLength={80} />}</Field>
        <Field label="Email">{props => <input {...props} {...bind("email")} type="email" autoComplete="username" />}</Field>
        <Field label="Kata sandi" hint={PASSWORD_HINT}>
          {props => <input {...props} {...bind("password")} type="password" autoComplete="new-password" minLength={10} />}
        </Field>
        <ErrorText>{error}</ErrorText>
        <Button type="submit" busy={busy}>Buat akun</Button>
      </form>
      <p className="aside-text">Sudah punya akun? <a href={link("masuk")}>Masuk</a></p>
    </Door>
  )
}

export function InvitePage({ code, session, enter }: { code: string; session: Session | null; enter: Enter }) {
  const invite = useData("invite/" + code, signal => api.invite(code, signal))
  const { values, bind } = useForm({ name: "", email: "", password: "" })
  const { busy, error, run } = useAction()
  const accept = (event: FormEvent) => {
    event.preventDefault()
    void run(async () => {
      const next = await api.acceptInvite(code, session ? {} : { ...values, email: values.email.trim(), name: values.name.trim() })
      go("#/", true)
      enter(next)
    })
  }
  if (!invite.data) {
    return (
      <Door title={invite.error ? "Undangan tidak bisa dipakai" : "Membuka undangan"}>
        {invite.error
          ? <>
              <p>{invite.error.status === 0 ? invite.error.message : "Tautan ini sudah dipakai, sudah lewat 72 jam, atau dibatalkan. Minta tautan baru ke pemilik organisasi."}</p>
              <div className="actions">
                {invite.error.status === 0 && <Button type="button" onClick={() => void invite.refresh()}>Coba lagi</Button>}
                <a className="button plain" href={link("masuk")}>Ke halaman masuk</a>
              </div>
            </>
          : <Loading rows={3} />}
      </Door>
    )
  }
  const { org, role, expires_at } = invite.data
  return (
    <Door title={"Gabung ke " + org}>
      <p>Kamu diundang sebagai <strong>{ROLE[role]}</strong>. {ROLE_CAN[role]}.</p>
      <form onSubmit={accept} className="stack">
        {session
          ? <p>Undangan ini akan ditambahkan ke akun <strong>{session.user.email}</strong>.</p>
          : <>
              <Field label="Namamu">{props => <input {...props} {...bind("name")} autoComplete="name" maxLength={80} autoFocus />}</Field>
              <Field label="Email">{props => <input {...props} {...bind("email")} type="email" autoComplete="username" />}</Field>
              <Field label="Kata sandi" hint={PASSWORD_HINT}>
                {props => <input {...props} {...bind("password")} type="password" autoComplete="new-password" minLength={10} />}
              </Field>
            </>}
        <ErrorText>{error}</ErrorText>
        <Button type="submit" busy={busy}>Terima undangan</Button>
      </form>
      <p className="aside-text">
        {!session && <>Sudah punya akun Tara? <a href={link("masuk", { undangan: code })}>Masuk dulu</a>. </>}
        Berlaku sampai {moment(expires_at)}.
      </p>
    </Door>
  )
}

export function ResetPage({ code, enter }: { code: string; enter: Enter }) {
  const { values, bind } = useForm({ password: "", again: "" })
  const { busy, error, run } = useAction()
  const different = values.again !== "" && values.again !== values.password
  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (values.again !== values.password) return
    void run(async () => {
      const session = await api.reset(code, values.password)
      go("#/", true)
      enter(session)
    })
  }
  return (
    <Door title="Buat kata sandi baru">
      <p>Setelah disimpan, semua perangkat lain yang masih masuk dengan akunmu akan keluar.</p>
      <form onSubmit={submit} className="stack">
        <Field label="Kata sandi baru" hint={PASSWORD_HINT}>
          {props => <input {...props} {...bind("password")} type="password" autoComplete="new-password" minLength={10} autoFocus />}
        </Field>
        <Field label="Ulangi kata sandi baru" error={different ? "Kedua kata sandi belum sama." : null}>
          {props => <input {...props} {...bind("again")} type="password" autoComplete="new-password" />}
        </Field>
        <ErrorText>{error}</ErrorText>
        <Button type="submit" busy={busy}>Simpan dan masuk</Button>
      </form>
    </Door>
  )
}
