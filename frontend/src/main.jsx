import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import './index.css'
import App from './App.jsx'
import { getSessionNotice, loadSession } from './utils/auth.js'

loadSession().finally(() => {
  if (getSessionNotice() && window.location.pathname !== '/login') {
    window.history.replaceState(null, '', '/login')
  }

  createRoot(document.getElementById('root')).render(
    <StrictMode>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </StrictMode>,
  )
})
