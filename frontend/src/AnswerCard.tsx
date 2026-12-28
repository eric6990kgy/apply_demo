import type { Answer, Citation } from './api'

const REFUSED_TITLE = {
  forecast: ['無法回答預測類問題', 'Forecasts are not available'],
  advice: ['無法提供投資建議', 'Investment advice is not available'],
  undisclosed: ['僅能回答已公開資訊', 'Public information only'],
}
// 不是正常回答的類型，用文字標籤說明，不靠顏色區分
const TYPE_TAG: Record<string, [string, string]> = {
  not_published: ['尚未公布', 'Not published yet'],
  not_found: ['查無資料', 'Not found'],
  out_of_scope: ['超出範圍', 'Out of scope'],
}

/** 依這次的回答建議下一步。月營收與股利沒有季比較，不建議。 */
export function followUps(a: Answer): string[] {
  const f = a.figures[0]
  if (a.type !== 'metric' || !f || f.metric.startsWith('monthly') || f.metric === 'cash_dividend') return []
  const zh = a.lang === 'zh'
  const out: string[] = []
  if (a.figures.length === 1) {
    // 新聞稿沒有去年同期的完整數字，等財報公開後才建議年比較
    if (a.citations[0]?.doc_type !== 'press_release') out.push(zh ? '跟去年同期比呢？' : 'How does that compare with last year?')
    out.push(zh ? '跟上一季比呢？' : 'What about versus last quarter?')
  }
  if (/revenue|margin/.test(f.metric)) out.push(zh ? '為什麼？' : 'Why?')
  return out
}

/** 這個回答用到、可以在原文裡劃線的數字。財報以千元表示，新聞稿以億元表示，兩種都找。 */
export function marksFor(a: Answer, c: Citation): string[] {
  const out: string[] = []
  for (const f of a.figures) {
    const n = f.display.match(/\d[\d,.]*/)?.[0]
    if (f.unit === '百萬元') out.push(Math.round(f.value * 1000).toLocaleString('en-US'), Math.round(f.value).toLocaleString('en-US'))
    if (n) out.push(n)
  }
  // 只取帶小數點的數字，整數（年份、項次）容易劃錯地方
  for (const p of a.points) if (p.citations.includes(c.id)) out.push(...(p.text.match(/\d[\d,]*\.\d+/g) ?? []))
  return out
}

/** 把「7.15 元」拆成數字與單位，單位用 neon。 */
function Display({ text }: { text: string }) {
  const m = text.match(/^(.*\d)(\D*)$/)
  return <b>{m ? <>{m[1]}<em>{m[2].trim()}</em></> : text}</b>
}

export function AnswerCard({ a, onSource, active }: { a: Answer; onSource: (c: Citation) => void; active?: Citation }) {
  const L = (zh: string, en: string) => (a.lang === 'zh' ? zh : en)
  const tag = a.refused ? REFUSED_TITLE[a.refusal_reason ?? 'undisclosed'] : TYPE_TAG[a.type]
  return (
    <div className={`a ${a.type}`}>
      {a.interpreted && <div className="interp">{L('理解為：', 'Understood as: ')}{a.interpreted}</div>}
      {a.figures.length > 0 && (
        <div className="figs">
          {a.figures.map(f => (
            <div key={f.metric + f.period} className="fig"><Display text={f.display} /><span>{f.label}<br />{f.period_label}</span></div>
          ))}
        </div>
      )}
      {tag && <div className={a.type === 'not_published' ? 'tag black' : 'tag'}>{L(tag[0], tag[1])}</div>}
      <p className={a.points.length ? 'lead' : ''}>{a.answer}</p>
      {a.points.length > 0 && (
        <ul className="points">
          {a.points.map((p, i) => (
            <li key={i}>
              {p.text}
              {p.citations.map(n => {
                const c = a.citations.find(x => x.id === n)
                return c && <button key={n} type="button" className="ref" aria-label={`${L('來源', 'Source')} ${n}：${c.title}`} onClick={() => onSource(c)}>{n}</button>
              })}
            </li>
          ))}
        </ul>
      )}
      {a.citations.length > 0 && (
        <ol className="notes" aria-label={L('來源', 'Sources')}>
          {a.citations.map(c => (
            <li key={c.doc_id + c.page}>
              <button type="button" aria-pressed={active?.doc_id === c.doc_id && active.page === c.page} onClick={() => onSource(c)}>
                <sup>{c.id}</sup><span>{c.title}</span><i>{c.page ? `p.${c.page}` : ''}{'　'}{c.published_at.slice(5).replace('-', '/')}</i>
              </button>
            </li>
          ))}
        </ol>
      )}
      {(a.cached || a.reviewed === false) && (
        <small>
          {a.cached && L('取自先前產生並複核過的回答。', 'Served from a previously reviewed answer. ')}
          {a.reviewed === false && L('第二模型複核暫時無法使用，請自行核對來源。', 'Second-model review was unavailable; please check the sources.')}
        </small>
      )}
    </div>
  )
}
