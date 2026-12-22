import { useState, type FormEvent } from "react"
import Image from "next/image"
import { ArrowRightIcon, CheckIcon, StorefrontIcon, TrashIcon, TruckIcon } from "@phosphor-icons/react"
import { api, ApiError, explain, money, type Delivery, type Order, type Product } from "@/lib/api"
import { useBasket, useRequestId, useShop } from "@/lib/shop"
import { Empty, ErrorText, Quantity, Trail } from "./Shared"
import { Picks } from "./Catalog"

export function Totals({ total, shipping }: { total: number; shipping?: number }) {
  return (
    <dl className="totals">
      <div><dt>Subtotal</dt><dd>{money(total - (shipping ?? 0))}</dd></div>
      <div><dt>Ongkir</dt><dd>{shipping === undefined ? "Di langkah berikutnya" : shipping ? money(shipping) : "Gratis"}</dd></div>
      <div><dt>Total</dt><dd>{money(total)}</dd></div>
    </dl>
  )
}

function CartLine({ quantity, product }: { quantity: number; product: Product }) {
  const { busy, update } = useShop()
  const [error, setError] = useState("")
  async function change(next: number) {
    setError("")
    try {
      await update("cart", { product_id: product.id, quantity: next })
    } catch (error) {
      setError(explain(error))
    }
  }
  return (
    <li className="cart-line">
      <a href={"#produk/" + product.id} aria-label={product.name}>
        <Image src={product.image} width={164} height={164} alt="" />
      </a>
      <div>
        <div className="spread">
          <a href={"#produk/" + product.id}><strong>{product.name}</strong></a>
          <strong>{money(product.price * quantity)}</strong>
        </div>
        <p className="muted">{product.color}</p>
        {product.stock < quantity && <p className="warning">{product.stock ? "Tersisa " + product.stock + " barang." : "Stok habis."}</p>}
        <div className="spread">
          <Quantity value={quantity} max={Math.min(10, product.stock)} name={product.name} onChange={change} />
          <button className="icon-button" disabled={busy} aria-label={"Hapus " + product.name}
            onClick={() => change(0)}><TrashIcon /></button>
        </div>
        <ErrorText message={error} />
      </div>
    </li>
  )
}

function Checkout({ items, subtotal, available }: ReturnType<typeof useBasket>) {
  const { state, notify, refresh } = useShop()
  const [delivery, setDelivery] = useState<Delivery>("regular")
  const [address, setAddress] = useState("")
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const requestId = useRequestId()
  const pickup = delivery === "pickup"
  const shipping = pickup ? 0 : 20000
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return
    const data = new FormData(event.currentTarget)
    const payload = {
      items: items.map(({ product, quantity }) => ({ product_id: product.id, quantity, price: product.price })),
      recipient: String(data.get("recipient")).trim(),
      phone: String(data.get("phone")).trim(),
      address: pickup ? "" : address.trim(),
      delivery,
    }
    setBusy(true)
    setError("")
    try {
      const order = await api<Order>("orders", state.csrf, { ...payload, request_id: requestId(payload) })
      window.location.hash = "pesanan/" + order.id
      refresh()
      notify("Pesanan " + order.id + " berhasil dibuat.")
    } catch (error) {
      if (error instanceof ApiError && [401, 403, 409].includes(error.status)) refresh()
      setError(explain(error))
    } finally {
      setBusy(false)
    }
  }
  return (
    <form className="basket-layout" onSubmit={submit}>
      <fieldset disabled={busy} className="checkout-input">
        <legend>Cara menerima pesanan</legend>
        <label className="delivery-option">
          <input type="radio" name="delivery" value="regular" checked={!pickup} onChange={() => setDelivery("regular")} />
          <TruckIcon /><span>Kirim ke alamat<small>Reguler · {money(20000)}</small></span>{!pickup && <CheckIcon />}
        </label>
        <label className="delivery-option">
          <input type="radio" name="delivery" value="pickup" checked={pickup} onChange={() => setDelivery("pickup")} />
          <StorefrontIcon /><span>Ambil di studio<small>Sela Studio, Bandung · Gratis</small></span>{pickup && <CheckIcon />}
        </label>
        <h2>Data penerima</h2>
        <p className="small muted">Gunakan data contoh untuk pesanan uji coba ini.</p>
        <label>Nama lengkap
          <input name="recipient" autoComplete="name" defaultValue={state.user?.name} minLength={2} maxLength={100} required />
        </label>
        <label>Nomor ponsel
          <input name="phone" type="tel" autoComplete="tel" minLength={8} maxLength={24} required />
        </label>
        {!pickup && <label>Alamat lengkap
          <textarea name="address" autoComplete="street-address" value={address} onChange={e => setAddress(e.target.value)}
            placeholder="Jalan, nomor rumah, kota, provinsi, dan kode pos" rows={3} minLength={8} maxLength={300} required />
        </label>}
      </fieldset>
      <aside className="summary">
        <div className="spread"><h2>Pesananmu</h2><a href="#keranjang" className="link">Ubah</a></div>
        {items.map(({ product, quantity }) => (
          <div key={product.id} className="product-line">
            <Image src={product.image} alt="" width={64} height={64} />
            <div><strong>{product.name}</strong><p>{quantity} × {money(product.price)}</p></div>
          </div>
        ))}
        <Totals shipping={shipping} total={subtotal + shipping} />
        <p className="test-notice"><strong>Pesanan uji coba.</strong> Tidak ada pembayaran, pengiriman, atau pengambilan barang sungguhan.</p>
        <ErrorText message={error} />
        {available ? (
          <button className="button accent" type="submit" disabled={busy} data-testid="checkout-submit">
            {busy ? "Menyimpan pesanan…" : "Buat pesanan"} <ArrowRightIcon />
          </button>
        ) : <a className="link" href="#keranjang">Stok berubah. Periksa keranjang</a>}
      </aside>
    </form>
  )
}

export function Basket() {
  const { route, busy } = useShop()
  const checkout = route.page === "checkout"
  const basket = useBasket()
  const { items, subtotal, available } = basket
  const title = checkout ? "Pemesanan" : "Keranjang"
  return (
    <>
      <section className="wrap content basket">
        <Trail parent={checkout ? ["#keranjang", "Keranjang"] : undefined} current={title} />
        <h1>{title}</h1>
        {!items.length ? (
          <Empty title="Keranjangmu masih kosong">Pilih produk dari koleksi Sela untuk mulai belanja.</Empty>
        ) : checkout ? <Checkout {...basket} /> : (
          <div className="basket-layout">
            <div>
              <ul>{items.map(item => <CartLine key={item.product.id} {...item} />)}</ul>
              <a className="link" href="#koleksi">Lanjut belanja</a>
            </div>
            <aside className="summary">
              <h2>Ringkasan belanja</h2>
              <Totals total={subtotal} />
              {available ? (
                <button className="button accent" disabled={busy} data-testid="checkout" onClick={() => { window.location.hash = "checkout" }}>
                  Lanjut ke pemesanan <ArrowRightIcon />
                </button>
              ) : <p className="warning">Sesuaikan jumlah barang dengan stok yang tersedia.</p>}
            </aside>
          </div>
        )}
      </section>
      {!items.length && <Picks />}
    </>
  )
}
