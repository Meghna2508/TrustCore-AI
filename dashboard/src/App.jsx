import React, { useEffect, useState } from 'react'
import { API_URL } from './api.js'
import { useRoute } from './hooks.js'
import Decisions from './components/Decisions.jsx'
import DecisionDetail from './components/DecisionDetail.jsx'
import Escalations from './components/Escalations.jsx'
import Analytics from './components/Analytics.jsx'
import Security from './components/Security.jsx'
import Overview from './components/Overview.jsx'

function useTheme() {
  const [theme, setTheme] = useState(() => document.documentElement.dataset.theme || 'light')
  useEffect(() => {
    document.documentElement.dataset.theme = theme
    try { localStorage.setItem('tc-theme', theme) } catch { /* private mode */ }
  }, [theme])
  return [theme, () => setTheme((t) => (t === 'dark' ? 'light' : 'dark'))]
}

export default function App() {
  const parts = useRoute()
  const [theme, toggle] = useTheme()
  const section = parts[0] || 'overview'

  const link = (key, href, label) => (
    <a href={href} aria-current={section === key ? 'page' : undefined}>{label}</a>
  )

  let page
  if (section === 'overview') page = <Overview />
  else if (section === 'decisions' && parts[1]) page = <DecisionDetail id={parts[1]} />
  else if (section === 'decisions') page = <Decisions />
  else if (section === 'escalations') page = <Escalations />
  else if (section === 'security') page = <Security />
  else if (section === 'analytics') page = <Analytics />
  else page = <p>Page not found. <a href="#/">Go to the overview</a></p>

  return (
    <div className="shell">
      <header className="top">
        <div className="brand"><span className="logo" /><b>TrustCore AI</b><span className="mut">Decision control</span></div>
        <nav aria-label="Main">
          {link('overview', '#/', 'Overview')}
          {link('decisions', '#/decisions', 'Decisions')}
          {link('escalations', '#/escalations', 'Escalations')}
          {link('security', '#/security', 'Security')}
          {link('analytics', '#/analytics', 'Analytics')}
          <button className="btn" onClick={toggle} aria-label={`Switch to ${theme === 'dark' ? 'light' : 'dark'} mode`}>
            {theme === 'dark' ? 'Light mode' : 'Dark mode'}
          </button>
        </nav>
      </header>
      <main>{page}</main>
      <footer className="mut small">API: {API_URL} · Simulated data only, no real action is ever executed</footer>
    </div>
  )
}
