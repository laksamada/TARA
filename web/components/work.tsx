"use client"

import { useState } from "react"
import {
  AddressBookIcon, ArrowClockwiseIcon, CalendarBlankIcon, CaretRightIcon, ChatsCircleIcon,
  CheckCircleIcon, ClockIcon, CreditCardIcon, DownloadSimpleIcon, FileCsvIcon,
  HouseLineIcon, PackageIcon, ReceiptIcon, SignInIcon, TruckIcon, WarningCircleIcon,
} from "@phosphor-icons/react"
import { download, explain, type Item, type Session, type Ticket, type User } from "@/lib/api"
import { Avatar, Tara } from "./shared"
import { Performance } from "./performance"
import { Report } from "./report"

const symbols = {
  export: FileCsvIcon, order: PackageIcon, directory: AddressBookIcon, login: SignInIcon,
  leave: CalendarBlankIcon, checkout: CreditCardIcon, expense: ReceiptIcon,
}

const money = new Intl.NumberFormat("id-ID", { currency: "IDR", style: "currency", maximumFractionDigits: 0 })

function Shipment({ value }: { value: string }) {
  const steps = [
    { name: value === "Sedang dikemas" ? value : "Belum dikirim", Icon: PackageIcon },
    { name: "Dalam perjalanan", Icon: TruckIcon },
    { name: "Sudah diterima", Icon: HouseLineIcon },
  ]
  const current = steps.findIndex(step => step.name === value)
  if (current < 0) return null
  return (
    <ol className="tracking" aria-label="Tahapan pengiriman">
      {steps.map(({ name, Icon }, index) => (
        <li key={name} data-past={index < current} aria-current={index === current ? "step" : undefined}>
          <span><Icon size={22} weight={index <= current ? "fill" : "regular"} /></span>
          {name}
        </li>
      ))}
    </ol>
  )
}

function PageContent({ item, user, refresh, pending }: {
  item: Item; user: User; refresh: () => void; pending: boolean
}) {
  const { purchase, leave, kind } = item
  const Icon = symbols[kind]
  const shipment = kind === "order" && item.subtitle.startsWith("Status")
  const profile = kind === "directory" || kind === "login"
  return (
    <section className="item-detail" data-state={item.status}>
      <div className="item-detail-head">
        <h2>{purchase && kind === "order" ? "Rincian pesanan" : item.subtitle}</h2>
        <button type="button" className="plain refresh" disabled={pending} onClick={refresh} data-testid="refresh-item">
          <ArrowClockwiseIcon size={17} weight="bold" />{pending ? "Memuat…" : "Muat ulang"}
        </button>
      </div>
      {purchase && <>
        <div className="purchase">
          <PackageIcon weight="duotone" size={39} />
          <div>
            <strong>{purchase.product}</strong>
            <p>{purchase.quantity} × {money.format(purchase.price)}</p>
          </div>
          <div className="subtotal"><span>Subtotal</span><strong>{money.format(purchase.price * purchase.quantity)}</strong></div>
        </div>
        <div className="logistics">
          <span><CalendarBlankIcon size={18} />{purchase.date}</span>
          <span><TruckIcon size={19} />{purchase.shipping}</span>
        </div>
      </>}
      {profile && <div className="account">
        <Avatar user={user} /><div><strong>{user.name}</strong><p>{user.department}</p></div>
      </div>}
      {leave && <dl className="leave-data">
        <div><dt>Karyawan</dt><dd>{user.name}</dd></div>
        <div><dt>Periode cuti</dt><dd>{leave.period}</dd></div>
        <div><dt>Durasi</dt><dd>{leave.duration}</dd></div>
      </dl>}
      <div className="page-value">
        {purchase && kind === "order" && <h3>{item.subtitle}</h3>}
        {leave && <h3>Konfirmasi pengajuan</h3>}
        {!purchase && !leave && !profile && <Icon size={43} weight="duotone" />}
        <strong data-testid="item-value">{item.value}</strong>
        <p>{item.detail}</p>
      </div>
      {shipment && <Shipment value={item.value} />}
    </section>
  )
}

function ExportStatus({ item, token, refresh }: { item: Item; token: string; refresh: () => void }) {
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState<{ ok: boolean; text: string }>()
  const Icon = item.downloadable ? CheckCircleIcon : item.status === "RUNNING" ? ClockIcon : WarningCircleIcon

  async function start() {
    setBusy(true)
    setResult(undefined)
    try {
      await download(token, item.ref)
      setResult({ ok: true, text: "Unduhan dimulai. Buka file di folder unduhan." })
    } catch (error) {
      setResult({ ok: false, text: explain(error) })
    } finally {
      setBusy(false)
      refresh()
    }
  }

  return (
    <div className="export-banner" data-state={item.status}>
      <Icon weight="fill" size={23} />
      <div>
        <strong data-testid="item-value">{item.value}</strong>
        <p role="status">{result?.text ?? item.detail}</p>
      </div>
      <button type="button" className="button secondary" data-testid="item-download" disabled={busy} onClick={start}>
        <DownloadSimpleIcon size={19} weight="bold" />
        {busy ? "Mengecek…" : result && !result.ok ? "Coba lagi" : "Unduh CSV"}
      </button>
    </div>
  )
}

function ItemList({ items, selected }: { items: Item[]; selected: Item }) {
  const allExports = items.every(item => item.kind === "export")
  const orders = items.every(item => item.kind === "order" || item.kind === "checkout")
  return (
    <section className="items-panel">
      <h2>{allExports ? "Daftar laporan" : orders ? "Daftar pesanan" : "Daftar halaman"}</h2>
      <ul>
        {items.map(item => {
          const Icon = symbols[item.kind]
          const active = item.ref === selected.ref
          return (
            <li key={item.ref}>
              <a
                href={"#app/" + encodeURIComponent(item.ref)}
                data-testid={"item-" + item.ref} aria-current={active ? "page" : undefined}
                className="item-line"
              >
                <Icon className="file-symbol" weight="duotone" size={26} />
                <div>
                  <strong>{item.kind === "export" ? item.subtitle : item.title}</strong>
                  <span>{item.kind === "export" ? item.title : item.subtitle}</span>
                </div>
                <span className="item-period">{item.period}</span>
                <span className="item-label" data-state={item.status}>{item.value}</span>
                <CaretRightIcon weight="bold" size={16} />
              </a>
            </li>
          )
        })}
      </ul>
    </section>
  )
}

export function Work({ session, tickets, selected, onSent, refresh, pending }: {
  session: Session
  tickets: Ticket[]
  selected?: Item
  onSent: (ticket: Ticket) => void
  refresh: () => void
  pending: boolean
}) {
  const [showReport, setShowReport] = useState(false)
  const { items, token } = session
  if (!selected) {
    return (
      <section className="blank">
        <h1>Halaman tidak tersedia</h1>
        <p>Profil ini tidak memiliki akses ke halaman yang diminta. Kamu tetap bisa mengirim laporan ke Tara.</p>
        <a href={items.length ? "#app" : "#lapor"} className="button">{items.length ? "Kembali ke aplikasi" : "Buka pusat bantuan"}</a>
      </section>
    )
  }
  const item = selected
  const isExport = item.kind === "export"
  const open = tickets.find(ticket => ticket.ref === item.ref && ticket.status !== "CLOSED")
  return (
    <>
      <div className="work-grid">
        <div className="work-heading">
          <h1>{item.title}</h1>
          {isExport && <p>{item.subtitle}<span aria-hidden>·</span>{item.period}</p>}
        </div>
        {isExport
          ? <ExportStatus key={item.ref + item.status} item={item} token={token} refresh={refresh} />
          : <PageContent item={item} user={session.user} refresh={refresh} pending={pending} />}
        <aside className="support">
          <Tara />
          <div className="support-content">
            <h2>Butuh bantuan?</h2>
            <p>Ceritakan kendalamu ke Tara. Detail halaman ini akan ikut terkirim.</p>
            <button className="button" data-testid="context-report" onClick={() => setShowReport(true)}>
              <ChatsCircleIcon weight="fill" size={21} />Laporkan masalah
            </button>
            {open && <a className="text-link" href={"#tiket/" + open.id}>Lihat tiket {open.id}</a>}
          </div>
        </aside>
        {isExport && item.performance?.length
          ? <Performance key={item.ref} days={item.performance} />
          : null}
      </div>
      {items.length > 1 && <ItemList items={items} selected={item} />}
      {showReport && <Report session={session} item={item} onClose={() => setShowReport(false)} onSent={onSent} />}
    </>
  )
}
