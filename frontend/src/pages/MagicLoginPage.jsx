import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { saveToken } from '../utils/auth.js'

import { API_URL } from '../config.js'
const SERVER_UNAVAILABLE_MESSAGE = 'Server trenutno nije dostupan. Pokušajte kasnije.'

function MagicLoginPage() {
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const [token] = useState(() => searchParams.get('token') || '')
  const [status, setStatus] = useState(token ? 'loading' : 'error')
  const [message, setMessage] = useState(token ? '' : 'Link za prijavu nije ispravan.')
  const [passwordExpired, setPasswordExpired] = useState(false)
  const requestSent = useRef(false)

  useEffect(() => {
    if (searchParams.has('token')) {
      navigate('/magic-login', { replace: true })
    }
  }, [searchParams, navigate])

  useEffect(() => {
    if (!token || requestSent.current) {
      return
    }
    requestSent.current = true

    fetch(`${API_URL}/login/magic-link/verify`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ token }),
    })
      .then(async (response) => {
        const data = await response.json().catch(() => ({}))
        if (response.ok) {
          await saveToken(data.access_token, data.expires_in)
          navigate('/', { replace: true })
          return
        }
        setStatus('error')
        setMessage(data.detail || 'Prijava nije uspela.')
        setPasswordExpired(data.code === 'PASSWORD_EXPIRED')
      })
      .catch(() => {
        setStatus('error')
        setMessage(SERVER_UNAVAILABLE_MESSAGE)
      })
  }, [token, navigate])

  return (
    <div>
      <h2>Prijava putem linka</h2>
      {status === 'loading' && <p>Prijavljivanje...</p>}
      {status === 'error' && (
        <>
          <p style={{ color: 'red' }}>{message}</p>
          <p>
            {passwordExpired ? (
              <Link to="/forgot-password">Postavite novu lozinku</Link>
            ) : (
              <Link to="/magic-link">Zatražite novi link</Link>
            )}
          </p>
          <p>
            <Link to="/login">Nazad na prijavu</Link>
          </p>
        </>
      )}
    </div>
  )
}

export default MagicLoginPage