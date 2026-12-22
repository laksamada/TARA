import Image from "next/image"
import { useEffect, useState } from "react"
import { ArrowRightIcon, CaretRightIcon, CheckIcon, StorefrontIcon, TruckIcon } from "@phosphor-icons/react"
import { api, ApiError, date, explain, money, type Order, type Status } from "@/lib/api"
import { useShop } from "@/lib/shop"
import { Totals } from "./Basket"
import { Drawer, Empty, ErrorText, Trail } from "./Shared"
import Tara from "./Tara"

function statusText(order: Order, status: Status = order.status) {
  switch (status) {
    case "processing": return order.delivery === "regular" ? "Belum dikirim" : "Disiapkan"
    case "shipped": return "Dalam perjalanan"
    case "ready": return "Siap diambil"
    case "received": return "Diterima"
    case "cancelled": return "Dibatalkan"
  }
}

function OrderList({ orders }: { orders: Order[] }) {
  return (
    <ul className="order-list">
      {orders.map(order => (
        <li key={order.id}>
          <a href={"#pesanan/" + order.id} data-testid={"order-" + order.id}>
            <Image alt="" src={order.items[0].image} width={96} height={96} />
            <div>
              <strong>{order.id}</strong>
              <p>{order.items[0].name}{order.items.length > 1 ? " dan " + (order.items.length - 1) + " produk lain" : ""}</p>
              <p className="muted small">{date(order.created_at)}</p>
            </div>
            <div><strong>{statusText(order)}</strong><p>{money(order.total)}</p></div>
            <CaretRightIcon />
          </a>
        </li>
      ))}
    </ul>
  )
}

function OrderDetail({ order, onChanged }: { order: Order; onChanged: (data: Order) => void }) {
  const { open, state, refresh } = useShop()
  const [confirm, setConfirm] = useState<"cancel" | "receive" | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const pickup = order.delivery === "pickup"
  const canReceive = order.status === "shipped" || order.status === "ready"
  const cancel = confirm === "cancel"
  function close() {
    if (!busy) {
      setConfirm(null)
      setError("")
    }
  }
  async function commit() {
    if (!confirm || busy) return
    setBusy(true)
    setError("")
    try {
      const updated = await api<Order>("orders/" + order.id + "/" + confirm, state.csrf, {})
      onChanged(updated)
      setConfirm(null)
      refresh()
    } catch (error) {
      setError(explain(error))
      refresh()
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="basket-layout order-detail">
      <div>
        <p className="muted">{date(order.created_at)}</p>
        <div className="order-state">
          {pickup ? <StorefrontIcon /> : <TruckIcon />}
          <h2 aria-live="polite" data-testid="order-status">{statusText(order)}</h2>
        </div>
        <ol className="history" aria-label="Riwayat pesanan">
          {order.history.map((entry, index) => (
            <li key={index}>
              <CheckIcon weight="bold" />
              <div><strong>{entry.status === "processing" ? "Pesanan dibuat" : statusText(order, entry.status)}</strong>
                <p>{date(entry.at)}</p></div>
            </li>
          ))}
        </ol>
        <button className="order-help" onClick={() => open("help")} data-testid="order-help">
          <Tara size={52} mood="idle" />
          <span>Laporkan kendala di halaman ini</span><ArrowRightIcon />
        </button>
        <section className="delivery-info">
          <h2>{pickup ? "Ambil di studio" : "Alamat pengiriman"}</h2>
          <p><strong>{order.recipient}</strong> · {order.phone}</p>
          <p>{pickup ? "Sela Studio, Bandung" : order.address}</p>
        </section>
      </div>
      <aside className="summary">
        <h2>Rincian pesanan</h2>
        {order.items.map(item => (
          <a key={item.product_id} className="product-line" href={"#produk/" + item.product_id}>
            <Image src={item.image} alt="" width={72} height={72} />
            <div><strong>{item.name}</strong><p>{item.quantity} × {money(item.price)}</p></div>
            <CaretRightIcon />
          </a>
        ))}
        <Totals shipping={order.shipping} total={order.total} />
        {order.status === "processing" && <button className="link" data-testid="cancel" onClick={() => setConfirm("cancel")}>Batalkan pesanan</button>}
        {canReceive && <button className="button accent" data-testid="receive" onClick={() => setConfirm("receive")}>Pesanan diterima</button>}
      </aside>
      {confirm && (
        <Drawer onClose={close} title={cancel ? "Batalkan pesanan?" : "Pesanan sudah diterima?"} className="confirm">
          <p>{cancel ? "Pesanan " + order.id + " akan dibatalkan. Jika berubah pikiran, kamu perlu memesan ulang."
            : "Konfirmasi setelah semua barang dalam pesanan " + order.id + " kamu terima."}</p>
          <ErrorText message={error} />
          <button className="button" onClick={commit} disabled={busy} data-testid="confirm-action">
            {busy ? "Menyimpan…" : cancel ? "Ya, batalkan pesanan" : "Sudah saya terima"}
          </button>
          <button className="link" disabled={busy} onClick={close}>Kembali</button>
        </Drawer>
      )}
    </div>
  )
}

export function Orders() {
  const { route, revision, refresh } = useShop()
  const [orders, setOrders] = useState<Order[] | null>(null)
  const [error, setError] = useState("")
  const id = route.id
  const title = id ? "Pesanan " + id : "Pesanan saya"
  useEffect(() => {
    let stopped = false
    let timer: number
    async function load() {
      try {
        const result = id ? [await api<Order>("orders/" + id)] : await api<Order[]>("orders")
        if (stopped) return
        setOrders(result)
        setError("")
        if (!result.some(order => order.status !== "cancelled" && order.status !== "received")) return
      } catch (error) {
        if (stopped) return
        setError(explain(error))
        if (error instanceof ApiError && [401, 403, 404, 409].includes(error.status)) {
          setOrders(null)
          return
        }
      }
      timer = window.setTimeout(load, 15000)
    }
    load()
    return () => { stopped = true; window.clearTimeout(timer) }
  }, [id, revision])
  return (
    <section className="wrap content orders">
      <Trail parent={id ? ["#pesanan", "Pesanan saya"] : ["#akun", "Akun saya"]} current={id ?? title} />
      <h1>{title}</h1>
      <ErrorText message={error} retry={refresh} />
      {!orders ? !error && <p role="status">Memuat pesanan…</p>
        : id ? <OrderDetail order={orders[0]} onChanged={value => setOrders([value])} />
        : !orders.length ? <Empty title="Belum ada pesanan">Pesanan yang kamu buat akan muncul di sini.</Empty>
        : <OrderList orders={orders} />}
    </section>
  )
}
