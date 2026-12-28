import type { EventItem } from './api'

const START = Date.UTC(2026, 0, 1)
const DAY = 86400000
const TOTAL = 364
const LANES = ['新聞稿', '財報', '法說會', '股東會', '月營收']

const toIdx = (d: string) => Math.round((Date.parse(d + 'T00:00:00Z') - START) / DAY)
const fromIdx = (i: number) => new Date(START + i * DAY).toISOString().slice(0, 10)
const pct = (i: number) => `${(i / TOTAL) * 100}%`
const MONTHS = Array.from({ length: 12 }, (_, m) => ({ m: m + 1, i: toIdx(`2026-${String(m + 1).padStart(2, '0')}-01`) }))

type Props = { events: EventItem[]; asOf: string; onChange: (d: string) => void; maxDate: string }

/** 尚未公開的事件只顯示類型，不顯示標題，避免洩漏內容。 */
const label = (e: EventItem, asOf: string) => (e.date <= asOf ? e.title : `${e.type}（當時尚未公開）`)

/** 桌面版：一年的公告分布，可拖曳或點選。 */
export function Timeline({ events, asOf, onChange, maxDate }: Props) {
  const cur = toIdx(asOf)
  const max = toIdx(maxDate)
  return (
    <div className="tl-row">
      <div className="tl-names">{LANES.map((t, li) => <span key={t} style={{ top: 22 + li * 14 }}>{t}</span>)}</div>
      <div className="tl-track">
        {MONTHS.map(({ m, i }) => <div key={m} className="tl-month" style={{ left: pct(i) }}><span>{m}月</span></div>)}
        <div className="tl-future" style={{ left: pct(cur), right: 0 }} />
        {LANES.map((lane, li) => (
          <div key={lane} className="tl-lane" style={{ top: 22 + li * 14 }}>
            {events.filter(e => e.type === lane).map(e => {
              const i = toIdx(e.date)
              const text = `${e.date}　${label(e, asOf)}`
              return <button key={e.doc_id} type="button" className={`tl-dot ${i === cur ? 'now' : i < cur ? 'past' : 'future'}`}
                style={{ left: pct(i) }} title={text} aria-label={text} disabled={i > max} onClick={() => onChange(e.date)} />
            })}
          </div>
        ))}
        <div className="tl-cursor" style={{ left: pct(cur) }} />
        <input className="tl-range" type="range" min={0} max={max} value={cur} style={{ width: `calc(${pct(max)} + 16px)` }}
          onChange={e => onChange(fromIdx(Number(e.target.value)))} aria-label="切換資料截止日期" aria-valuetext={asOf} />
      </div>
    </div>
  )
}

/** 手機版：圓點太小不好點，改成由新到舊的清單，一列一個公告。 */
export function EventList({ events, asOf, onChange, maxDate }: Props) {
  const rows = events.filter(e => e.date <= maxDate).sort((a, b) => b.date.localeCompare(a.date))
  return (
    <ul className="ev">
      {rows.map(e => (
        <li key={e.doc_id}>
          <button type="button" className={e.date <= asOf ? '' : 'future'} aria-pressed={e.date === asOf} onClick={() => onChange(e.date)}>
            <span className="d">{e.date.slice(5).replace('-', '/')}</span>
            <span className="t">{e.date <= asOf && <small>{e.type}</small>}{label(e, asOf)}</span>
          </button>
        </li>
      ))}
    </ul>
  )
}
