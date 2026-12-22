"use client"

import { useId, useState } from "react"
import { CalendarBlankIcon } from "@phosphor-icons/react"
import type { Day } from "@/lib/api"

const number = new Intl.NumberFormat("id-ID", { maximumFractionDigits: 1 })
const labels = { visits: "Kunjungan", orders: "Pesanan", rate: "Konversi" }
type Metric = keyof typeof labels

function measure(metric: Metric, visits: number, orders: number) {
  return metric === "rate" ? visits ? (orders / visits) * 100 : 0 : metric === "orders" ? orders : visits
}

export function Performance({ days }: { days: Day[] }) {
  const [metric, setMetric] = useState<Metric>("visits")
  const [index, setIndex] = useState(days.length - 1)
  const id = useId().replaceAll(":", "")
  const multiple = days.length > 1
  const visits = days.reduce((total, day) => total + day.visits, 0)
  const orders = days.reduce((total, day) => total + day.orders, 0)
  const data = days.map(day => measure(metric, day.visits, day.orders))
  const step = metric === "rate" ? 0.5 : metric === "visits" ? 250 : 10
  const tick = Math.max(step, Math.ceil(Math.max(...data) / (step * 4)) * step)
  const points = data.map((v, i) => ({ x: (i * 720) / Math.max(days.length - 1, 1), y: 200 - (v / tick) * 50 }))
  const curve = points.map(({ x, y }, i) => {
    if (!i) return "M0," + y
    const previous = points[i - 1]
    const span = (x - previous.x) * 0.42
    return "C" + [previous.x + span, previous.y, x - span, y, x, y].join(",")
  }).join(" ")
  const pos = { left: points[index].x / 7.2 + "%", top: points[index].y / 2 + "%" }
  const steps = Math.min(days.length - 1, 6)
  const ticks = Array.from({ length: steps + 1 }, (_, n) => Math.round(n * (days.length - 1) / (steps || 1)))
  const show = (value: number, type = metric) => number.format(value) + (type === "rate" ? "%" : "")
  return (
    <section className="performance" aria-label="Performa">
      <div className="stat-head">
        <h2>Performa harian</h2>
        <span><CalendarBlankIcon size={17} />{days[0].day}{multiple && " sampai " + days.at(-1)?.day}</span>
      </div>
      <div className="stat-choices" role="group" aria-label="Metrik">
        {(Object.keys(labels) as Metric[]).map(key => {
          const content = <>
            <span>{labels[key]}</span><strong>{show(measure(key, visits, orders), key)}</strong>
          </>
          return multiple
            ? <button key={key} aria-pressed={metric === key} onClick={() => setMetric(key)}>{content}</button>
            : <div key={key}>{content}</div>
        })}
      </div>
      {multiple && <div className="chart">
        <div className="chart-axis" aria-hidden="true">
          {[4, 3, 2, 1, 0].map(t => <span key={t} style={{ top: 25 * (4 - t) + "%" }}>{show(t * tick)}</span>)}
        </div>
        <div className="plot">
          <svg viewBox="0 0 720 200" preserveAspectRatio="none" width="720" height="200" aria-hidden="true">
            <defs>
              <linearGradient id={id} x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="var(--action)" stopOpacity=".2" />
                <stop offset="100%" stopColor="var(--action)" stopOpacity=".01" />
              </linearGradient>
            </defs>
            {[0, 50, 100, 150, 200].map(y => <line key={y} y1={y} y2={y} x1="0" x2="720" stroke="var(--hairline)" strokeDasharray={y === 200 ? undefined : "4 4"} vectorEffect="non-scaling-stroke" />)}
            <path fill={"url(#" + id + ")"} d={curve + "L720,200 L0,200Z"} />
            <path d={curve} fill="none" stroke="var(--action)" strokeWidth="3" strokeLinecap="round" vectorEffect="non-scaling-stroke" />
          </svg>
          <div aria-hidden="true" className="date-axis">
            {ticks.map((i, step) => (
              <span key={i} data-thin={steps > 3 && step % 2 !== 0 && step !== steps} style={{ left: points[i].x / 7.2 + "%" }}>
                {days[i].day}
              </span>
            ))}
          </div>
          <span className="chart-marker" style={pos} aria-hidden="true" />
          <span className="chart-label" aria-hidden="true" style={{
            ...pos, transform: "translate(" + (points[index].x > 570 ? "-95%" : points[index].x < 150 ? "-5%" : "-50%") + ", -100%)",
          }}>
            {days[index].day} · {show(data[index])}
          </span>
          <input
            type="range" min="0" max={days.length - 1} step="1" value={index} aria-label={labels[metric] + " per hari"}
            aria-valuetext={days[index].day + ", " + show(data[index])}
            onChange={event => setIndex(event.target.valueAsNumber)}
            onPointerMove={event => {
              if (event.pointerType === "mouse" && !event.buttons) {
                const bounds = event.currentTarget.getBoundingClientRect()
                setIndex(Math.min(days.length - 1, Math.max(0, Math.round((event.clientX - bounds.left) / bounds.width * (days.length - 1)))))
              }
            }}
          />
        </div>
        <table className="sr-only">
          <caption>Data harian</caption>
          <thead><tr><th>Tanggal</th><th>Kunjungan</th><th>Pesanan</th><th>Konversi</th></tr></thead>
          <tbody>{days.map(day =>
            <tr key={day.day}><td>{day.day}</td><td>{day.visits}</td><td>{day.orders}</td><td>{show(measure("rate", day.visits, day.orders), "rate")}</td></tr>
          )}</tbody>
        </table>
      </div>}
    </section>
  )
}
