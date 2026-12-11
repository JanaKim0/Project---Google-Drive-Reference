import { useEffect, useState } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { clearToken, getToken } from '../utils/auth.js'

import { API_URL } from '../config.js'

const SERVER_UNAVAILABLE_MESSAGE = 'Server trenutno nije dostupan. Pokušajte kasnije.'
const SESSION_EXPIRED_MESSAGE = 'Sesija je istekla. Prijavite se ponovo.'
const GB = 1024 ** 3
const STATUS_LABELS = {
  PENDING: 'Na čekanju',
  APPROVED: 'Odobren',
  REJECTED: 'Odbijen',
}

function formatGb(bytes) {
  const value = bytes / GB
  return `${Number.isInteger(value) ? value : value.toFixed(2)} GB`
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

function validateRequestedGb(value, quota, maxQuotaBytes) {
  const text = value.trim()
  if (!text) return 'Željena kvota je obavezna.'
  if (!/^\d+$/.test(text)) return 'Unesite ceo broj gigabajta.'
  const bytes = Number(text) * GB
  if (quota && bytes <= quota.quota_bytes) return 'Željena kvota mora biti veća od trenutne.'
  if (maxQuotaBytes && bytes > maxQuotaBytes) {
    return `Najveća kvota koja se može zatražiti je ${formatGb(maxQuotaBytes)}.`
  }
  return ''
}

function QuotaPage() {
  const navigate = useNavigate()
  const [token] = useState(() => getToken())
  const [quota, setQuota] = useState(null)
  const [requests, setRequests] = useState([])
  const [maxQuotaBytes, setMaxQuotaBytes] = useState(0)
  const [loaded, setLoaded] = useState(false)
  const [loadError, setLoadError] = useState('')
  const [reloadKey, setReloadKey] = useState(0)
  const [requestedGb, setRequestedGb] = useState('')
  const [fieldError, setFieldError] = useState('')
  const [errorMessage, setErrorMessage] = useState('')
  const [infoMessage, setInfoMessage] = useState('')
  const [sending, setSending] = useState(false)

  useEffect(() => {
    if (!token) return

    let active = true
    const headers = { Authorization: `Bearer ${token}` }

    Promise.all([
      fetch(`${API_URL}/users/me/quota`, { headers }),
      fetch(`${API_URL}/users/me/quota-requests`, { headers }),
    ])
      .then(async ([quotaResponse, requestsResponse]) => {
        if (!active) return

        if (quotaResponse.status === 401 || requestsResponse.status === 401) {
          clearToken()
          navigate('/login', { replace: true, state: { message: SESSION_EXPIRED_MESSAGE } })
          return
        }
        if (!quotaResponse.ok || !requestsResponse.ok) {
          const failedResponse = quotaResponse.ok ? requestsResponse : quotaResponse
          const data = await failedResponse.json().catch(() => ({}))
          setLoadError(data.detail || SERVER_UNAVAILABLE_MESSAGE)
          setLoaded(true)
          return
        }

        const quotaData = await quotaResponse.json()
        const requestsData = await requestsResponse.json()
        if (active) {
          setQuota(quotaData)
          setRequests(requestsData.requests)
          setMaxQuotaBytes(requestsData.max_quota_bytes)
          setLoadError('')
          setLoaded(true)
        }
      })
      .catch(() => {
        if (active) {
          setLoadError(SERVER_UNAVAILABLE_MESSAGE)
          setLoaded(true)
        }
      })

    return () => {
      active = false
    }
  }, [token, reloadKey, navigate])

  if (!token) {
    return <Navigate to="/login" replace />
  }

  const pendingRequest = requests.find((request) => request.status === 'PENDING')
  const atMaxQuota = Boolean(quota && maxQuotaBytes && quota.quota_bytes >= maxQuotaBytes)

  async function handleSubmit(e) {
    e.preventDefault()
    setErrorMessage('')
    setInfoMessage('')

    const validationError = validateRequestedGb(requestedGb, quota, maxQuotaBytes)
    setFieldError(validationError)
    if (validationError) {
      return
    }

    setSending(true)
    try {
      const response = await fetch(`${API_URL}/users/me/quota-requests`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
        body: JSON.stringify({ requested_quota_bytes: Number(requestedGb.trim()) * GB }),
      })
      const data = await response.json().catch(() => ({}))

      if (response.status === 401) {
        clearToken()
        navigate('/login', { replace: true, state: { message: SESSION_EXPIRED_MESSAGE } })
        return
      }
      if (response.ok) {
        setRequestedGb('')
        setInfoMessage('Zahtev je poslat i čeka na odobrenje.')
        setReloadKey((key) => key + 1)
        return
      }
      if (response.status === 409) {
        setReloadKey((key) => key + 1)
      }
      setFieldError(data.errors?.requested_quota_bytes || '')
      setErrorMessage(data.detail || 'Slanje zahteva nije uspelo.')
    } catch {
      setErrorMessage(SERVER_UNAVAILABLE_MESSAGE)
    } finally {
      setSending(false)
    }
  }

  return (
    <div>
      <h2>Kvota skladišta</h2>

      {!loaded && <p>Učitavanje...</p>}
      {loadError && <p style={{ color: 'red' }}>{loadError}</p>}

      {quota && (
        <p>
          Iskorišćeno {formatGb(quota.used_bytes)} od {formatGb(quota.quota_bytes)}{' '}
          <progress value={quota.used_bytes} max={quota.quota_bytes || 1} />
        </p>
      )}

      {infoMessage && <p style={{ color: 'green' }}>{infoMessage}</p>}

      {loaded && !loadError && (pendingRequest ? (
        <p>
          Vaš zahtev za {formatGb(pendingRequest.requested_quota_bytes)} čeka na odobrenje.
        </p>
      ) : atMaxQuota ? (
        <p>Već imate najveću kvotu koja se može zatražiti ({formatGb(maxQuotaBytes)}).</p>
      ) : (
        <form onSubmit={handleSubmit} noValidate>
          <h3>Zahtev za povećanje kvote</h3>
          <div>
            <label htmlFor="requestedGb">Željena kvota (GB)</label>
            <div>
              <input
                id="requestedGb"
                name="requestedGb"
                inputMode="numeric"
                value={requestedGb}
                onChange={(e) => setRequestedGb(e.target.value.replace(/\D/g, '').slice(0, 6))}
              />
            </div>
            {maxQuotaBytes > 0 && <p>Najviše {formatGb(maxQuotaBytes)}.</p>}
            {fieldError && <p style={{ color: 'red' }}>{fieldError}</p>}
          </div>

          {errorMessage && <p style={{ color: 'red' }}>{errorMessage}</p>}

          <button type="submit" disabled={sending}>
            {sending ? 'Slanje...' : 'Pošalji zahtev'}
          </button>
        </form>
      ))}

      {requests.length > 0 && (
        <>
          <h3>Moji zahtevi</h3>
          <table className="drive-table">
            <thead>
              <tr>
                <th>Podnet</th>
                <th>Trenutna kvota</th>
                <th>Željena kvota</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {requests.map((request) => (
                <tr key={request.id}>
                  <td>{formatDateTime(request.created_at)}</td>
                  <td>{formatGb(request.current_quota_bytes)}</td>
                  <td>{formatGb(request.requested_quota_bytes)}</td>
                  <td>{STATUS_LABELS[request.status] || request.status}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}

      <p>
        <Link to="/drive">Moj disk</Link> | <Link to="/">Početna</Link>
      </p>
    </div>
  )
}

export default QuotaPage
