import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { clearToken, getToken, logout } from '../utils/auth.js'

import { API_URL, NOTIFICATIONS_API_URL } from '../config.js'


function formatDateTime(value) {
  return new Date(value).toLocaleString('sr-Latn-RS', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

function HomePage() {
  const navigate = useNavigate()
  const [token, setToken] = useState(() => getToken())
  const [user, setUser] = useState(null)
  const [loggingOut, setLoggingOut] = useState(false)
  const [unreadCount, setUnreadCount] = useState(0)

  useEffect(() => {
    if (!token) {
      return
    }

    let active = true
    fetch(`${API_URL}/users/me`, { headers: { Authorization: `Bearer ${token}` } })
      .then(async (response) => {
        if (!active) {
          return
        }
        if (response.status === 401) {
          clearToken()
          setToken(null)
          return
        }
        if (response.ok) {
          setUser(await response.json())
        }
      })
      .catch(() => null)

    return () => {
      active = false
    }
  }, [token])

  useEffect(() => {
    if (!token) {
      return
    }

    let active = true
    fetch(`${NOTIFICATIONS_API_URL}/notifications?limit=100`, { headers: { Authorization: `Bearer ${token}` } })
      .then((response) => (response.ok ? response.json() : []))
      .then((notifications) => {
        if (active) {
          setUnreadCount(notifications.filter((notification) => !notification.is_read).length)
        }
      })
      .catch(() => null)

    return () => {
      active = false
    }
  }, [token])

  async function handleLogout() {
    setLoggingOut(true)
    await logout()
    navigate('/login', { replace: true, state: { message: 'Uspešno ste se odjavili.' } })
  }

  return (
    <div>
      <p>pocetna stranica cheeeeck</p>
      <p>welcome</p>
      {token ? (
        <>
          <p style={{ color: 'green' }}>
            {user ? `Zdravo, ${user.first_name}!` : 'Prijavljeni ste.'}
          </p>
          {user?.password_expires_at &&
            (user.password_expiry_warning ? (
              <p style={{ color: 'darkorange' }}>
                ⚠ Vaša lozinka ističe {formatDateTime(user.password_expires_at)}.{' '}
                <Link to="/change-password">Promenite lozinku</Link>
              </p>
            ) : (
              <p>Lozinka važi do {formatDateTime(user.password_expires_at)}.</p>
            ))}
          <p>
            <Link to="/drive">Moj disk</Link>
          </p>
          <p>
            <Link to="/quota">Kvota skladišta</Link>
          </p>
          <p>
            <Link to="/notifications">
              Notifikacije{unreadCount > 0 && ` (${unreadCount} ${unreadCount === 1 ? 'nova' : 'nove'})`}
            </Link>
          </p>
          <p>
            <Link to="/change-password">Promena lozinke</Link>
          </p>
          {user?.role === 'admin' && (
            <p>
              <Link to="/admin">Administracija</Link>
            </p>
          )}
          <button type="button" onClick={handleLogout} disabled={loggingOut}>
            {loggingOut ? 'Odjava...' : 'Odjavi se'}
          </button>
        </>
      ) : (
        <>
          <Link to="/register">Registracija</Link> | <Link to="/login">Prijava</Link>
        </>
      )}
    </div>
  )
}

export default HomePage