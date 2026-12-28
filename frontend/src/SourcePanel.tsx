import { useEffect, useRef, useState } from 'react'
import { api } from './api'
import type { Citation, Source } from './api'
import { slash } from './DateBar'
import { Segmented, Sheet } from './ui'

type Props = { c: Citation; asOf: string; marks: string[]; mobile: boolean; onClose: () => void }

export function SourcePanel({ c, asOf, marks, mobile, onClose }: Props) {
  // 手機瀏覽器多半不能在頁面內顯示 PDF，所以直接看文字，PDF 另開分頁
  const [tab, setTab] = useState<'pdf' | 'text'>('text')
  const table = c.doc_type === 'monthly_revenue'
  const text = mobile || tab === 'text'
  const link = <a className="open" href={api.fileUrl(c, asOf)} target="_blank" rel="noreferrer">{table ? '開啟原始檔' : c.page ? `開啟 PDF 第 ${c.page} 頁` : '開啟 PDF'} ↗</a>
  const body = (
    <>
      <h3>{table ? c.title : <>{c.doc_id}<span className="neon">.pdf</span></>}</h3>
      <p className="meta">{!table && <>{c.title}<br /></>}公開日 {slash(c.published_at)}{c.page ? ` · 第 ${c.page} 頁` : ''}</p>
      {mobile && link}
      {table && <div className="placeholder">月營收數字取自研華官網「每月營收報告」表格。</div>}
      {!table && !mobile && <Segmented label="來源顯示方式" value={tab} onChange={setTab}
        options={[{ value: 'text', label: 'AI 讀到的文字' }, { value: 'pdf', label: 'PDF 原檔' }]} />}
      {!table && (text ? <PageText c={c} asOf={asOf} marks={marks} /> : <iframe title={`${c.title} 原檔`} src={api.fileUrl(c, asOf)} />)}
      {!mobile && link}
    </>
  )
  if (mobile) return <Sheet title="來源原文" onClose={onClose}>{body}</Sheet>
  return (
    <aside className="source" aria-label="來源原文">
      <div className="sheet-head"><span>來源原文</span><button type="button" className="ghost" onClick={onClose}>關閉</button></div>
      {body}
    </aside>
  )
}

/** 新聞稿是官網網頁轉的 PDF，第一頁開頭是選單；顯示時從標題開始，並去掉圖示字元。 */
function readable(text: string, c: Citation) {
  const lines = text.replace(/[\uE000-\uF8FF]/g, '').split('\n')
  const start = c.doc_type === 'press_release' ? lines.findIndex(l => l.trim().startsWith(c.title.slice(0, 8))) : -1
  return lines.slice(Math.max(0, start)).filter((l, i, all) => l.trim() || all[i - 1]?.trim()).join('\n')
}

/** 在第一個符合的數字上劃線。前後不能接其他數字，避免 7.15 劃到 17.15。 */
function Marked({ text, marks }: { text: string; marks: string[] }) {
  for (const m of marks) {
    const at = text.search(new RegExp(`(?<![\\d.,])${m.replaceAll('.', '\\.')}(?![\\d,]*\\d)`))
    if (at >= 0) return <>{text.slice(0, at)}<mark>{m}</mark>{text.slice(at + m.length)}</>
  }
  return <>{text}</>
}

function PageText({ c, asOf, marks }: { c: Citation; asOf: string; marks: string[] }) {
  const box = useRef<HTMLPreElement>(null)
  const [src, setSrc] = useState<Source | null>(null)
  const [failed, setFailed] = useState(!c.page)
  useEffect(() => {
    let live = true
    if (c.page) api.source(c, asOf).then(s => live && setSrc(s)).catch(() => live && setFailed(true))
    return () => { live = false }
  }, [c, asOf])
  useEffect(() => {
    const m = box.current?.querySelector('mark')
    if (m && box.current) box.current.scrollTop = m.offsetTop - box.current.clientHeight / 3
  }, [src])
  return <pre ref={box} className="srctext" tabIndex={0}>{failed ? '這一頁的文字無法載入，請改看 PDF 原檔。' : src ? <Marked text={readable(src.text, c)} marks={marks} /> : '載入中…'}</pre>
}
