import { useState, type ReactNode } from "react"
import {
  ArrowRightIcon, ArrowUpRightIcon, BagIcon, HeartIcon, ListIcon, MagnifyingGlassIcon, UserIcon,
} from "@phosphor-icons/react"
import Image from "next/image"
import { categories, money, type Product } from "@/lib/api"
import { useShop } from "@/lib/shop"
import { Drawer, Wordmark } from "./Shared"

function CategoryLinks() {
  const { route } = useShop()
  return (
    <>
      <a href="#koleksi" aria-current={route.page === "catalog" && !route.id && !route.search ? "page" : undefined}>Semua produk</a>
      {categories.map(category => (
        <a key={category} href={"#koleksi/" + category.toLowerCase()}
          aria-current={route.page === "catalog" && route.id === category.toLowerCase() ? "page" : undefined}>
          {category}
        </a>
      ))}
    </>
  )
}

export function Header({ children }: { children: ReactNode }) {
  const { state, route, open } = useShop()
  const count = state.cart.reduce((all, item) => all + item.quantity, 0)
  return (
    <header className="header">
      <div className="wrap header-inner">
        <button className="icon-button menu-button" aria-label="Buka menu" onClick={() => open("menu")}><ListIcon /></button>
        <a className="brand" href="#beranda" aria-label="Sela, beranda"><Wordmark /></a>
        <nav className="main-nav" aria-label="Belanja"><CategoryLinks /></nav>
        <nav className="quick-nav" aria-label="Akun dan belanja">
          <button className="icon-button" data-testid="search" onClick={() => open("search")} aria-label="Cari produk"><MagnifyingGlassIcon /></button>
          <a className="icon-button saved-link" href="#favorit" aria-label="Favorit" data-testid="favorites">
            <HeartIcon weight={route.page === "favorites" ? "fill" : "regular"} />
          </a>
          <a className="icon-button" href="#akun" aria-label={state.user ? "Akun saya" : "Masuk atau daftar"} data-testid="account">
            <UserIcon weight={state.user ? "fill" : "regular"} />
          </a>
          <a className="icon-button bag" href="#keranjang" aria-label={"Keranjang, " + count + " barang"} data-testid="cart">
            <BagIcon />{count > 0 && <span>{count}</span>}
          </a>
        </nav>
        {children}
      </div>
    </header>
  )
}

export function Footer() {
  const { state, open } = useShop()
  return (
    <footer className="footer">
      <div className="wrap">
        <div className="footer-top">
          <div>
            <a className="brand" href="#beranda" aria-label="Sela, beranda"><Wordmark /></a>
            <p>Sela Studio<br />Bandung, Indonesia</p>
          </div>
          <nav aria-label="Koleksi Sela">
            <h2>Koleksi</h2>
            <CategoryLinks />
          </nav>
          <nav aria-label="Tautan bantuan">
            <h2>Layanan</h2>
            <a href="#akun">{state.user ? "Akun saya" : "Masuk atau daftar"}</a>
            <a href="#favorit">Favorit</a>
            <a href="#pesanan">Pesanan saya</a>
            <button onClick={() => open("help")}>Laporkan kendala situs <ArrowUpRightIcon /></button>
          </nav>
        </div>
        <details id="store-guide">
          <summary className="link">Panduan belanja</summary>
          <p>Harga, pilihan warna, dan bahan tercantum di halaman produk. Ongkir reguler Rp20.000 per pesanan. Ambil di Sela Studio, Bandung, gratis.</p>
          <p>Buka Pesanan saya untuk melihat riwayat atau membatalkan pesanan yang masih disiapkan. Selama uji coba, Sela tidak menagih pembayaran atau mengirim barang fisik. Pengembalian dana dan retur tidak berlaku.</p>
        </details>
        <p className="copyright">© {new Date().getFullYear()} Sela</p>
      </div>
    </footer>
  )
}

export function MobileMenu() {
  const { state, open } = useShop()
  return (
    <Drawer title="Menu" onClose={() => open(null)}>
      <nav className="menu-links" aria-label="Menu utama" onClick={() => open(null)}>
        <a href="#beranda">Beranda</a>
        <CategoryLinks />
        <hr />
        <a href="#akun">{state.user ? "Akun saya" : "Masuk atau daftar"}</a>
        <a href="#favorit">Favorit</a>
        <a href="#pesanan">Pesanan saya</a>
      </nav>
      <button className="link" onClick={() => open("help")}>Laporkan kendala situs</button>
    </Drawer>
  )
}

export function matching(products: Product[], query: string) {
  const words = query.toLowerCase().trim().split(/\s+/)
  return products.filter(p => {
    const text = ["sela", p.name, p.category, p.color, p.tagline, p.description,
      ...p.specs.map(s => s.label + " " + s.value)].join(" ").toLowerCase()
    return words.every(word => text.includes(word))
  })
}

export function Search() {
  const { open, route, products } = useShop()
  const [query, setQuery] = useState(route.search ?? "")
  const value = query.trim()
  const matches = matching(products, value)
  return (
    <Drawer title="Cari produk" className="search" onClose={() => open(null)}>
      <form role="search" onSubmit={event => {
        event.preventDefault()
        open(null)
        window.location.hash = value ? "cari/" + encodeURIComponent(value) : "koleksi"
      }}>
        <input data-start type="search" maxLength={80} aria-label="Cari produk" value={query}
          onChange={event => setQuery(event.target.value)} placeholder="Nama produk, warna, atau bahan" />
        <button className="icon-button" type="submit" aria-label="Tampilkan hasil"><MagnifyingGlassIcon /></button>
      </form>
      {value ? <>
        <p className="small muted" role="status">{matches.length ? matches.length + " produk ditemukan" : "Belum ada yang cocok. Coba kata lain."}</p>
        <div className="search-results">
          {matches.map(p => (
            <a key={p.id} className="product-line" href={"#produk/" + p.id} onClick={() => open(null)}>
              <Image alt="" width={74} height={74} src={p.image} />
              <div><strong>{p.name}</strong><p>{p.category} · {p.color}</p><p>{money(p.price)}</p></div>
              <ArrowRightIcon />
            </a>
          ))}
        </div>
      </> : (
        <nav className="menu-links" aria-label="Kategori produk" onClick={() => open(null)}><CategoryLinks /></nav>
      )}
    </Drawer>
  )
}

export function Added({ product }: { product: Product }) {
  const { state, open } = useShop()
  const quantity = state.cart.find(item => item.product_id === product.id)?.quantity ?? 0
  return (
    <Drawer title="Masuk keranjang" className="added" onClose={() => open(null)}>
      <div className="product-line">
        <Image src={product.image} alt="" width={98} height={98} />
        <div><strong>{product.name}</strong><p>{product.color}</p><p>{quantity} × {money(product.price)}</p></div>
      </div>
      <a className="button" href="#keranjang">Lihat keranjang <ArrowRightIcon /></a>
      <button className="link" onClick={() => open(null)}>Lanjut belanja</button>
    </Drawer>
  )
}
