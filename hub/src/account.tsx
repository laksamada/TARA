import { useState, useSyncExternalStore } from "react"
import { DownloadSimpleIcon } from "@phosphor-icons/react"
import { api } from "./api"
import { forget } from "./data"
import { go } from "./route"
import { Button, ErrorText, Field, Segments, toast, useAction, useAuth } from "./ui"
import { ROLE } from "./words"

/* The browser offers installation once, often before this page is open. */
type Offer = Event & { prompt: () => Promise<void>; userChoice: Promise<{ outcome: string }> }
let offer: Offer | null = null
const listeners = new Set<() => void>()
const change = (next: Offer | null) => { offer = next; listeners.forEach(listener => listener()) }
export function watchInstall() {
  window.addEventListener("beforeinstallprompt", event => { event.preventDefault(); change(event as Offer) })
  window.addEventListener("appinstalled", () => change(null))
}

type Theme = "system" | "light" | "dark"
function readTheme(): Theme {
  const { theme } = document.documentElement.dataset
  return theme === "light" || theme === "dark" ? theme : "system"
}
function applyTheme(theme: Theme) {
  if (theme === "system") delete document.documentElement.dataset.theme
  else document.documentElement.dataset.theme = theme
  try {
    if (theme === "system") localStorage.removeItem("tara-theme")
    else localStorage.setItem("tara-theme", theme)
  } catch { /* The choice still holds until the page closes. */ }
}

export function AccountPage({ leave }: { leave: () => Promise<void> }) {
  const { session, setSession } = useAuth()
  const [theme, setTheme] = useState(readTheme)
  const [passwords, setPasswords] = useState({ current: "", next: "" })
  const install = useSyncExternalStore(callback => { listeners.add(callback); return () => { listeners.delete(callback) } }, () => offer)
  const password = useAction()
  const org = useAction()
  const out = useAction()
  return (
    <div className="page narrow account">
      <header className="page-head split">
        <div><h1>{session.user.name}</h1><p>{session.user.email}</p></div>
        <Button type="button" kind="plain" busy={out.busy} onClick={() => void out.run(async () => { await api.logout(); await leave() })}>Keluar</Button>
      </header>
      <ErrorText>{out.error}</ErrorText>

      <section className="block"><h2>Organisasi</h2>
        {session.orgs.length > 1
          ? <Field label="Organisasi yang dibuka" hint={"Peranmu di sini: " + ROLE[session.role] + "."}>
              {props => <select {...props} value={session.org.id} disabled={org.busy} onChange={event => { const id = event.target.value; void org.run(async () => {
                const next = await api.org(id)
                forget()
                go("#/")
                setSession(next)
              }) }}>{session.orgs.map(item => <option key={item.id} value={item.id}>{item.name} ({ROLE[item.role]})</option>)}</select>}
            </Field>
          : <p>{session.org.name}, sebagai {ROLE[session.role]}.</p>}
        <ErrorText>{org.error}</ErrorText>
      </section>

      <section className="block"><h2>Tampilan</h2>
        <Segments label="Tema" value={theme} onChange={value => { applyTheme(value); setTheme(value) }}
          options={[{ value: "system", label: "Ikuti perangkat" }, { value: "light", label: "Terang" }, { value: "dark", label: "Gelap" }]} />
      </section>

      <section className="block"><h2>Aplikasi</h2>
        {install
          ? <><p>Pasang Tara supaya terbuka di jendelanya sendiri, seperti aplikasi biasa. Tetap perlu internet.</p>
              <Button type="button" kind="plain" icon={<DownloadSimpleIcon aria-hidden="true" />} onClick={() => void install.prompt().then(() => install.userChoice).then(() => change(null))}>Pasang aplikasi</Button></>
          : <p>{matchMedia("(display-mode: standalone)").matches ? "Kamu sedang memakai Tara sebagai aplikasi." : "Tara bisa dipasang sebagai aplikasi dari menu browser. Di Chrome dan Edge, cari Pasang aplikasi atau Install."}</p>}
      </section>

      <section className="block"><h2>Ganti kata sandi</h2>
        <form className="stack" onSubmit={event => {
          event.preventDefault()
          void password.run(async () => { await api.password(passwords.current, passwords.next); setPasswords({ current: "", next: "" }); toast("Kata sandi diganti") })
        }}>
          <input type="text" className="visually-hidden" autoComplete="username" value={session.user.email} readOnly tabIndex={-1} aria-hidden="true" />
          <Field label="Kata sandi sekarang">{props => <input {...props} type="password" autoComplete="current-password" required value={passwords.current} onChange={event => setPasswords({ ...passwords, current: event.target.value })} />}</Field>
          <Field label="Kata sandi baru" hint="Minimal 10 karakter. Perangkat lain akan keluar dari akunmu.">{props => <input {...props} type="password" autoComplete="new-password" required minLength={10} value={passwords.next} onChange={event => setPasswords({ ...passwords, next: event.target.value })} />}</Field>
          <ErrorText>{password.error}</ErrorText>
          <div className="actions"><Button type="submit" busy={password.busy}>Ganti kata sandi</Button></div>
        </form>
      </section>
    </div>
  )
}
