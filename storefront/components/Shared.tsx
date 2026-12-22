import { useLayoutEffect, useRef, type ReactNode } from "react"
import { ArrowRightIcon, CaretRightIcon, MinusIcon, PlusIcon, XIcon } from "@phosphor-icons/react"
import { motion, useReducedMotion } from "motion/react"
import { useShop } from "@/lib/shop"

export function Wordmark() {
  return (
    <svg className="wordmark" aria-hidden="true" viewBox="0 0 111 42" fill="currentColor">
      <path d="M27 19h-8c-.4-2.1-2.7-3.2-5.9-3.2-2.6 0-4.6 1-4.6 2.8 0 5.1 19.4.7 19.4 12.9C27.9 38.1 21.6 41 14 41 6.4 41 .7 37.7 0 31h8.3c.6 2.2 2.6 3.6 6 3.6 3.4 0 5.2-1.2 5.2-3 0-5.1-19.2-.8-19.2-12.7C.3 12.6 6.5 9.4 13.6 9.4c6.7 0 12.7 3 13.4 9.6Z"/>
      <path fillRule="evenodd" d="M60.6 27.9H37.2c.9 4.2 3.9 6.4 8 6.4 3.2 0 5.5-1.1 6.8-3.2h8C58.3 37.4 52 41 45 41c-9.7 0-16.1-6.8-16.1-15.8 0-8.8 6.8-15.8 16-15.8 9.9 0 16.9 7.6 15.7 18.5Zm-23.3-5.7h15.1c-1-4-3.9-6.1-7.5-6.1-4 0-6.6 2.1-7.6 6.1Z"/>
      <path d="M63 2h8.3v38.2H63z"/>
      <path fillRule="evenodd" d="M98.5 10.2h8.3v30h-8.3V37c-2.3 2.8-5.8 4-9.6 4-8.5 0-15.3-6.7-15.3-15.8S80.4 9.4 88.9 9.4c3.8 0 7.3 1.2 9.6 4Zm-8.2 23.2a8.2 8.2 0 1 0 0-16.4 8.2 8.2 0 0 0 0 16.4Z"/>
    </svg>
  )
}

export function Drawer({ title, children, className = "", onClose }: {
  title: string; children: ReactNode; className?: string; onClose: () => void
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const reduced = useReducedMotion()
  useLayoutEffect(() => {
    const element = dialog.current!
    const opener = document.activeElement
    element.showModal()
    element.querySelector<HTMLElement>("[data-start]")?.focus()
    return () => {
      element.close()
      if (opener instanceof HTMLElement && opener.isConnected) opener.focus({ preventScroll: true })
    }
  }, [])
  return (
    <dialog ref={dialog} className={"drawer " + className} aria-label={title}
      onCancel={event => { event.preventDefault(); onClose() }}
      onClick={event => { if (event.target === event.currentTarget) onClose() }}>
      <motion.div className="drawer-content" initial={reduced ? false : { x: "100%" }}
        animate={{ x: 0 }} transition={{ duration: 0.25, ease: [0.22, 1, 0.36, 1] }}>
        <div className="drawer-heading">
          <h2>{title}</h2>
          <button className="icon-button" onClick={onClose} aria-label="Tutup"><XIcon size={23} /></button>
        </div>
        {children}
      </motion.div>
    </dialog>
  )
}

export function ErrorText({ message, retry }: { message: string; retry?: () => void }) {
  return message ? (
    <div className="error" role="alert">
      {message} {retry && <button className="link" onClick={retry}>Coba lagi</button>}
    </div>
  ) : null
}

export function Quantity({ value, max, name, onChange }: {
  value: number; max: number; name: string; onChange: (value: number) => void
}) {
  const { busy } = useShop()
  return (
    <div className="quantity" role="group" aria-label={"Jumlah " + name}>
      <button type="button" disabled={busy || value <= 1} aria-label={"Kurangi " + name} onClick={() => onChange(value - 1)}><MinusIcon /></button>
      <span aria-live="polite">{value}</span>
      <button type="button" disabled={busy || value >= max} aria-label={"Tambah " + name} onClick={() => onChange(value + 1)}><PlusIcon /></button>
    </div>
  )
}

export function Trail({ current, parent }: { current: string; parent?: [string, string] }) {
  return (
    <nav className="trail" aria-label="Lokasi halaman">
      <a href="#beranda">Beranda</a>
      {parent && <><CaretRightIcon /><a href={parent[0]}>{parent[1]}</a></>}
      <CaretRightIcon /><span aria-current="page">{current}</span>
    </nav>
  )
}

export function Empty({ title, children, href = "#koleksi", label = "Lihat koleksi" }: {
  title: string; children: ReactNode; href?: string; label?: string
}) {
  return (
    <div className="empty">
      <h2>{title}</h2>
      <p>{children}</p>
      <a href={href} className="button">{label} <ArrowRightIcon /></a>
    </div>
  )
}
