import { useEffect, useRef, useState, type FormEvent } from "react"
import { ArrowLeftIcon, ClockCounterClockwiseIcon, PaperPlaneTiltIcon, PlusIcon } from "@phosphor-icons/react"
import { api, ApiError, date, explain, type Conversation, type Page } from "@/lib/api"
import { useRequestId, useShop } from "@/lib/shop"
import { Drawer, ErrorText } from "./Shared"
import Tara from "./Tara"

const pages: Record<Page, string> = {
  home: "Beranda", catalog: "Koleksi", product: "Produk", favorites: "Favorit", cart: "Keranjang",
  checkout: "Pemesanan", orders: "Pesanan saya", order: "Pesanan", account: "Akun", help: "Bantuan",
}
const statuses: Record<Conversation["status"], string> = {
  checking: "Sedang diperiksa", answered: "Terjawab", question: "Perlu jawabanmu",
  resolved: "Selesai", review: "Perlu pemeriksaan tim", developer: "Perlu tim pengembang",
}
const prompts: Record<Page, string> = {
  home: "Apa yang terjadi saat kamu membuka beranda atau memilih salah satu tautan?",
  catalog: "Saat kamu mencari atau memilih produk, bagian mana yang tidak berfungsi?",
  product: "Apa yang terjadi saat kamu membuka foto atau menambahkan produk ke keranjang?",
  favorites: "Apa yang terjadi saat kamu menyimpan atau membuka favorit?",
  cart: "Saat kamu mengubah isi keranjang atau melanjutkan pesanan, apa yang muncul?",
  checkout: "Di langkah mana pemesanan terhenti? Ceritakan apa yang muncul di layar.",
  orders: "Bagian mana dari daftar pesanan yang tidak tampil atau sulit dibuka?",
  order: "Apa yang tidak berfungsi saat kamu membuka rincian pesanan ini?",
  account: "Di langkah mana kamu terhenti saat masuk, mendaftar, atau membuka akun?",
  help: "Apa yang terjadi saat kamu membuka atau mengirim laporan?",
}

function History({ select }: { select: (value: Conversation) => void }) {
  const [items, setItems] = useState<Conversation[]>()
  const [error, setError] = useState("")
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    let stopped = false
    api<Conversation[]>("help")
      .then(result => { if (!stopped) { setItems(result); setError("") } })
      .catch(error => { if (!stopped) setError(explain(error)) })
    return () => { stopped = true }
  }, [attempt])
  return (
    <div className="chat-history">
      <ErrorText message={error} retry={() => setAttempt(attempt + 1)} />
      {!items && !error && <p role="status">Memuat riwayat…</p>}
      {items?.length === 0 && <p>Belum ada laporan.</p>}
      {items?.map(item => (
        <button key={item.id} onClick={() => select(item)} data-testid={"thread-" + item.id}>
          <span>{date(item.updated_at)}</span>
          <strong>{item.messages.find(m => m.author === "user")?.text}</strong>
          <span>{statuses[item.status]}{item.order_id && " · " + item.order_id}</span>
        </button>
      ))}
    </div>
  )
}

export function Help({ visible }: { visible: boolean }) {
  const { state, route, products, open, refresh } = useShop()
  const [history, setHistory] = useState(false)
  const [thread, setThread] = useState<Conversation | null>(null)
  const [message, setMessage] = useState("")
  const [error, setError] = useState("")
  const [sending, setSending] = useState(false)
  const [retry, setRetry] = useState(0)
  const [generation, setGeneration] = useState(0)
  const messages = useRef<HTMLDivElement>(null)
  const requestId = useRequestId()
  const signedOut = !state.user && ["account", "order", "orders", "checkout"].includes(route.page)
  const page = thread?.page ?? (signedOut ? "account" : route.page)
  const order = thread ? thread.order_id : page === "order" ? route.id : undefined
  const product = products.find(p => p.id === (thread ? thread.product_id : page === "product" ? route.id : undefined))
  const context = order ? "Pesanan " + order : product ? product.category + " " + product.name : pages[page]
  const checking = thread?.status === "checking"
  const pendingReference = thread?.status === "developer" && !thread.jira_key && visible
  const resolved = thread?.status === "resolved"
  const canSend = !thread || thread.status === "question"
  const id = thread?.id

  useEffect(() => {
    if (!id || !(checking || pendingReference)) return
    let stopped = false
    let timer: number
    let count = 0
    async function load() {
      try {
        const data = await api<Conversation>("help/" + id)
        if (stopped) return
        setThread(data)
        setError("")
        if (data.status === "checking") timer = window.setTimeout(load, 1700)
        if (pendingReference && !data.jira_key && ++count < 8) timer = window.setTimeout(load, 4500)
      } catch (error) {
        if (!stopped) setError(explain(error))
      }
    }
    timer = window.setTimeout(load, 650)
    return () => { stopped = true; window.clearTimeout(timer) }
  }, [id, checking, pendingReference, retry])

  useEffect(() => {
    const area = messages.current
    if (area) area.scrollTop = area.scrollHeight
  }, [visible, history, thread?.messages.length, sending, checking])

  function select(value: Conversation | null) {
    setThread(value)
    setMessage("")
    setError("")
    setHistory(false)
    setGeneration(n => n + 1)
  }

  async function send(event: FormEvent) {
    event.preventDefault()
    if (sending || !canSend) return
    if (!message.trim()) { setError("Ceritakan kendala yang kamu alami."); return }
    const payload = {
      message: message.trim(), page, order_id: order || undefined, product_id: product?.id, reply_to: thread?.id,
    }
    setSending(true)
    setError("")
    try {
      const data = await api<Conversation>("help", state.csrf, {
        ...payload, request_id: requestId({ generation, ...payload }),
      })
      select(data)
    } catch (error) {
      if (error instanceof ApiError && [401, 403].includes(error.status)) refresh()
      setError(explain(error))
    } finally {
      setSending(false)
    }
  }

  return (
    <>
      <button className="help-launcher" onClick={() => open("help")} data-testid="help" aria-label="Laporkan kendala situs">
        <Tara size={38} mood={checking ? "thinking" : "idle"} /><span>Laporkan kendala situs</span>
      </button>
      {visible && (
        <Drawer title={history ? "Riwayat laporan" : "Laporkan kendala situs"} className="help" onClose={() => open(null)}>
          <div className="chat-tools">
            {history ? (
              <button onClick={() => setHistory(false)}><ArrowLeftIcon /> Kembali</button>
            ) : (
              <button disabled={sending} onClick={() => setHistory(true)} data-testid="help-history">
                <ClockCounterClockwiseIcon /> Riwayat
              </button>
            )}
            {(thread || history) && <button disabled={sending} onClick={() => select(null)} data-testid="help-new"><PlusIcon /> Laporan baru</button>}
          </div>
          {history ? <History select={select} /> : (
            <>
              <div className="chat-place">
                <span>{context}</span>
                {thread && <span data-testid="help-status">{statuses[thread.status]}</span>}
              </div>
              <div className="messages" ref={messages} role="log" tabIndex={0} aria-label="Isi laporan dan tanggapan">
                {!thread ? (
                  <div className="chat-intro">
                    <Tara mood="wave" size={96} />
                    <h3>Saya Tara, asisten IT.</h3>
                    <p>{prompts[page]}</p>
                  </div>
                ) : (
                  <>
                    {thread.messages.map((entry, i) => (
                      <div key={i} className={"message " + entry.author} data-testid={"message-" + entry.author}>
                        {entry.author === "tara" && <Tara mood={resolved && i === thread.messages.length - 1 ? "success" : "idle"} size={40} />}
                        <p><span className="sr-only">{entry.author === "tara" ? "Tara. " : "Kamu. "}</span>{entry.text}</p>
                      </div>
                    ))}
                    {thread.jira_key && <p className="small muted">Nomor laporan {thread.jira_key}</p>}
                    {checking && <div className="message status"><Tara mood="thinking" size={40} /> Tara sedang memeriksa…</div>}
                  </>
                )}
              </div>
              <ErrorText message={error} retry={checking || pendingReference ? () => { setError(""); setRetry(n => n + 1) } : undefined} />
              {error.includes("Panduan belanja") && (
                <button className="link" onClick={() => {
                  open(null)
                  window.requestAnimationFrame(() => {
                    const guide = document.querySelector<HTMLDetailsElement>("#store-guide")
                    if (!guide) return
                    guide.open = true
                    guide.querySelector("summary")?.focus()
                    guide.scrollIntoView({ block: "center" })
                  })
                }}>Buka panduan belanja</button>
              )}
              {canSend ? (
                <form onSubmit={send} className="composer">
                  <label htmlFor="help-message">{thread ? "Keterangan tambahan" : "Apa yang bermasalah?"}
                    <span aria-hidden="true">{message.length}/800</span>
                  </label>
                  <div>
                    <textarea id="help-message" data-testid="help-input" rows={2} maxLength={800}
                      placeholder={thread ? "Tulis jawabanmu…" : "Misalnya, tombolnya tidak bisa ditekan."} value={message}
                      onChange={e => { setMessage(e.target.value); setError("") }} readOnly={sending}
                      onKeyDown={event => {
                        if (!event.nativeEvent.isComposing && event.key === "Enter" && !event.shiftKey) {
                          event.preventDefault()
                          event.currentTarget.form?.requestSubmit()
                        }
                      }} />
                    <button type="submit" className="icon-button" aria-label={thread ? "Kirim keterangan" : "Kirim laporan"} disabled={sending} data-testid="help-submit">
                      <PaperPlaneTiltIcon />
                    </button>
                  </div>
                  <p>{sending ? "Mengirim laporan…" : "Jangan sertakan kata sandi atau data pribadi."}</p>
                </form>
              ) : !checking && order ? (
                <a className="button chat-action" href={"#pesanan/" + order} onClick={() => open(null)}>Lihat pesanan</a>
              ) : null}
            </>
          )}
        </Drawer>
      )}
    </>
  )
}
