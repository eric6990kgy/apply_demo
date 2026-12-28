import { useEffect, useState } from 'react'
import type { CSSProperties } from 'react'
import type { EventItem, Period, Series } from './api'

const START = Date.UTC(2026, 0, 1)
const DAY = 86400000
const YEAR = 365
const LANES = ['新聞稿', '財報', '法說會', '股東會', '月營收']

const toIdx = (d: string) => Math.round((Date.parse(d + 'T00:00:00Z') - START) / DAY)
const fromIdx = (i: number) => new Date(START + i * DAY).toISOString().slice(0, 10)
const pct = (i: number) => `${(i / YEAR) * 100}%`
export const md = (d: string) => `${Number(d.slice(5, 7))}/${Number(d.slice(8))}`
export const isOut = (p: Period, asOf: string) => p.value !== null && p.released !== null && p.released <= asOf
export const latest = (list: Period[], asOf: string) => list.filter(p => isOut(p, asOf)).at(-1)

const span = (from: number, to: number): CSSProperties => ({ left: pct(from), width: pct(to - from) })
const monthStart = (m: number) => (m > 12 ? YEAR : toIdx(`2026-${String(m).padStart(2, '0')}-01`))

/** 還沒公開的數字用塗黑蓋住，公布日一到就揭開。塗黑的高度固定，不透露數字大小。 */
function Cover({ p, asOf }: { p: Period; asOf: string }) {
  return <span className={`cover ${isOut(p, asOf) ? 'off' : ''}`} aria-hidden="true">{p.released ? <><b>{md(p.released)}</b><i>公布</i></> : <i>未公布</i>}</span>
}

type Props = { series: Series; events: EventItem[]; asOf: string; onChange: (d: string) => void; maxDate: string }

export function Ledger({ series, events, asOf, onChange, maxDate, intro }: Props & { intro?: boolean }) {
  // 開場時由左到右依序揭開一次，之後就只跟著日期變
  const [playing, setPlaying] = useState(!!intro)
  useEffect(() => {
    const id = setTimeout(() => setPlaying(false), 1300)
    return () => clearTimeout(id)
  }, [])
  const [tip, setTip] = useState<EventItem | null>(null)
  const cur = toIdx(asOf)
  const max = toIdx(maxDate)
  const top = Math.max(...series.months.map(p => p.value ?? 0)) * 1.16
  const lastMonth = latest(series.months, asOf)
  const lastQuarter = latest(series.quarters, asOf)
  const days = [...new Set(events.map(e => e.date))].filter(d => d <= maxDate).sort()
  const prev = days.filter(d => d < asOf).at(-1)
  const next = days.find(d => d > asOf)
  const recent = events.filter(e => e.date <= asOf).sort((a, b) => a.date.localeCompare(b.date)).at(-1)

  return (
    <figure className={`ledger ${playing ? 'intro' : ''}`}>
      <div className="lg-nav">
        <button type="button" disabled={!prev} onClick={() => prev && onChange(prev)}>← 上一則公告</button>
        <button type="button" disabled={!next} onClick={() => next && onChange(next)}>下一則公告 →</button>
        <p>{recent ? <><b>{md(recent.date)}</b> {recent.title}</> : '這一天之前還沒有收錄公告'}</p>
      </div>
      <div className="lg-plot">
        {series.months.map((p, k) => {
          const on = isOut(p, asOf)
          return (
            <div key={p.period} className={`lg-col ${p === lastMonth ? 'now' : ''}`} style={{ ...span(monthStart(k + 1), monthStart(k + 2)), '--k': k } as CSSProperties}>
              <div className="lg-area">
                {on && <div className="lg-bar" style={{ height: `${((p.value ?? 0) / top) * 100}%` }}><b>{((p.value ?? 0) / 100).toFixed(1)}</b></div>}
                <Cover p={p} asOf={asOf} />
              </div>
              <span className="lg-m">{k + 1}<i> 月</i></span>
            </div>
          )
        })}
        {series.quarters.filter(p => p.period.startsWith('2026')).map((p, k) => (
          <div key={p.period} className={`lg-q ${p === lastQuarter ? 'now' : ''}`} style={{ ...span(monthStart(k * 3 + 1), monthStart(k * 3 + 4)), '--k': k * 3 + 2 } as CSSProperties}>
            <span>Q{k + 1}<i> EPS</i></span>
            <strong>{isOut(p, asOf) && <>{p.value?.toFixed(2)}<i> 元</i></>}<Cover p={p} asOf={asOf} /></strong>
          </div>
        ))}
        {LANES.map((lane, k) => (
          <div key={lane} className="lg-lane" style={{ top: `calc(var(--bar) + ${82 + k * 16}px)` }}>
            <span>{lane}</span>
            {events.filter(e => e.type === lane && e.date <= maxDate).map(e => {
              const out = e.date <= asOf
              const text = `${md(e.date)} ${out ? e.title : `${e.type}（當時尚未公開）`}`
              return <button key={e.doc_id} type="button" className={e.date === asOf ? 'now' : out ? '' : 'future'}
                style={{ left: pct(toIdx(e.date)) }} aria-label={text} onClick={() => onChange(e.date)}
                onMouseEnter={() => setTip(e)} onMouseLeave={() => setTip(null)} onFocus={() => setTip(e)} onBlur={() => setTip(null)} />
            })}
            {tip?.type === lane && (
              <div className={`tip ${toIdx(tip.date) > YEAR / 2 ? 'left' : ''}`} style={{ '--x': pct(toIdx(tip.date)) } as CSSProperties} aria-hidden="true">
                <small>{tip.date.replaceAll('-', '/')}　{tip.type}</small>
                <b>{tip.date <= asOf ? tip.title : '這一天還沒公開，內容先不顯示'}</b>
                <small>{tip.date === asOf ? '目前就在這天' : '點一下，回到這天'}</small>
              </div>
            )}
          </div>
        ))}
        <input type="range" min={0} max={max} value={cur} style={{ width: `calc(${pct(max)} + 16px)` }}
          onChange={e => onChange(fromIdx(Number(e.target.value)))} aria-label="拖動日期" aria-valuetext={asOf} />
        <div className={`lg-head ${cur > 285 ? 'flip' : ''}`} style={{ left: pct(cur) }}><span>◂ {md(asOf)} ▸</span></div>
        <div className="lg-line" style={{ left: pct(cur) }} />
      </div>
      <figcaption>
        長條為研華 2026 年每月營收（億元），下排為各季每股盈餘<span className="wide">，圓點是公告日期，可以直接點</span>。蓋住的是那天還沒公開的數字。資料來源：研華官網每月營收報告、新聞稿與合併財報。
      </figcaption>
    </figure>
  )
}

/** 手機換日期用的公告清單，由新到舊。尚未公開的只顯示類型，避免標題洩漏內容。 */
export function EventList({ events, asOf, onChange, maxDate }: Omit<Props, 'series'>) {
  const rows = events.filter(e => e.date <= maxDate).sort((a, b) => b.date.localeCompare(a.date))
  return (
    <ul className="ev">
      {rows.map(e => (
        <li key={e.doc_id}>
          <button type="button" className={e.date <= asOf ? '' : 'future'} aria-pressed={e.date === asOf} onClick={() => onChange(e.date)}>
            <span className="d">{e.date.slice(5).replace('-', '/')}</span>
            <span className="t">{e.date <= asOf ? <><small>{e.type}</small>{e.title}</> : `${e.type}（當時尚未公開）`}</span>
          </button>
        </li>
      ))}
    </ul>
  )
}
