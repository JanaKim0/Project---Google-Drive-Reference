import { useEffect, useState } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { clearToken, getToken } from '../utils/auth.js'
import './NotificationsPage.css'

const NOTIFICATIONS_API_URL = import.meta.env.VITE_NOTIFICATIONS_API_URL
const SESSION_EXPIRED_MESSAGE = 'Sesija je istekla. Prijavite se ponovo.'
const SERVICE_UNAVAILABLE_MESSAGE = 'Servis za notifikacije trenutno nije dostupan. Pokušajte kasnije.'
const TYPE_ICONS = {
  SHARED_WITH_YOU: '🤝',
  FILE_ADDED_TO_SHARED_FOLDER: '📄',
  NEW_FILE_VERSION: '🔄',
}

function formatDateTime(value) {
  return new Date(value).toLocaleString('sr-Latn-RS', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

function NotificationsPage() {
  const navigate = useNavigate()
  const [token] = useState(() => getToken())
  const [result, setResult] = useState({ loading: true, items: [], error: '' })

  useEffect(() => {
    if (!token) return

    let active = true
    fetch(`${NOTIFICATIONS_API_URL}/notifications?limit=100`, {
      headers: { Authorization: `Bearer ${token}` },
    })
      .then(async (response) => {
        if (!active) return

        if (response.status === 401) {
          clearToken()
          navigate('/login', { replace: true, state: { message: SESSION_EXPIRED_MESSAGE } })
          return
        }
        if (!response.ok) {
          const data = await response.json().catch(() => ({}))
          setResult({ loading: false, items: [], error: data.detail || SERVICE_UNAVAILABLE_MESSAGE })
          return
        }

        const items = await response.json()
        if (active) {
          setResult({ loading: false, items, error: '' })
        }
      })
      .catch(() => {
        if (active) {
          setResult({ loading: false, items: [], error: SERVICE_UNAVAILABLE_MESSAGE })
        }
      })

    return () => {
      active = false
    }
  }, [token, navigate])

  if (!token) {
    return <Navigate to="/login" replace />
  }

  return (
    <div>
      <h2>Notifikacije</h2>

      {result.loading && <p>Učitavanje...</p>}
      {result.error && <p style={{ color: 'red' }}>{result.error}</p>}
      {!result.loading && !result.error && result.items.length === 0 && <p>Nemate notifikacija.</p>}

      {result.items.length > 0 && (
        <ul className="notifications-list">
          {result.items.map((notification) => (
            <li
              key={notification.id}
              className={notification.is_read ? 'notification' : 'notification notification-unread'}
            >
              <span className="notification-icon" aria-hidden="true">
                {TYPE_ICONS[notification.type] || '🔔'}
              </span>
              <div className="notification-body">
                <div>{notification.message}</div>
                <div className="notification-time">{formatDateTime(notification.created_at)}</div>
              </div>
              {!notification.is_read && <span className="notification-badge">Novo</span>}
            </li>
          ))}
        </ul>
      )}

      <p>
        <Link to="/">Nazad na početnu</Link>
      </p>
    </div>
  )
}

export default NotificationsPage