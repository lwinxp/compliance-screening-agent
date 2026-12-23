import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'
import { TelemetryPage } from './TelemetryPage.tsx'

// [ADR-4.10] Path-based SPA routing — no React Router, just pathname check
function Root() {
  const path = window.location.pathname
  if (path === '/telemetry') return <TelemetryPage />
  return <App />
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Root />
  </StrictMode>,
)
