import {
  createContext, useCallback, useContext, useEffect, useId, useLayoutEffect, useRef, useState, useSyncExternalStore,
  type ComponentProps, type FormEvent, type ReactNode,
} from "react"
import { AnimatePresence } from "motion/react"
import * as m from "motion/react-m"
import { CheckIcon, CopyIcon, InfoIcon, WarningCircleIcon, XIcon } from "@phosphor-icons/react"
import { api, ApiError, type Role, type Session } from "./api"
import type { Tone } from "./words"
import { Tara } from "./Tara"
import type { TaraMood } from "../../storefront/lib/tara-art.mjs"

/* Session and recent password */

class Cancelled extends Error {}
type Auth = {
  session: Session
  setSession: (session: Session) => void
  fresh: () => boolean
  confirmed: (until: string) => void
  /** Runs work that needs a recent password, asking for it first or when the server insists. */
  guarded: <T>(work: () => Promise<T>) => Promise<T>
}
const AuthContext = createContext<Auth | null>(null)
export function useAuth() {
  const auth = useContext(AuthContext)
  if (!auth) throw new Error("No session")
  return auth
}
export const can = (role: Role, ...allowed: Role[]) => allowed.includes(role)

export function AuthProvider({ session, setSession, children }: {
  session: Session; setSession: (session: Session) => void; children: ReactNode
}) {
  const until = useRef(session.reauth_until)
  until.current = session.reauth_until
  const [question, setQuestion] = useState<{ answer: (ok: boolean) => void } | null>(null)
  const fresh = () => Boolean(until.current) && Date.parse(until.current!) > Date.now() + 5000
  const confirmed = (value: string) => {
    until.current = value
    setSession({ ...session, reauth_until: value })
  }
  const ask = async () => {
    const ok = await new Promise<boolean>(answer => setQuestion({ answer }))
    setQuestion(null)
    if (!ok) throw new Cancelled()
  }
  const guarded = async <T,>(work: () => Promise<T>) => {
    if (!fresh()) await ask()
    try {
      return await work()
    } catch (error) {
      if (!(error instanceof ApiError) || error.code !== "reauth") throw error
      await ask()
      return await work()
    }
  }
  return (
    <AuthContext value={{ session, setSession, fresh, confirmed, guarded }}>
      {children}
      {question && <PasswordDialog done={question.answer} confirmed={confirmed} />}
    </AuthContext>
  )
}

function PasswordDialog({ done, confirmed }: { done: (ok: boolean) => void; confirmed: (until: string) => void }) {
  const { busy, error, run } = useAction()
  const [password, setPassword] = useState("")
  const submit = async (event: FormEvent) => {
    event.preventDefault()
    if (await run(async () => confirmed((await api.reauth(password)).until))) done(true)
  }
  return (
    <Dialog title="Masukkan kata sandimu lagi" onClose={() => done(false)}>
      <form onSubmit={submit} className="stack">
        <p>Tindakan ini penting, jadi Tara perlu memastikan ini benar kamu. Setelah itu kamu tidak ditanya lagi selama 15 menit.</p>
        <Field label="Kata sandi" error={error}>
          {props => <input {...props} type="password" autoComplete="current-password" required
            value={password} onChange={event => setPassword(event.target.value)} />}
        </Field>
        <div className="actions">
          <Button type="submit" busy={busy}>Lanjutkan</Button>
          <Button type="button" kind="quiet" onClick={() => done(false)}>Batal</Button>
        </div>
      </form>
    </Dialog>
  )
}

/* Actions */

export function useAction() {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const running = useRef(false)
  const run = useCallback(async (work: () => Promise<unknown>) => {
    if (running.current) return false
    running.current = true
    setBusy(true)
    setError(null)
    try {
      await work()
      return true
    } catch (problem) {
      if (!(problem instanceof Cancelled)) {
        setError(problem instanceof ApiError ? problem.message : "Tindakan ini gagal. Muat ulang halaman, lalu coba lagi.")
      }
      return false
    } finally {
      running.current = false
      setBusy(false)
    }
  }, [])
  return { busy, error, run, clear: useCallback(() => setError(null), []) }
}

/* Controls */

export function Button({ kind = "main", busy, icon, children, className = "", ...rest }:
  ComponentProps<"button"> & { kind?: "main" | "plain" | "quiet" | "danger"; busy?: boolean; icon?: ReactNode }) {
  // aria-disabled keeps the focus on the button while its request runs.
  return (
    <button {...rest} className={`button ${kind} ${className}`} aria-disabled={busy || undefined}
      onClick={event => { if (busy) event.preventDefault(); else rest.onClick?.(event) }}>
      {busy ? <span className="spinner" aria-hidden="true" /> : icon}
      {children}
    </button>
  )
}

type FieldProps = { id: string; "aria-describedby"?: string; "aria-invalid"?: true }
export function Field({ label, hint, error, children }: {
  label: ReactNode; hint?: ReactNode; error?: string | null; children: (props: FieldProps) => ReactNode
}) {
  const id = useId()
  const about = [hint ? id + "-hint" : "", error ? id + "-error" : ""].filter(Boolean).join(" ")
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      {children({ id, "aria-describedby": about || undefined, "aria-invalid": error ? true : undefined })}
      {hint && <p className="hint" id={id + "-hint"}>{hint}</p>}
      {error && <p className="field-error" id={id + "-error"} role="alert"><WarningCircleIcon weight="fill" aria-hidden="true" /> {error}</p>}
    </div>
  )
}

export function Segments<T extends string>({ label, options, value, onChange }: {
  label: string; options: { value: T; label: string }[]; value: T; onChange: (value: T) => void
}) {
  const name = useId()
  return (
    <fieldset className="segments">
      <legend className="visually-hidden">{label}</legend>
      {options.map(option => (
        <label key={option.value}>
          <input type="radio" name={name} checked={value === option.value} onChange={() => onChange(option.value)} />
          <span>{option.label}</span>
        </label>
      ))}
    </fieldset>
  )
}

export function Copy({ text, label = "Salin", kind = "plain" }: { text: string; label?: string; kind?: "main" | "plain" | "quiet" }) {
  const [state, setState] = useState<"idle" | "done" | "failed">("idle")
  useEffect(() => {
    if (state === "idle") return
    const timer = window.setTimeout(() => setState("idle"), 2500)
    return () => window.clearTimeout(timer)
  }, [state])
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text)
      setState("done")
      toast("Tersalin")
    } catch {
      setState("failed")
      toast("Browser menolak menyalin. Pilih teksnya, lalu tekan Ctrl+C.")
    }
  }
  return (
    <Button type="button" kind={kind} onClick={copy} icon={state === "done" ? <CheckIcon aria-hidden="true" /> : <CopyIcon aria-hidden="true" />}>
      {label}
    </Button>
  )
}

export function Snippet({ code, label, copy = "Salin" }: { code: string; label: string; copy?: string }) {
  return (
    <figure className="snippet">
      <figcaption><span>{label}</span><Copy text={code} label={copy} kind="quiet" /></figcaption>
      <pre tabIndex={0} aria-label={label}><code>{code}</code></pre>
    </figure>
  )
}

/* Dialogs */

export function Dialog({ title, onClose, children, wide }: {
  title: string; onClose: () => void; children: ReactNode; wide?: boolean
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const heading = useId()
  useLayoutEffect(() => {
    const element = dialog.current!
    const opener = document.activeElement as HTMLElement | null
    if (!element.open) element.showModal()
    // React's autoFocus would run before the dialog opens, then the close button would take over.
    element.querySelector<HTMLElement>(".dialog-body :is(input:not(.visually-hidden), textarea, select)")?.focus()
    return () => {
      element.close()
      requestAnimationFrame(() => {
        if (document.activeElement && document.activeElement !== document.body) return
        const target = opener?.isConnected ? opener : document.getElementById("isi")
        target?.focus({ preventScroll: true })
      })
    }
  }, [])
  return (
    <dialog ref={dialog} aria-labelledby={heading} className={wide ? "wide" : undefined}
      onCancel={event => { if (event.target === event.currentTarget) { event.preventDefault(); onClose() } }}>
      <header>
        <h2 id={heading}>{title}</h2>
        <button type="button" className="icon-button" onClick={onClose} aria-label="Tutup"><XIcon aria-hidden="true" /></button>
      </header>
      <div className="dialog-body">{children}</div>
    </dialog>
  )
}

/* Short confirmations */

let notes: { id: number; text: string }[] = []
let serial = 0
const listeners = new Set<() => void>()
const change = (next: typeof notes) => { notes = next; listeners.forEach(listener => listener()) }
export function toast(text: string) {
  const id = ++serial
  change([...notes.filter(note => note.text !== text), { id, text }].slice(-3))
  window.setTimeout(() => change(notes.filter(note => note.id !== id)), 4500)
}
export function Toasts() {
  const items = useSyncExternalStore(callback => { listeners.add(callback); return () => { listeners.delete(callback) } }, () => notes)
  return (
    <div className="toasts" role="status">
      <AnimatePresence>
        {items.map(item => (
          <m.p key={item.id} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}
            transition={{ duration: .16 }}>{item.text}</m.p>
        ))}
      </AnimatePresence>
    </div>
  )
}

/* Status */

/** Four stops: reported, handled, released, confirmed. The label always says the same thing in words. */
export function Track({ done, tone }: { done: number | null; tone: Tone }) {
  return (
    <span className={`track ${tone}`} data-ended={done === null || undefined} aria-hidden="true">
      {done === null ? <i className="on" /> : [1, 2, 3, 4].map(stop => <i key={stop} className={stop <= done ? "on" : ""} />)}
    </span>
  )
}
export function Status({ state }: { state: { label: string; tone: Tone; done: number | null } }) {
  return <span className={`status ${state.tone}`}><Track done={state.done} tone={state.tone} />{state.label}</span>
}
const STOPS = ["Dilaporkan", "Ditangani", "Dirilis", "Dipastikan"]
export function Path({ state }: { state: { label: string; tone: Tone; done: number | null } }) {
  if (state.done === null) return null
  return (
    <ol className={`path ${state.tone}`}>
      {STOPS.map((stop, index) => {
        const passed = index < state.done!
        return (
          <li key={stop} className={passed ? "on" : ""} aria-current={index === state.done! - 1 ? "step" : undefined}>
            {stop}<span className="visually-hidden">{passed ? " (sudah)" : " (belum)"}</span>
          </li>
        )
      })}
    </ol>
  )
}

export function Tag({ children, tone = "plain" }: { children: ReactNode; tone?: Tone }) {
  return <span className={`tag ${tone}`}>{children}</span>
}

/* Messages and states */

export function Notice({ tone = "plain", title, children }: { tone?: Tone; title?: string; children?: ReactNode }) {
  return (
    <div className={`notice ${tone}`}>
      {tone === "bad" || tone === "wait" ? <WarningCircleIcon weight="fill" aria-hidden="true" /> : <InfoIcon weight="fill" aria-hidden="true" />}
      <div>{title && <strong>{title}</strong>}{children}</div>
    </div>
  )
}
export function ErrorText({ children }: { children: string | null | undefined }) {
  return <div role="alert">{children && <Notice tone="bad"><p>{children}</p></Notice>}</div>
}

export function Failed({ error, retry }: { error: ApiError; retry: () => void }) {
  const gone = error.status === 404
  return (
    <div className="empty">
      <h2>{gone ? "Tidak ditemukan" : "Belum bisa dibuka"}</h2>
      <p>{gone ? "Data ini sudah dihapus, atau kamu tidak punya akses ke situsnya." : error.message}</p>
      <div className="actions">
        {gone ? <a className="button plain" href="#/">Buka ringkasan</a> : <Button type="button" onClick={retry}>Coba lagi</Button>}
      </div>
    </div>
  )
}
/** Data stays on screen when a refresh fails, with a line that says it may be old. */
export function Old({ error }: { error: ApiError | undefined }) {
  return error ? <p className="old" role="status"><WarningCircleIcon aria-hidden="true" /> Gagal memperbarui. Yang tampil adalah data terakhir.</p> : null
}

export function Empty({ title, children, mood, action }: { title: string; children?: ReactNode; mood?: TaraMood; action?: ReactNode }) {
  return (
    <div className="empty">
      {mood && <Tara mood={mood} size={112} />}
      <h2>{title}</h2>
      {children && <p>{children}</p>}
      {action && <div className="actions">{action}</div>}
    </div>
  )
}

/** Appears only after a moment, so fast answers do not flash. */
export function Loading({ rows = 4, label = "Memuat" }: { rows?: number; label?: string }) {
  return (
    <div className="loading" role="status">
      <span className="visually-hidden">{label}</span>
      {Array.from({ length: rows }, (_, index) => <span key={index} aria-hidden="true" />)}
    </div>
  )
}

export function When({ at, children }: { at: string; children: string }) {
  return <time dateTime={at}>{children}</time>
}
export function useNow(running: boolean) {
  const [now, setNow] = useState(Date.now)
  useEffect(() => {
    if (!running) return
    setNow(Date.now())
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [running])
  return now
}
