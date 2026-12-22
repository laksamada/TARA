export const categories = ["Lampu", "Kursi", "Keramik", "Tekstil"] as const
export type Product = {
  id: string
  name: string
  category: typeof categories[number]
  color: string
  price: number
  stock: number
  image: string
  tagline: string
  description: string
  specs: { label: string; value: string }[]
}
export type State = {
  csrf: string
  user: { name: string; email: string } | null
  cart: { product_id: string; quantity: number }[]
  favorites: string[]
}
export type Delivery = "regular" | "pickup"
export type Status = "processing" | "shipped" | "ready" | "received" | "cancelled"
export type Order = {
  id: string
  created_at: string
  items: { product_id: string; name: string; image: string; price: number; quantity: number }[]
  delivery: Delivery
  recipient: string
  phone: string
  address: string
  shipping: number
  total: number
  status: Status
  history: { status: Status; at: string }[]
}

export type Page = "home" | "catalog" | "product" | "favorites" | "cart" | "checkout" | "orders" | "order" | "account" | "help"
export type Route = { page: Page; id?: string; search?: string }
export type Conversation = {
  id: string
  created_at: string
  updated_at: string
  page: Page
  order_id: string | null
  product_id: string | null
  status: "checking" | "answered" | "question" | "resolved" | "review" | "developer"
  messages: { author: "tara" | "user"; text: string }[]
  jira_key: string | null
}

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message)
  }
}

export function explain(error: unknown) {
  return error instanceof ApiError ? error.message : "Sela belum bisa terhubung. Cek koneksimu lalu coba lagi."
}

export async function api<T>(path: string, csrf?: string, data?: object): Promise<T> {
  const response = await fetch("/api/" + path, {
    credentials: "same-origin",
    cache: "no-store",
    signal: AbortSignal.timeout(25000),
    ...(data && {
      method: path === "cart" || path === "favorites" ? "PUT" : "POST",
      headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf ?? "" },
      body: JSON.stringify(data),
    }),
  })
  const result = await response.json()
  if (!response.ok) {
    throw new ApiError(response.status, typeof result.detail === "string" ? result.detail : "Permintaan belum berhasil. Coba lagi.")
  }
  return result
}

const rupiah = new Intl.NumberFormat("id-ID")
export function money(amount: number) {
  return "Rp" + rupiah.format(amount)
}

const dateTime = new Intl.DateTimeFormat("id-ID", {
  day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", timeZone: "Asia/Jakarta",
})
export function date(value: string) {
  return dateTime.format(new Date(value)) + " WIB"
}
