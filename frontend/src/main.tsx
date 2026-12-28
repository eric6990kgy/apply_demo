import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'
import { Admin } from './Admin.tsx'
import { useTheme } from './theme.ts'
import { useHash } from './ui.tsx'

/** 問答頁保持掛載，切到後台再回來時對話還在。 */
export function Root() {
  const admin = useHash() === '#admin'
  const [theme, setTheme] = useTheme()
  return <>
    <div hidden={admin} style={{ height: '100%' }}><App theme={theme} setTheme={setTheme} /></div>
    {admin && <Admin theme={theme} setTheme={setTheme} />}
  </>
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Root />
  </StrictMode>,
)
