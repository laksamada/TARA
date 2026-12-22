"use client"

import { useCallback, useEffect, useRef, useState } from "react"
import { IconContext } from "@phosphor-icons/react"
import { MotionConfig, motion } from "motion/react"
import { api, ApiError, explain, type Product, type Route, type State } from "@/lib/api"
import { ShopContext, useShop, type Panel, type Shop, type Snapshot } from "@/lib/shop"
import { Account, SignIn } from "@/components/Account"
import { Basket } from "@/components/Basket"
import { Catalog, Home, ProductPage } from "@/components/Catalog"
import { Help } from "@/components/Help"
import { Added, Footer, Header, MobileMenu, Search } from "@/components/Navigation"
import { Orders } from "@/components/Orders"
import { ErrorText, Wordmark } from "@/components/Shared"

const titles = {
  home: "Perlengkapan rumah", catalog: "Koleksi", product: "Produk", favorites: "Favorit",
  cart: "Keranjang", checkout: "Pemesanan", account: "Akun saya", orders: "Pesanan saya",
  order: "Detail pesanan", help: "Bantuan",
}

function readRoute(): Route {
  const [slug, part] = window.location.hash.slice(1).split("/")
  const id = part && /^[\w-]{1,64}$/.test(part) ? part : undefined
  switch (slug) {
    case "koleksi": return { page: "catalog", id }
    case "cari":
      try { return { page: "catalog", search: decodeURIComponent(part ?? "").slice(0, 80) } }
      catch { return { page: "catalog" } }
    case "produk": return { page: "product", id }
    case "favorit": return { page: "favorites" }
    case "keranjang": return { page: "cart" }
    case "checkout": return { page: "checkout" }
    case "akun": return { page: "account" }
    case "pesanan": return { page: id ? "order" : "orders", id }
    default: return { page: "home" }
  }
}

function Page() {
  const { route, state } = useShop()
  if (!state.user && ["account", "orders", "order", "checkout"].includes(route.page)) return <SignIn />
  switch (route.page) {
    case "catalog":
    case "favorites": return <Catalog />
    case "product": return <ProductPage />
    case "cart":
    case "checkout": return <Basket />
    case "orders":
    case "order": return <Orders />
    case "account": return <Account />
    default: return <Home />
  }
}

function ShopView({ snapshot, refresh, update, busy, revision }: {
  snapshot: Snapshot; refresh: () => void; update: Shop["update"]; busy: boolean; revision: number
}) {
  const [route, setRoute] = useState(readRoute)
  const [panel, open] = useState<Panel>(null)
  const [toast, setToast] = useState<{ text: string; error?: boolean }>()
  const key = [route.page, route.id, route.search, snapshot.state.user?.email].join("/")
  const previous = useRef<Route | null>(null)
  const main = useRef<HTMLElement>(null)
  const notify = useCallback((text: string, error?: boolean) => setToast({ text, error }), [])

  useEffect(() => {
    function navigate() {
      open(null)
      setRoute(readRoute())
    }
    window.addEventListener("hashchange", navigate)
    return () => window.removeEventListener("hashchange", navigate)
  }, [])

  useEffect(() => {
    if (!toast) return
    const timer = window.setTimeout(() => setToast(undefined), toast.error ? 6000 : 2800)
    return () => window.clearTimeout(timer)
  }, [toast])

  useEffect(() => {
    const prior = previous.current
    previous.current = route
    const title = route.page === "product" ? snapshot.products.find(p => p.id === route.id)?.name : null
    document.title = (title ?? titles[route.page]) + " | Sela"
    if (!prior) return
    const returning = prior?.page === "product" && ["home", "catalog", "favorites"].includes(route.page)
      ? "product-" + prior.id : prior?.page === "order" && route.page === "orders" ? "order-" + prior.id : ""
    const frame = requestAnimationFrame(() => {
      const target = returning && main.current?.querySelector<HTMLElement>('[data-testid="' + returning + '"]')
      if (target) {
        target.focus()
      } else {
        window.scrollTo(0, 0)
        main.current?.focus({ preventScroll: true })
      }
    })
    return () => cancelAnimationFrame(frame)
  }, [key, route])

  return (
    <ShopContext.Provider value={{ ...snapshot, route, open, notify, update, busy, refresh, revision }}>
      <a className="skip" href="#isi" onClick={e => { e.preventDefault(); main.current?.focus() }}>Lewati navigasi</a>
      <Header>
        <Help key={key} visible={panel === "help"} />
      </Header>
      <main ref={main} tabIndex={-1} id="isi">
        <Page key={key} />
      </main>
      <Footer />
      {panel === "menu" && <MobileMenu />}
      {panel === "search" && <Search />}
      {panel && typeof panel === "object" && <Added product={panel.added} />}
      {toast && (
        <motion.div className="toast" role={toast.error ? "alert" : "status"} initial={{ y: 10 }}
          animate={{ y: 0 }} transition={{ duration: 0.18 }}>
          {toast.text}
        </motion.div>
      )}
    </ShopContext.Provider>
  )
}

export default function App() {
  const [snapshot, setSnapshot] = useState<Snapshot>()
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const [revision, setRevision] = useState(0)
  const version = useRef(0)
  const writing = useRef(false)

  const refresh = useCallback(async () => {
    if (writing.current) return
    const request = ++version.current
    try {
      const [state, products] = await Promise.all([api<State>("state"), api<Product[]>("products")])
      if (request !== version.current) return
      setSnapshot({ state, products })
      setError("")
      setRevision(n => n + 1)
    } catch (error) {
      if (request === version.current) setError(explain(error))
    }
  }, [])

  useEffect(() => {
    if (!version.current) refresh()
    window.addEventListener("focus", refresh)
    return () => window.removeEventListener("focus", refresh)
  }, [refresh])

  const update: Shop["update"] = async (endpoint, data) => {
    if (!snapshot || writing.current) throw new ApiError(409, "Tunggu sebentar lalu coba lagi.")
    writing.current = true
    ++version.current
    setBusy(true)
    let reload = false
    try {
      const state = await api<State>(endpoint, snapshot.state.csrf, data)
      setSnapshot({ ...snapshot, state })
      setError("")
    } catch (error) {
      reload = error instanceof ApiError && [403, 409].includes(error.status)
      throw error
    } finally {
      writing.current = false
      setBusy(false)
      if (reload) refresh()
    }
  }

  return (
    <IconContext.Provider value={{ size: 20, weight: "regular", "aria-hidden": true }}>
      <MotionConfig reducedMotion="user">
        {snapshot ? (
          <>
            {error && <ErrorText message={error} retry={refresh} />}
            <ShopView snapshot={snapshot} busy={busy} update={update} refresh={refresh} revision={revision} />
          </>
        ) : (
          <main className="loading">
            <h1><span className="sr-only">Sela</span><Wordmark /></h1>
            {error ? <ErrorText message={error} retry={refresh} /> : <p role="status">Memuat koleksi…</p>}
          </main>
        )}
      </MotionConfig>
    </IconContext.Provider>
  )
}
