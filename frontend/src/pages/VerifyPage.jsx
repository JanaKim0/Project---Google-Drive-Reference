import { useEffect, useRef, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'

import { API_URL } from '../config.js'
import { tokenFromHash } from '../utils/linkToken.js'

function VerifyPage() {
  const location = useLocation()
  const navigate = useNavigate()
  const [token] = useState(() => tokenFromHash(location.hash))
  const [status, setStatus] = useState(token ? 'loading' : 'error')
  const [message, setMessage] = useState(token ? '' : 'Link za potvrdu nije ispravan.')
  const requestSent = useRef(false)

  useEffect(() => {
    if (location.hash) {
      navigate('/verify', { replace: true })
    }
  }, [location.hash, navigate])

  useEffect(() => {
    if (!token || requestSent.current) {
      return
    }
    requestSent.current = true

    fetch(`${API_URL}/verify`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ token }),
    })
      .then(async (response) => {
        const data = await response.json()
        if (response.ok) {
          setStatus('success')
          setMessage(data.message)
        } else {
          setStatus('error')
          setMessage(data.detail || 'Potvrda naloga nije uspela.')
        }
      })
      .catch(() => {
        setStatus('error')
        setMessage('Server trenutno nije dostupan. Pokušajte kasnije.')
      })
  }, [token])

  return (
    <div>
      <h2>Potvrda naloga</h2>
      {status === 'loading' && <p>Potvrđujemo nalog...</p>}
      {status === 'success' && <p style={{ color: 'green' }}>{message}</p>}
      {status === 'error' && <p style={{ color: 'red' }}>{message}</p>}
      {status !== 'loading' && <Link to="/">Nazad na početnu</Link>}
    </div>
  )
}

export default VerifyPage