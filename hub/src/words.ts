import type { Citation, ProblemStatus, ProjectSummary, ProposalState, Role, TicketRow, TicketStatus } from "./api"

export type Tone = "plain" | "wait" | "work" | "good" | "bad"
/** done counts the finished parts of the route: reported, handled, released, confirmed. null means it ended another way. */
type State = { label: string; tone: Tone; done: number | null }

export const TICKET: Record<TicketStatus, State & { next: string }> = {
  received: { label: "Diterima", tone: "plain", done: 1, next: "Tara sedang membaca laporan ini." },
  question: { label: "Perlu satu jawaban", tone: "wait", done: 1, next: "Menunggu pelapor menjawab satu pertanyaan. Kamu tetap bisa menanganinya sekarang." },
  explained: { label: "Dijawab", tone: "good", done: null, next: "Penjelasannya tampil di halaman laporan pelapor." },
  it: { label: "Diperiksa petugas", tone: "wait", done: 2, next: "Menunggu seseorang dari tim memeriksanya." },
  code: { label: "Perlu perbaikan", tone: "wait", done: 2, next: "Tampaknya perlu perubahan kode. Developer yang melanjutkan." },
  fixing: { label: "Sedang diperbaiki", tone: "work", done: 2, next: "Developer sedang mengerjakan perbaikannya." },
  released: { label: "Sudah dirilis", tone: "work", done: 3, next: "Menunggu pelapor mencoba lagi dan memastikan hasilnya." },
  verified: { label: "Selesai", tone: "good", done: 4, next: "Perbaikan sudah dipastikan berhasil setelah rilis." },
  unconfirmed: { label: "Dirilis, belum dikonfirmasi", tone: "wait", done: 3, next: "Sudah 14 hari tanpa jawaban pelapor. Belum tentu berhasil." },
  closed: { label: "Ditutup", tone: "plain", done: null, next: "Laporan ini ditutup oleh petugas." },
}
export const PROBLEM: Record<ProblemStatus, State> = {
  open: { label: "Perlu dikerjakan", tone: "wait", done: 2 },
  analysing: { label: "Sedang dicari penyebabnya", tone: "work", done: 2 },
  proposed: { label: "Usulan menunggu keputusan", tone: "wait", done: 2 },
  fixing: { label: "Sedang diperbaiki", tone: "work", done: 2 },
  released: { label: "Dirilis, menunggu kepastian", tone: "work", done: 3 },
  verified: { label: "Selesai", tone: "good", done: 4 },
  closed: { label: "Ditutup", tone: "plain", done: null },
}
/** A reporter's yes does not end a problem that was opened again later. The list then shows the problem's state. */
export function ticketState({ status, problem_status }: Pick<TicketRow, "status" | "problem_status">): State {
  return status === "verified" && problem_status && !["released", "verified", "closed"].includes(problem_status) ? PROBLEM[problem_status] : TICKET[status]
}
export const PROPOSAL: Record<ProposalState, string> = {
  ready: "Menunggu keputusan", approved: "Disetujui", rejected: "Dikembalikan", stale: "Tidak berlaku lagi",
}
export const ROLE: Record<Role, string> = { owner: "Pemilik", developer: "Developer", it: "Petugas IT" }
export const ROLE_CAN: Record<Role, string> = {
  owner: "Mengatur semua situs, anggota, dan akses kode",
  developer: "Menangani tiket dan memutuskan usulan perbaikan kode",
  it: "Menangani tiket dan membalas pelapor, tanpa melihat kode",
}
const SITE = { waiting: "Belum terpasang", connected: "Terpasang", disabled: "Dimatikan" }
/** Tara serves the sample shop itself, so there is nothing to install. */
export function siteState(site: Pick<ProjectSummary, "sample" | "status">) {
  if (site.sample && site.status !== "disabled") return { name: "Siap dicoba", look: "connected" }
  return { name: SITE[site.status], look: site.status }
}
export const QUESTION: Record<string, string> = {
  what_happened: "Apa yang terjadi?", where: "Terjadi di bagian mana?", when: "Seberapa sering terjadi?",
}
export const CONFIDENCE = { low: "rendah", medium: "sedang", high: "tinggi" }

/** Who can read source code on each route. An unknown name is shown as the server sent it. */
export function processor(route: string) {
  const known: Record<string, string> = {
    scripted: "Tidak ada. Jawaban contoh dibuat di server ini",
    openrouter: "Modal melalui OpenRouter",
    tinfoil: "Tinfoil (enclave terverifikasi)",
    "openrouter-tee": "OpenRouter saat pengiriman, lalu enclave Tinfoil (tidak diperiksa langsung oleh Tara)",
  }
  return known[route] ?? route
}
/** Who reads every new report before a person does. The server decides this for all sites. */
export function reader(route: string) {
  const known: Record<string, string> = {
    off: "Tidak ada model yang membaca laporan. Laporan baru diperiksa langsung oleh timmu.",
    scripted: "Mode uji. Jawabannya sudah disiapkan di server ini, dan laporan tidak dikirim ke mana pun.",
    local: "Laporan baru diperiksa otomatis oleh model di komputer atau jaringan server ini, bukan oleh perusahaan lain.",
    openrouter: "Laporan baru yang sudah disamarkan diperiksa otomatis oleh Modal melalui OpenRouter, di luar server ini. "
      + "Yang dikirim: isi laporan dan jawaban susulannya, alamat halaman, pesan error, permintaan yang gagal, catatan jawaban situs ini, dan judul masalah yang masih terbuka.",
  }
  return known[route] ?? "Laporan baru diperiksa otomatis oleh " + route + "."
}
export const active = (route: string) => Boolean(route) && route !== "off"

const relative = new Intl.RelativeTimeFormat("id-ID", { numeric: "auto" })
const day = new Intl.DateTimeFormat("id-ID", { day: "numeric", month: "short" })
const full = new Intl.DateTimeFormat("id-ID", { dateStyle: "long", timeStyle: "short" })
export function ago(value: string) {
  const seconds = (Date.parse(value) - Date.now()) / 1000
  const size = Math.abs(seconds)
  if (size < 60) return seconds > 0 ? "sebentar lagi" : "baru saja"
  if (size < 3600) return relative.format(Math.trunc(seconds / 60), "minute")
  if (size < 86400) return relative.format(Math.trunc(seconds / 3600), "hour")
  if (size < 6 * 86400) return relative.format(Math.trunc(seconds / 86400), "day")
  return day.format(new Date(value))
}
export const moment = (value: string) => full.format(new Date(value))
export function clock(seconds: number) {
  const whole = Math.max(0, Math.floor(seconds))
  return Math.floor(whole / 60) + ":" + String(whole % 60).padStart(2, "0")
}
export const number = (value: number) => value.toLocaleString("id-ID")
export const dollars = (value: number) =>
  "US$" + value.toLocaleString("id-ID", { minimumFractionDigits: 2, maximumFractionDigits: 2 })
export const place = (item: Citation) => item.path + ":" + item.line
export const host = (origin: string) => origin.replace(/^https?:\/\//, "")
export const initials = (name: string) =>
  name.split(/\s+/).filter(Boolean).slice(0, 2).map(word => [...word][0]).join("").toUpperCase() || "?"
