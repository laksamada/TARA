"use client"

import { useState } from "react"
import {
  BriefcaseIcon, CaretDownIcon, ChartLineUpIcon, CheckIcon, DeviceMobileIcon, HeadsetIcon,
  PackageIcon, StorefrontIcon, TicketIcon, TrayIcon, UsersIcon,
} from "@phosphor-icons/react"
import { motion } from "motion/react"
import type { Item, Session, User } from "@/lib/api"
import { explain } from "@/lib/api"
import { siteName } from "@/lib/labels"
import { Avatar, ErrorMessage, Modal } from "./shared"

function appTab(items: Item[]) {
  if (items.length && items.every(item => item.kind === "export")) return { Icon: ChartLineUpIcon, label: "Kampanye" }
  if (items.length && items.every(item => item.kind === "order" || item.kind === "checkout")) return { Icon: PackageIcon, label: "Pesanan" }
  return { Icon: DeviceMobileIcon, label: "Aplikasi" }
}

export function Header({ session, page, selectUser, staff }: {
  session: Session
  page: string
  selectUser: (actor: string) => Promise<void>
  staff: boolean
}) {
  const [choosing, setChoosing] = useState(false)
  const [pending, setPending] = useState("")
  const [error, setError] = useState("")
  const { user, items, profiles } = session
  const isCustomer = user.role === "customer"
  const site = items[0]?.site
  const inApp = page === "app" && site
  const SiteIcon = site === "niaga" ? StorefrontIcon : BriefcaseIcon
  const nav = staff
    ? [{ href: "tiket", label: "Antrean tiket", Icon: TrayIcon }]
    : [
      { href: "app", ...appTab(items) },
      { href: "tiket", label: "Tiket saya", Icon: TicketIcon },
      { href: "lapor", label: "Pusat bantuan", Icon: HeadsetIcon },
    ]
  async function choose(profile: User) {
    if (user.id === profile.id) {
      setChoosing(false)
      return
    }
    setPending(profile.id)
    setError("")
    try {
      await selectUser(profile.id)
      setChoosing(false)
    } catch (error) {
      setError(explain(error))
    } finally {
      setPending("")
    }
  }
  return (
    <header className="topbar">
      <div className="wrap topbar-in">
        <a href={staff ? "#tiket" : "#app"} className="brand">
          {inApp ? <>
            <SiteIcon size={32} weight="fill" />{siteName(site)}
          </> : <>
            <img width="38" height="38" src="/tara.png" alt="" fetchPriority="high" />Tara
          </>}
        </a>
        <nav aria-label="Menu utama">
          {nav.map(({ href, label, Icon }) => (
            <a
              key={href} href={"#" + href} data-testid={"nav-" + (href === "lapor" ? "report" : href === "tiket" ? "tickets" : "app")}
              aria-current={page === href ? "page" : undefined}
            >
              <Icon weight={page === href ? "fill" : "regular"} size={19} />
              {label}
              {page === href && <motion.span className="active-nav" layoutId="active-nav" transition={{ duration: 0.2 }} />}
            </a>
          ))}
        </nav>
        <div className="profile-wrap">
          <span className="simulation">Simulasi</span>
          <button
            className="profile" aria-label={"Ganti profil, " + user.name + " " + user.department} aria-haspopup="dialog" title="Ganti profil"
            data-testid="profile-menu" onClick={() => { setChoosing(true); setError("") }}
          >
            <Avatar user={user} />
            <span className="description"><strong>{user.name}</strong>{" "}<span>{isCustomer ? "Pelanggan" : user.department}</span></span>
            <CaretDownIcon size={15} weight="bold" />
          </button>
        </div>
      </div>
      {choosing && (
        <Modal label="Ganti profil" busy={Boolean(pending)} close={() => setChoosing(false)}>
          <div className="picker-head">
            <h2>Ganti profil</h2>
            <p>Gunakan akun simulasi untuk mencoba sudut pandang lain di ruang demo ini.</p>
          </div>
          <div className="picker-body">
            {error && <ErrorMessage message={error} />}
            {[
              { title: "Tim IT dan pengembang", roles: ["it", "developer"] },
              { title: "Karyawan", roles: ["employee"] },
              { title: "Pelanggan", roles: ["customer"] },
            ].map(group => (
              <section key={group.title}>
                <h3>{group.title}</h3>
                {profiles.filter(profile => group.roles.includes(profile.role)).map(profile => (
                  <button
                    key={profile.id} className="profile-choice" data-testid={"profile-" + profile.id}
                    onClick={() => choose(profile)} disabled={Boolean(pending)} aria-pressed={user.id === profile.id}
                  >
                    <Avatar user={profile} />
                    <span className="description">
                      <strong>{profile.name}</strong>{" "}<span>{profile.department}</span>
                    </span>
                    {pending === profile.id && <span>Memuat…</span>}
                    {user.id === profile.id && <CheckIcon size={21} weight="bold" />}
                  </button>
                ))}
              </section>
            ))}
          </div>
        </Modal>
      )}
    </header>
  )
}

export function SessionInfo({ session }: { session: Session }) {
  return (
    <footer className="wrap session-info">
      <span><UsersIcon size={17} />Akun dan data simulasi</span>
      <span>{session.provider === "mock" ? "Mode uji" : "OpenRouter"} · {session.writes ? "Pemulihan aktif" : "Hanya baca"}</span>
    </footer>
  )
}
