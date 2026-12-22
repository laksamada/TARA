import { useState } from "react"
import { api, type Audit, type Page } from "./api"
import { useData } from "./data"
import { Button, Empty, ErrorText, Failed, Loading, Old, useAction } from "./ui"

const day = new Intl.DateTimeFormat("id-ID", { weekday: "long", day: "numeric", month: "long" })
const hour = new Intl.DateTimeFormat("id-ID", { hour: "2-digit", minute: "2-digit" })

export function ActivityPage() {
  const list = useData<Page<Audit>>("activity", signal => api.activity(null, signal))
  const [older, setOlder] = useState<Page<Audit> | null>(null)
  const { busy, error, run } = useAction()
  const items = [...list.data?.items ?? [], ...older?.items ?? []]
  const next = older ? older.next : list.data?.next ?? null
  const days = Map.groupBy(items, item => day.format(new Date(item.at)))
  return (
    <div className="page narrow">
      <header className="page-head"><h1>Aktivitas</h1>
        <p>Siapa mengubah apa di organisasi ini. Catatan ini tidak bisa diubah atau dihapus dari Tara.</p>
        {list.data && <Old error={list.error} />}
      </header>
      {list.loading && <Loading rows={6} label="Memuat aktivitas" />}
      {!list.data && list.error && <Failed error={list.error} retry={() => void list.refresh()} />}
      {list.data && !items.length && <Empty title="Belum ada aktivitas">Perubahan pada situs, tim, dan usulan akan tercatat di sini.</Empty>}
      {[...days].map(([name, entries]) => (
        <section key={name} className="audit-day"><h2>{name}</h2>
          <ul className="audit">
            {entries.map((item, index) => (
              <li key={index}><time dateTime={item.at}>{hour.format(new Date(item.at))}</time>
                <div><p>{item.detail || item.action}</p><p className="hint">{item.actor} <code>{item.target}</code></p></div></li>
            ))}
          </ul>
        </section>
      ))}
      <ErrorText>{error}</ErrorText>
      {next && <Button type="button" kind="plain" busy={busy} onClick={() => void run(async () => {
        const page = await api.activity(next)
        setOlder({ items: [...older?.items ?? [], ...page.items], next: page.next })
      })}>Tampilkan yang lebih lama</Button>}
    </div>
  )
}
