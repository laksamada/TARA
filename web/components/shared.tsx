"use client"

import { useEffect, useId, useRef } from "react"
import { motion, useReducedMotion } from "motion/react"
import {
  ArrowClockwiseIcon, CheckCircleIcon, ClockIcon, InfoIcon, QuestionIcon,
  UsersThreeIcon, WarningCircleIcon, XIcon,
} from "@phosphor-icons/react"
import { statusName } from "@/lib/labels"
import type { Status, User } from "@/lib/api"

export function Modal({ label, close, children, busy = false }: {
  label: string
  close: () => void
  children: React.ReactNode
  busy?: boolean
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const node = dialog.current!
    const previous = document.activeElement
    node.showModal()
    node.querySelector<HTMLElement>("[data-first]")?.focus()
    return () => {
      node.close()
      if (previous instanceof HTMLElement) previous.focus({ preventScroll: true })
    }
  }, [])
  return (
    <dialog
      ref={dialog}
      aria-label={label}
      onCancel={event => {
        event.preventDefault()
        if (!busy) close()
      }}
      onClick={event => {
        if (event.target === dialog.current && !busy) close()
      }}
    >
      <div className="modal-body">
        <button aria-label="Tutup" className="icon-button dismiss" onClick={close} disabled={busy}>
          <XIcon size={22} />
        </button>
        {children}
      </div>
    </dialog>
  )
}

export function Avatar({ user }: { user: User }) {
  const initials = user.name.split(" ").slice(0, 2).map(name => name[0]).join("")
  return <span aria-hidden className={"avatar " + user.role} data-initials={initials} />
}

export function ErrorMessage({ message, retry }: { message: string; retry?: () => void }) {
  return (
    <div className="error-message" role="alert">
      <WarningCircleIcon size={21} weight="fill" />
      <span>{message}</span>
      {retry && <button className="plain" type="button" onClick={retry}>Coba lagi</button>}
    </div>
  )
}

const statusIcons = {
  RECEIVED: ClockIcon, DIAGNOSING: InfoIcon, NEEDS_INFO: QuestionIcon, EXECUTING: ArrowClockwiseIcon,
  VERIFYING: ClockIcon, ESCALATED: UsersThreeIcon, CLOSED: CheckCircleIcon,
}

export function StatusBadge({ status, primary = false }: { status: Status; primary?: boolean }) {
  const Icon = statusIcons[status]
  return (
    <span className="status" data-status={status} data-testid={primary ? "ticket-status" : undefined}>
      <Icon size={17} weight="fill" />{statusName[status]}
    </span>
  )
}

const gestures = {
  RECEIVED: { rotate: [0, -4, 1, 0], y: [0, -4, 0, 0] },
  DIAGNOSING: { rotate: [0, 8, 6], y: [0, 2, 0] },
  NEEDS_INFO: { rotate: [0, -9, -7], y: [0, 3, 0] },
  EXECUTING: { rotate: [0, 4, -4, 0], y: [0, -3, 0, 0] },
  VERIFYING: { rotate: [0, -5, -3], y: [0, -2, 0] },
  ESCALATED: { rotate: [0, -4, 0], y: [0, 3, 0] },
  CLOSED: { rotate: [0, -5, 4, -2, 0], y: [0, -7, -3, -1, 0] },
}

const palm = "M913 548C925 510 943 480 965 483C982 484 993 499 988 516C1014 492 1053 526 1028 559C1055 548 1072 576 1054 599C1041 615 1010 634 992 643Q933 611 913 548Z"

export function Tara({ state, play = false }: { state?: Status; play?: boolean }) {
  const still = useReducedMotion()
  const id = useId().replaceAll(":", "")
  if (!state || still || !play) {
    return <img className="tara" width="1254" height="1254" src="/tara.png" alt="" fetchPriority="high" />
  }
  const wave = state === "CLOSED" ? [0, -15, 13, -14, 4, 0] : state === "VERIFYING" ? [0, -11, -7] : 0
  return (
    <motion.svg
      key={state} aria-hidden="true" className="tara" width="1254" height="1254" viewBox="0 0 1254 1254"
      initial={{ rotate: 0, y: 0 }} animate={gestures[state]} style={{ transformOrigin: "50% 80%" }}
      transition={{ duration: state === "CLOSED" ? 0.77 : 0.45, ease: "easeInOut" }}
    >
      <defs>
        <image id={id} href="/tara.png" width="1254" height="1254" />
        <clipPath id={id + "hand"}><path d={palm} /></clipPath>
      </defs>
      <use href={"#" + id} />
      {(state === "DIAGNOSING" || state === "NEEDS_INFO") && [[450, 454], [750, 421]].map(([x, y]) => (
        <g key={x}>
          <clipPath id={id + x}><ellipse cx={x} cy={y} rx={37} ry={52} /></clipPath>
          <ellipse cx={x} cy={y} rx={36} ry={51} fill="#6484f9" />
          <motion.g
            style={{ transformOrigin: x + "px " + y + "px", transformBox: "view-box" }}
            animate={{ scaleY: [1, 0.045, 1] }} transition={{ duration: 0.16, delay: 0.17 }}
          >
            <use href={"#" + id} clipPath={"url(#" + id + x + ")"} />
          </motion.g>
        </g>
      ))}
      {wave !== 0 && <>
        <path fill="#fa487d" d={palm} />
        <path fill="#8b42df" d="M992 643L1058 594L1062 576Q1041 611 955 615Z" clipPath={"url(#" + id + "hand)"} />
        <motion.g
          style={{ transformOrigin: "952px 597px", transformBox: "view-box" }}
          animate={{ rotate: wave }} transition={{ duration: state === "CLOSED" ? 0.75 : 0.4, ease: "easeInOut" }}
        >
          <use href={"#" + id} clipPath={"url(#" + id + "hand)"} />
        </motion.g>
      </>}
    </motion.svg>
  )
}
