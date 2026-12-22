import { useLayoutEffect, useRef, type ReactNode } from "react"
import {
  ArrowUpRightIcon, ClipboardTextIcon, CheckCircleIcon, CircleDashedIcon, ClockIcon, CodeIcon,
  FileCsvIcon, FolderSimpleIcon, InfoIcon, MagnifyingGlassIcon, ShieldCheckIcon, UserCircleCheckIcon, XIcon,
} from "@phosphor-icons/react"
import type { ProjectId, Status } from "./api"

export const statuses = {
  queued: { label: "Menunggu", icon: ClockIcon, color: "quiet" },
  investigating: { label: "Sedang diperiksa", icon: MagnifyingGlassIcon, color: "blue" },
  verifying: { label: "Sedang diverifikasi", icon: CircleDashedIcon, color: "blue" },
  resolved: { label: "Terverifikasi", icon: ShieldCheckIcon, color: "green" },
  explained: { label: "Dijelaskan", icon: InfoIcon, color: "blue" },
  it: { label: "Perlu tim IT", icon: UserCircleCheckIcon, color: "amber" },
  developer: { label: "Perlu pengembang", icon: CodeIcon, color: "amber" },
  closed: { label: "Ditutup tim", icon: CheckCircleIcon, color: "quiet" },
}

export function StatusMark({ status }: { status: Status }) {
  const { label, icon: Icon, color } = statuses[status]
  return <span className={"status " + color}><Icon weight="bold" size={17} /> {label}</span>
}

export function ProjectIcon({ id }: { id?: ProjectId }) {
  const Icon = id === "forms" ? ClipboardTextIcon : id === "reports" ? FileCsvIcon : FolderSimpleIcon
  return <Icon />
}

export function ProjectLink({ id }: { id?: ProjectId }) {
  return id && id !== "other" ? (
    <a className="plain-link" href={"#app/" + id}>Buka aplikasi <ArrowUpRightIcon size={16} /></a>
  ) : null
}

const dateOptions = {
  timeZone: "Asia/Jakarta", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false,
} as const
const shortDate = new Intl.DateTimeFormat("id-ID", dateOptions)
const fullDate = new Intl.DateTimeFormat("id-ID", { ...dateOptions, year: "numeric", second: "2-digit" })
const clockTime = new Intl.DateTimeFormat("id-ID", {
  timeZone: "Asia/Jakarta", hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false,
})

export function Time({ at, format = "short" }: { at: string; format?: "short" | "full" | "clock" }) {
  const value = new Date(at)
  const full = fullDate.format(value) + "\u00a0WIB"
  return (
    <time dateTime={at} title={full}>
      {format === "clock" ? clockTime.format(value) : format === "full" ? full : shortDate.format(value)}
    </time>
  )
}

export function ErrorText({ text, retry }: { text: string; retry?: () => void }) {
  if (!text) return null
  return (
    <div className="error" role="alert">
      <span>{text}</span>
      {retry && <button type="button" onClick={retry}>Coba lagi</button>}
    </div>
  )
}

export function Loading({ children }: { children: ReactNode }) {
  return <p role="status" className="loading">{children}</p>
}

export function Dialog({ title, children, close }: { title: string; children: ReactNode; close: () => void }) {
  const ref = useRef<HTMLDialogElement>(null)
  useLayoutEffect(() => {
    const dialog = ref.current!
    const opener = document.activeElement
    dialog.showModal()
    return () => {
      dialog.close()
      if (opener instanceof HTMLElement && opener.isConnected) opener.focus({ preventScroll: true })
    }
  }, [])
  return (
    <dialog ref={ref} aria-label={title}
      onCancel={e => { e.preventDefault(); close() }}
      onClick={e => { if (e.target === e.currentTarget) close() }}>
      <div className="dialog-body">
        <div className="row">
          <h2>{title}</h2>
          <button className="icon-button" onClick={close} aria-label="Tutup"><XIcon /></button>
        </div>
        {children}
      </div>
    </dialog>
  )
}
