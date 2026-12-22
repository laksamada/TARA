import type { Item, Status, Team, Ticket } from "./api"

export const statusName: Record<Status, string> = {
  RECEIVED: "Diterima",
  DIAGNOSING: "Sedang diperiksa",
  NEEDS_INFO: "Perlu jawaban",
  EXECUTING: "Sedang diperbaiki",
  VERIFYING: "Hasil sedang dicek",
  ESCALATED: "Ditangani tim",
  CLOSED: "Selesai",
}

export const teamName: Record<Team, string> = {
  it: "IT Support",
  dev_niaga: "Pengembang Niaga",
  dev_people: "Pengembang Ruang Kerja",
}

export function siteName(site: string | null) {
  switch (site) {
    case "niaga": return "Niaga"
    case "people": return "Ruang Kerja"
    case "expense": return "Klaim Biaya"
    default: return "Portal bantuan"
  }
}

export function itemName(item: Item) {
  return [item.title, item.subtitle, item.period].filter(Boolean).join(" · ")
}

export function active(ticket: Ticket) {
  return !["CLOSED", "ESCALATED", "NEEDS_INFO"].includes(ticket.status)
}

const formatter = new Intl.DateTimeFormat("id-ID", {
  day: "numeric", month: "short", hour: "2-digit", minute: "2-digit",
  timeZone: "Asia/Jakarta",
})

export function dateLabel(iso: string) {
  return formatter.format(new Date(iso)).replace(" pukul ", " · ") + " WIB"
}

const eventFormatter = new Intl.DateTimeFormat("id-ID", {
  day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", second: "2-digit",
  timeZone: "Asia/Jakarta",
})

export function eventTime(iso: string) {
  return eventFormatter.format(new Date(iso)) + " WIB"
}

export function elapsed(iso: string) {
  const minutes = Math.max(0, Math.floor((Date.now() - Date.parse(iso)) / 60000))
  if (minutes < 1) return "Baru saja"
  if (minutes < 60) return minutes + " menit"
  if (minutes < 1440) return Math.floor(minutes / 60) + " jam"
  return Math.floor(minutes / 1440) + " hari"
}
