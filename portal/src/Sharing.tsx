import { useEffect, useRef, useState } from "react"
import { CheckIcon, LinkSimpleIcon, UsersIcon } from "@phosphor-icons/react"
import { api, explain, RequestError, useRead, type Session, type Ticket } from "./api"
import { Dialog, ErrorText, Loading } from "./shared"
import { Tara } from "./Tara"

type Invitation = { code: string; expires_in: number }

export function Invite({ csrf, close }: { csrf: string; close: () => void }) {
  const [invitation, setInvitation] = useState<Invitation>()
  const [busy, setBusy] = useState(false)
  const [note, setNote] = useState("")
  const [error, setError] = useState("")
  const [copied, setCopied] = useState(false)
  const field = useRef<HTMLInputElement>(null)
  const prefix = location.origin + "/tara/#gabung/"

  useEffect(() => {
    if (!invitation) return
    const expires = window.setTimeout(() => {
      setInvitation(undefined)
      setCopied(false)
      setNote("Tautan sudah kedaluwarsa. Buat tautan baru untuk mengundang rekanmu.")
    }, invitation.expires_in * 1000)
    return () => window.clearTimeout(expires)
  }, [invitation])

  async function copy() {
    if (busy) return
    setBusy(true)
    setError("")
    setNote("")
    try {
      const value = invitation ?? await api<Invitation>("invites", csrf, {})
      setInvitation(value)
      try {
        await navigator.clipboard.writeText(prefix + value.code)
        setCopied(true)
        setNote("Tautan disalin. Kirimkan langsung ke rekanmu.")
      } catch {
        setCopied(false)
        setNote("Salin tautan di bawah ini, lalu kirimkan langsung ke rekanmu.")
        requestAnimationFrame(() => field.current?.select())
      }
    } catch (error) {
      setError(explain(error))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Dialog title="Undang rekan" close={close}>
      <div className="invite">
        <p>Rekanmu bisa memakai aplikasi yang sama. Tiket tiap orang tetap pribadi.</p>
        <p>Tautan berlaku 15 menit dan hanya bisa dipakai sekali.</p>
        <ErrorText text={error} />
        {note && <p role="status">{note}</p>}
        {invitation && (
          <label>Tautan undangan
            <input ref={field} data-testid="invite-link" readOnly value={prefix + invitation.code}
              onFocus={e => e.currentTarget.select()} />
          </label>
        )}
        <button className="button" onClick={copy} disabled={busy} data-testid="invite-copy">
          {copied ? <CheckIcon /> : <LinkSimpleIcon />}
          {busy ? "Menyiapkan…" : copied ? "Salin lagi" : "Salin tautan"}
        </button>
      </div>
    </Dialog>
  )
}

export function Join({ code, csrf, done }: { code: string; csrf: string; done: (session?: Session) => void }) {
  const { data, error, refresh } = useRead<Ticket[]>("tickets")
  const [joining, setJoining] = useState(false)
  const [failure, setFailure] = useState("")
  const [invalid, setInvalid] = useState(!/^[\w-]{43}$/.test(code))
  const occupied = Boolean(data?.length)

  async function accept() {
    if (joining || invalid || occupied) return
    setJoining(true)
    setFailure("")
    try {
      const session = await api<Session>("join", csrf, { code })
      done(session)
    } catch (error) {
      if (error instanceof RequestError && [404, 409].includes(error.status)) setInvalid(true)
      setFailure(explain(error))
      setJoining(false)
    }
  }

  return (
    <main className="join">
      <Tara mood="idle" size={118} />
      <h1>Undangan ruang kerja Tara</h1>
      <ErrorText text={error} retry={refresh} />
      {!data && !error && <Loading>Memeriksa ruang kerja…</Loading>}
      {occupied ? (
        <p role="status">Kamu sudah punya tiket di sini. Buka undangan di jendela privat agar tiketmu tetap bisa diakses.</p>
      ) : invalid || failure ? (
        <ErrorText text={failure || "Tautan undangan tidak valid."} />
      ) : data && (
        <p>Kamu dan rekanmu akan memakai aplikasi yang sama. Tiap orang hanya bisa melihat tiketnya sendiri.</p>
      )}
      <div>
        {data && !occupied && !invalid && (
          <button className="button" data-testid="join-accept" disabled={joining} onClick={accept}>
            <UsersIcon /> {joining ? "Menghubungkan…" : "Gabung ke ruang kerja"}
          </button>
        )}
        <button className="plain-link" disabled={joining} data-testid="join-cancel" onClick={() => done()}>
          Buka ruang kerja saya
        </button>
      </div>
    </main>
  )
}
