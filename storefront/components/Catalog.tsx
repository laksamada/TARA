import Image from "next/image"
import { useState } from "react"
import { ArrowRightIcon, ArrowUpRightIcon, BagIcon, CaretDownIcon, HeartIcon, PlusIcon } from "@phosphor-icons/react"
import { motion } from "motion/react"
import { categories, explain, money, type Product } from "@/lib/api"
import { useShop } from "@/lib/shop"
import { matching } from "./Navigation"
import { Empty, ErrorText, Quantity, Trail } from "./Shared"

function Save({ product }: { product: Product }) {
  const { state, busy, update, notify } = useShop()
  const saved = state.favorites.includes(product.id)
  async function toggle() {
    try {
      await update("favorites", { product_id: product.id, saved: !saved })
      notify(product.name + (saved ? " dihapus dari favorit." : " disimpan ke favorit."))
    } catch (error) {
      notify(explain(error), true)
    }
  }
  return (
    <button className="save icon-button" aria-pressed={saved} data-testid={"save-" + product.id}
      aria-label={"Simpan " + product.name + " ke favorit"} disabled={busy} onClick={toggle}>
      <motion.span key={String(saved)} initial={false} whileTap={{ scale: 0.87 }}>
        <HeartIcon weight={saved ? "fill" : "regular"} />
      </motion.span>
    </button>
  )
}

export function Grid({ products }: { products: Product[] }) {
  return (
    <ul className="product-grid">
      {products.map(product => (
        <li className="product" key={product.id}>
          <a href={"#produk/" + product.id} data-testid={"product-" + product.id}>
            <div className="product-photo">
              <Image src={product.image} width={640} height={640} alt="" />
              {!product.stock && <span>Habis</span>}
            </div>
            <div className="product-info">
              <strong>{product.name}</strong>
              <p>{product.category} · {product.color}</p>
              <span>{money(product.price)}</span>
            </div>
          </a>
          <Save product={product} />
        </li>
      ))}
    </ul>
  )
}

export function Picks({ title = "Pilihan Sela", except }: { title?: string; except?: string }) {
  const { products } = useShop()
  const choices = categories.flatMap(category =>
    products.filter(p => p.id !== except && p.category === category).sort((a, b) => Number(!a.stock) - Number(!b.stock)).slice(0, 1)
  )
  return (
    <section className="wrap picks">
      <div className="section-top">
        <h2>{title}</h2>
        <a href="#koleksi" className="text-arrow">Lihat semua <ArrowRightIcon /></a>
      </div>
      <Grid products={choices} />
    </section>
  )
}

export function Home() {
  return (
    <>
      <section className="hero">
        <Image alt="Lampu meja Aruna merah kesemek di atas meja kayu" src="/images/sela.webp"
          fill loading="eager" fetchPriority="high" className="hero-photo" />
        <div className="wrap">
          <div className="hero-content">
            <h1>Cahaya hangat<br /><em>di sudut baca.</em></h1>
            <a className="button accent" href="#produk/aruna" data-testid="hero">
              Lihat lampu Aruna <ArrowUpRightIcon />
            </a>
          </div>
        </div>
      </section>
      <Picks />
      <section className="studio">
        <Image src="/images/studio.webp" alt="Detail tenun selimut Laras pada kursi kayu" width={1200} height={840} />
        <div>
          <h2>Selimut untuk<br /><em>sore yang panjang.</em></h2>
          <a className="text-arrow" href="#produk/laras">Lihat selimut Laras <ArrowUpRightIcon /></a>
        </div>
      </section>
    </>
  )
}

export function Catalog() {
  const { route, state, products, open } = useShop()
  const [sort, setSort] = useState("original")
  const favorites = route.page === "favorites"
  const category = categories.find(item => item.toLowerCase() === route.id)
  const title = favorites ? "Favorit" : route.search ? "Hasil pencarian" : category ?? "Semua produk"
  const list = route.search ? matching(products, route.search) : products.filter(product =>
    favorites ? state.favorites.includes(product.id) : !category || product.category === category)
  if (sort === "low") list.sort((a, b) => a.price - b.price)
  if (sort === "high") list.sort((a, b) => b.price - a.price)
  if (sort === "name") list.sort((a, b) => a.name.localeCompare(b.name, "id"))
  return (
    <>
      <div className="wrap content">
        <Trail current={title} />
        <h1>{route.search ? "“" + route.search + "”" : title}</h1>
        <div className="catalog-controls">
          {favorites || route.search ? <p className="muted">{list.length} produk</p> : (
            <nav aria-label="Filter kategori">
              <a href="#koleksi" aria-current={!category ? "page" : undefined}>Semua</a>
              {categories.map(c => (
                <a key={c} href={"#koleksi/" + c.toLowerCase()} aria-current={category === c ? "page" : undefined}>{c}</a>
              ))}
            </nav>
          )}
          {list.length > 0 && (
            <label className="sort">
              <select aria-label="Urutkan produk" value={sort} data-testid="sort" onChange={event => setSort(event.target.value)}>
                <option value="original">Urutkan</option>
                <option value="low">Harga terendah</option>
                <option value="high">Harga tertinggi</option>
                <option value="name">Nama A–Z</option>
              </select>
              <CaretDownIcon />
            </label>
          )}
        </div>
        {route.search && <button className="link edit-search" onClick={() => open("search")}>Ubah pencarian</button>}
        {list.length ? <Grid products={list} /> : favorites ? (
          <Empty title="Belum ada favorit">Ketuk ikon hati untuk menyimpan produk yang kamu suka.</Empty>
        ) : <Empty title="Belum ada yang cocok">Coba cari nama produk, warna, atau bahan lain.</Empty>}
      </div>
      {!list.length && <Picks />}
    </>
  )
}

function Buy({ product }: { product: Product }) {
  const { busy, state, update, open } = useShop()
  const [quantity, setQuantity] = useState(1)
  const [error, setError] = useState("")
  const present = state.cart.find(item => item.product_id === product.id)?.quantity ?? 0
  const max = Math.min(product.stock, 10) - present
  const count = Math.min(max, quantity)
  async function add() {
    setError("")
    try {
      await update("cart", { product_id: product.id, quantity: present + count })
      setQuantity(1)
      open({ added: product })
    } catch (error) {
      setError(explain(error))
    }
  }
  return (
    <>
      <div className="buy-row">
        {max > 0 ? (
          <>
            <Quantity value={count} max={max} name={product.name} onChange={setQuantity} />
            <button className="button accent" disabled={busy} data-testid="add-to-cart" onClick={add}>
              <BagIcon /> Masuk keranjang
            </button>
          </>
        ) : product.stock ? (
          <a className="button" href="#keranjang">Lihat keranjang <ArrowRightIcon /></a>
        ) : <p>Stok habis</p>}
        <Save product={product} />
      </div>
      {present > 0 && <p className="muted small">{present} di keranjang. Maksimal {Math.min(10, product.stock)} per pesanan.</p>}
      <ErrorText message={error} />
    </>
  )
}

export function ProductPage() {
  const { products, route, open } = useShop()
  const product = products.find(item => item.id === route.id)
  if (!product) return <Empty title="Produk tidak ditemukan">Coba lihat koleksi lain.</Empty>
  const lifestyle = product.id === "aruna" || product.id === "laras"
  return (
    <>
      <section className="wrap detail">
        <Trail parent={["#koleksi/" + product.category.toLowerCase(), product.category]} current={product.name} />
        <div className="product-detail">
          <Image className="main-photo" src={product.image} alt={product.name + ", " + product.color}
            width={960} height={960} loading="eager" fetchPriority="high" />
          <div className="product-copy">
            <p className="muted">{product.category} · {product.color}</p>
            <h1>{product.name}</h1>
            <p className="price">{money(product.price)}</p>
            <p>{product.description}</p>
            <Buy product={product} />
            <details open>
              <summary>Detail produk <PlusIcon /></summary>
              <dl className="specs">
                {product.specs.map(spec => (
                  <div key={spec.label}><dt>{spec.label}</dt><dd>{spec.value}</dd></div>
                ))}
              </dl>
            </details>
            <details>
              <summary>Pengiriman dan pengambilan <PlusIcon /></summary>
              <p>Pengiriman reguler {money(20000)} per pesanan. Ambil di Sela Studio, Bandung, tanpa biaya.</p>
            </details>
            <button className="link ask-product" onClick={() => open("help")}>Laporkan kendala di halaman ini</button>
          </div>
        </div>
        {lifestyle && <Image className="lifestyle" src={product.id === "aruna" ? "/images/sela.webp" : "/images/studio.webp"}
          alt={product.name + " di ruang keluarga"} width={1600} height={800} />}
      </section>
      <Picks title="Pilihan lain" except={product.id} />
    </>
  )
}
