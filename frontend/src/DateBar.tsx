import { useState } from 'react'
import type { Corpus, EventItem } from './api'
import { EventList, Timeline } from './Timeline'
import { Count, Sheet } from './ui'

type Props = {
  events: EventItem[]; asOf: string; onChange: (d: string) => void; corpus: Corpus | null; maxDate: string
  mobile: boolean; open: boolean; setOpen: (v: boolean) => void
}

export const slash = (d: string) => d.replaceAll('-', '/')

export function DateBar({ events, asOf, onChange, corpus, maxDate, mobile, open, setOpen }: Props) {
  const [sheet, setSheet] = useState(false)
  // 幾個最能看出差別的日期，依 data/raw 的揭露時程挑選
  const presets = [
    { d: maxDate, t: '最新' }, { d: '2026-10-28', t: 'Q3 公布前一天' },
    { d: '2026-07-30', t: 'Q2 公布前一天' }, { d: '2026-05-29', t: '股東會當天' },
  ]
  const facts = corpus && (
    <>
      可用 <b><Count value={corpus.documents} /></b> 份文件
      {corpus.latest_quarter && <> · 最新財報 <b>{corpus.latest_quarter.slice(0, 4)} Q{corpus.latest_quarter.slice(-1)}</b></>}
      {corpus.latest_month && <> · 最新月營收 <b>{Number(corpus.latest_month.slice(5))} 月</b></>}
    </>
  )
  const picker = (
    <input type="date" aria-label="資料截至" value={asOf} min="2026-01-01" max={maxDate}
      onChange={e => e.target.value && onChange(e.target.value)} />
  )
  const chips = (
    <div className="chips" role="group" aria-label="常用日期">
      {presets.map(p => <button key={p.d} type="button" className={`chip ${p.d === asOf ? 'on' : ''}`} aria-pressed={p.d === asOf} onClick={() => onChange(p.d)}>{p.t}</button>)}
    </div>
  )

  if (mobile) {
    return (
      <>
        <button type="button" className="datebtn" aria-haspopup="dialog" onClick={() => setSheet(true)}>
          <span><span className="label">資料截至</span><strong>{slash(asOf)}</strong></span>
          <span className="facts">
            {corpus && <><Count value={corpus.documents} /> 份文件{corpus.latest_quarter && ` · ${corpus.latest_quarter.slice(0, 4)} Q${corpus.latest_quarter.slice(-1)}`}{corpus.latest_month && ` · ${Number(corpus.latest_month.slice(5))} 月營收`}</>}
          </span>
          <span className="more">換日期</span>
        </button>
        {sheet && (
          <Sheet title="換日期" onClose={() => setSheet(false)}>
            <p className="hint">選一天，回答就只用那天以前已公開的資料。</p>
            <div className="pick">{picker}</div>
            {chips}
            <p className="facts">{facts}</p>
            <div className="label">或選一則公告的日期</div>
            <EventList events={events} asOf={asOf} onChange={onChange} maxDate={maxDate} />
            <button type="button" className="done" onClick={e => e.currentTarget.closest('dialog')?.close()}>用 {slash(asOf)} 提問</button>
          </Sheet>
        )}
      </>
    )
  }
  return (
    <section className="datebar" aria-label="資料截止日期">
      <div className="db-row">
        <span className="label">資料截至</span>
        {picker}
        <span className="facts">{facts}</span>
        <button type="button" className="ghost" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? '收起時間軸 −' : '展開時間軸 +'}</button>
      </div>
      {open && (
        <div className="db-panel">
          <div className="db-help">{chips}<p className="hint">實心點當時已公開，空心點尚未公開。</p></div>
          <Timeline events={events} asOf={asOf} onChange={onChange} maxDate={maxDate} />
        </div>
      )}
    </section>
  )
}
