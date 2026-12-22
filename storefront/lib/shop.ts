import { createContext, useContext, useRef } from "react"
import type { State, Product, Route } from "./api"

export type Panel = "search" | "menu" | "help" | { added: Product } | null
export type Snapshot = { state: State; products: Product[] }
export type Shop = Snapshot & {
  route: Route
  busy: boolean
  revision: number
  open: (panel: Panel) => void
  notify: (text: string, error?: boolean) => void
  refresh: () => void
  update: (endpoint: "login" | "register" | "logout" | "cart" | "favorites", data: object) => Promise<void>
}

export const ShopContext = createContext<Shop | null>(null)
export function useShop() {
  const shop = useContext(ShopContext)
  if (!shop) throw new Error("Missing ShopContext")
  return shop
}

export function useRequestId() {
  const current = useRef({ key: "", id: "" })
  return (data: object) => {
    const key = JSON.stringify(data)
    if (key !== current.current.key) current.current = { key, id: crypto.randomUUID() }
    return current.current.id
  }
}

export function useBasket() {
  const { state, products } = useShop()
  const items = state.cart.flatMap(({ product_id, quantity }) => {
    const product = products.find(value => value.id === product_id)
    return product ? [{ product, quantity }] : []
  })
  return {
    items,
    subtotal: items.reduce((sum, { product, quantity }) => sum + quantity * product.price, 0),
    available: items.length === state.cart.length && items.every(({ product, quantity }) => product.stock >= quantity),
  }
}
