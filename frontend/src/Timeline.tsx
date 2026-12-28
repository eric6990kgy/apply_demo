import { useMemo } from 'react'
import type { Corpus, EventItem } from './api'

const START = new Date('2026-01-01T00:00:00')
const END = new Date('2026-12-31T00:00:00')
const DAY = 86400000
const TOTAL = Math.round((END.getTime() - START.getTime()) / DAY)

export const TYPE_COLOR: Record<string, string> = {
  '新聞稿': '#1f6feb', '財報': '#0b2545', '法說會': '#0f9d8a', '股東會': '#b26a00', '月營收': '#8a94a6',
}
const LANES = ['新聞稿', '財報', '法說會', '股東會', '月營收']

const toIdx = (d: string) => Math.round((new Date(d + 'T00:00:00').getTime() - START.getTime()) / DAY)
const fromIdx = (i: number) => new Date(START.getTime() + i * DAY).toISOString().slice(0, 10)
const pct = (i: number) => `${(i / TOTAL) * 100}%`

type Props = { events: EventItem[]; asOf: string; onChange: (d: string) => void; corpus: Corpus | null; maxDate: string }

export function Timeline({ events, asOf, onChange, corpus, maxDate }: Props) {
  const cur = toIdx(asOf)
  const max = toIdx(maxDate)
  const months = useMemo(() => Array.from({ length: 12 }, (_, m) => ({ m: m + 1, i: toIdx(`2026-${String(m + 1).padStart(2, '0')}-01`) })), [])
  const qLabel = (p: string | null) => (p ? `${p.slice(0, 4)} Q${p.slice(-1)}` : '—')

  return (
    <section className="timeline">
      <div className="tl-head">
        <div>
          <div className="eyebrow">資料截至</div>
          <div className="asof">
            <input type="date" value={asOf} min="2026-01-01" max={maxDate} onChange={e => e.target.value && onChange(e.target.value)} />
          </div>
        </div>
        <div className="stats">
          <div><b>{corpus?.documents ?? '—'}</b><span>份可用文件</span></div>
          <div><b>{qLabel(corpus?.latest_quarter ?? null)}</b><span>最新季度</span></div>
          <div><b>{corpus?.latest_month ? `${Number(corpus.latest_month.slice(5))} 月` : '—'}</b><span>最新月營收</span></div>
        </div>
        <div className="legend">
          {LANES.map(t => <span key={t}><i style={{ background: TYPE_COLOR[t] }} />{t}</span>)}
        </div>
      </div>

      <div className="tl-track">
        <div className="tl-future" style={{ left: pct(cur), width: `calc(100% - ${pct(cur)})` }} />
        {months.map(({ m, i }) => (
          <div key={m} className="tl-month" style={{ left: pct(i) }}><span>{m}月</span></div>
        ))}
        {LANES.map((lane, li) => (
          <div key={lane} className="tl-lane" style={{ top: 22 + li * 14 }}>
            {events.filter(e => e.type === lane).map(e => {
              const i = toIdx(e.date)
              return (
                <button key={e.doc_id} className={`tl-dot ${i <= cur ? 'past' : 'future'}`}
                  style={{ left: pct(i), background: TYPE_COLOR[lane] }}
                  title={`${e.date}　${i <= cur ? e.title : `${e.type}（尚未公開）`}`} onClick={() => onChange(e.date)} />
              )
            })}
          </div>
        ))}
        <div className="tl-cursor" style={{ left: pct(cur) }}><span style={cur > TOTAL * 0.94 ? { left: 'auto', right: 6 } : undefined}>{asOf.slice(5).replace('-', '/')}</span></div>
        <input className="tl-range" type="range" min={0} max={max} value={cur}
          onChange={e => onChange(fromIdx(Number(e.target.value)))} aria-label="切換資料截止日期" />
      </div>
      <p className="tl-hint">拖曳時間軸或點選事件，系統只會使用該日期以前已公開的資料回答。</p>
    </section>
  )
}
