import type { Corpus, EventItem, Series } from './api'
import { isOut, latest, Ledger, md } from './Ledger'

const QUESTIONS: { q: string; how: string; date?: string }[] = [
  { q: '最新一季 EPS 是多少？', how: '回到 10/28，公布前一天', date: '2026-10-28' },
  { q: '最新一季 EPS 是多少？', how: '回到 10/29，公布當天', date: '2026-10-29' },
  { q: 'Q3 毛利率為什麼下滑？', how: '讀法說會逐字稿' },
  { q: '第三季營收年增率？', how: '查財報數字' },
  { q: '幫我總結最近一次股東會', how: '讀新聞稿與議事錄' },
  { q: '今年配多少股利？', how: '查股東會資料' },
]
const ZH = ['一', '二', '三', '四']
const quarter = (p: string) => `第${ZH[Number(p.slice(-1)) - 1]}季`

type Props = {
  series: Series | null; events: EventItem[]; asOf: string; onChange: (d: string) => void
  maxDate: string; corpus: Corpus | null; onAsk: (q: string, date?: string) => void
}

export function Opening({ series, events, asOf, onChange, maxDate, corpus, onAsk }: Props) {
  const eps = series && latest(series.quarters, asOf)
  const next = series?.quarters.find(p => !isOut(p, asOf))
  const wait = next?.released ? Math.round((Date.parse(next.released) - Date.parse(asOf)) / 86400000) : null
  return (
    <div className="opening">
      <h2>
        <span>站在 <input type="date" aria-label="資料截至" value={asOf} min="2026-01-01" max={maxDate}
          onChange={e => e.target.value && onChange(e.target.value)} />，</span>
        <span>{eps
          ? <>研華最新的 EPS 是 <em key={eps.period}>{eps.value?.toFixed(2)}</em> 元。</>
          : <>研華還沒公布去年第四季的 EPS。</>}</span>
      </h2>
      <p className="sub">
        {eps && <>這是{eps.period.startsWith('2025') ? '去年' : ''}{quarter(eps.period)}的數字。</>}
        {next && (wait
          ? <>{quarter(next.period)}{wait === 1 ? '隔天才公布' : `還要等 ${wait} 天，${next.released && md(next.released)} 才公布`}。</>
          : <>{quarter(next.period)}還沒公布。</>)}
        {corpus && <> 這一天能引用的文件有 {corpus.documents} 份，回答只會用這些。</>}
      </p>
      {series && <Ledger series={series} events={events} asOf={asOf} onChange={onChange} maxDate={maxDate} intro />}
      <h3>可以這樣問</h3>
      <ul className="asks">
        {QUESTIONS.map(x => (
          <li key={x.q + (x.date ?? '')}>
            <button type="button" onClick={() => onAsk(x.q, x.date)}><b>{x.q}</b><span>{x.how}</span></button>
          </li>
        ))}
      </ul>
    </div>
  )
}
