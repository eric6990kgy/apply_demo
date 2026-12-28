import { useEffect, useState } from 'react'

export type Theme = 'dark' | 'light'
const KEY = 'theme'
const system = matchMedia('(prefers-color-scheme: light)')

function saved(): Theme | null {
  try {
    const v = localStorage.getItem(KEY)
    return v === 'dark' || v === 'light' ? v : null
  } catch { return null }
}

/** 預設跟隨系統；使用者手動選過就記住。首次繪製前的設定在 index.html，避免閃一下。 */
export function useTheme(): [Theme, (t: Theme) => void] {
  const [picked, setPicked] = useState<Theme | null>(saved)
  const [light, setLight] = useState(system.matches)
  const theme = picked ?? (light ? 'light' : 'dark')

  useEffect(() => {
    const onChange = () => setLight(system.matches)
    system.addEventListener('change', onChange)
    return () => system.removeEventListener('change', onChange)
  }, [])
  useEffect(() => { document.documentElement.dataset.theme = theme }, [theme])

  return [theme, t => {
    setPicked(t)
    try { localStorage.setItem(KEY, t) } catch { /* 無痕模式可能不能存，仍可切換 */ }
  }]
}
