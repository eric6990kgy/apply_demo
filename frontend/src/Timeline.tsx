import { useMemo } from 'react'
import type { Corpus, EventItem } from './api'

const START = new Date('2026-01-01T00:00:00')
const END = new Date('2026-12-31T00:00:00')
const DAY = 86400000
const TOTAL = Math.round((END.getTime() - START.getTime()) / DAY)

const LANES = ['新聞稿', '財報', '法說會', '股東會', '月營收']

const toIdx = (d: string) => Math.round((new Date(d + 'T00:00:00').getTime() - START.getTime()) / DAY)
const fromIdx = (i: number) => new Date(START.getTime() + i * DAY).toISOString().slice(0, 10)
const pct = (i: number) => `${(i / TOTAL) * 100}%`

type Props = { events: EventItem[]; asOf: string; onChange: (d: string) => void; corpus: Corpus | null; maxDate: string }

export function Timeline({ events, asOf, onChange, corpus, maxDate }: Props) {
  const cur = toIdx(asOf)
  const max = toIdx(maxDate)
  const months = useMemo(() => Array.from({ length: 12 }, (_, m) => ({ m: m + 1, i: toIdx(`2026-${String(m + 1).padStart(2, '0')}-01`) })), [])

  return (
    <section aria-label="資料截止日期">
      <div className="stats">
        <div className="stat">
          <div className="n">
            <input type="date" aria-label="資料截至" value={asOf} min="2026-01-01" max={maxDate} onChange={e => e.target.value && onChange(e.target.value)} />
          </div>
          <div className="label">As of</div><div className="zh">資料截至</div>
        </div>
        <div className="stat"><div className="n">{corpus?.documents ?? '—'}{corpus && <em>份</em>}</div><div className="label">Files</div><div className="zh">可用文件</div></div>
        <div className="stat"><div className="n">{corpus?.latest_quarter ? <>{corpus.latest_quarter.slice(0, 4)}<em>Q{corpus.latest_quarter.slice(-1)}</em></> : '—'}</div><div className="label">Latest quarter</div><div className="zh">最新季度</div></div>
        <div className="stat"><div className="n">{corpus?.latest_month ? <>{Number(corpus.latest_month.slice(5))}<em>月</em></> : '—'}</div><div className="label">Latest month</div><div className="zh">最新月營收</div></div>
      </div>

      <div className="timeline">
        <div className="tl-row">
          <div className="tl-names">{LANES.map((t, li) => <span key={t} style={{ top: 22 + li * 14 }}>{t}</span>)}</div>
          <div className="tl-track">
            {months.map(({ m, i }) => (
              <div key={m} className="tl-month" style={{ left: pct(i) }}><span>{m}月</span></div>
            ))}
            <div className="tl-future" style={{ left: pct(cur), right: 0 }} />
            {LANES.map((lane, li) => (
              <div key={lane} className="tl-lane" style={{ top: 22 + li * 14 }}>
                {events.filter(e => e.type === lane).map(e => {
                  const i = toIdx(e.date)
                  const text = `${e.date}　${i <= cur ? e.title : `${e.type}（尚未公開）`}`
                  return <button key={e.doc_id} className={`tl-dot ${i === cur ? 'now' : i < cur ? 'past' : 'future'}`}
                    style={{ left: pct(i) }} title={text} aria-label={text} disabled={i > max} onClick={() => onChange(e.date)} />
                })}
              </div>
            ))}
            <div className="tl-cursor" style={{ left: pct(cur) }} />
            <input className="tl-range" type="range" min={0} max={max} value={cur} style={{ width: `calc(${pct(max)} + 16px)` }}
              onChange={e => onChange(fromIdx(Number(e.target.value)))} aria-label="切換資料截止日期" aria-valuetext={asOf} />
          </div>
        </div>
        <p className="tl-hint">拖曳方塊或點選事件換日期。實心點當時已公開，空心點尚未公開，不會用來回答。</p>
      </div>
    </section>
  )
}
