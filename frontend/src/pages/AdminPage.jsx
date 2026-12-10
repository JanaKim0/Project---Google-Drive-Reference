import { useEffect, useState } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { clearToken, getToken } from '../utils/auth.js'

import { API_URL } from '../config.js'

const SERVER_UNAVAILABLE_MESSAGE = 'Server trenutno nije dostupan. Pokušajte kasnije.'
const SESSION_EXPIRED_MESSAGE = 'Sesija je istekla. Prijavite se ponovo.'
const FORBIDDEN_MESSAGE = 'Nemate pristup ovoj stranici.'
const PAGE_SIZE = 20
const GB = 1024 ** 3
const STATUS_LABELS = {
  PENDING: 'Na čekanju',
  APPROVED: 'Odobren',
  REJECTED: 'Odbijen',
}
const STATUS_FILTERS = [
  { value: '', label: 'Svi' },
  { value: 'PENDING', label: 'Na čekanju' },
  { value: 'APPROVED', label: 'Odobreni' },
  { value: 'REJECTED', label: 'Odbijeni' },
]

function formatGb(bytes) {
  const value = bytes / GB
  if (value > 0 && value < 0.01) return '< 0.01 GB'
  return `${Number.isInteger(value) ? value : value.toFixed(2)} GB`
}

function formatDateTime(value) {
  if (!value) return '–'
  return new Date(value).toLocaleString('sr-Latn-RS', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

function buildUrl(tab, offset, statusFilter) {
  const params = new URLSearchParams({ limit: String(PAGE_SIZE), offset: String(offset) })
  if (tab === 'requests' && statusFilter) {
    params.set('status', statusFilter)
  }
  const path = tab === 'users' ? 'users' : 'quota-requests'
  return `${API_URL}/admin/${path}?${params}`
}

function AdminPage() {
  const navigate = useNavigate()
  const [token] = useState(() => getToken())
  const [tab, setTab] = useState('users')
  const [offset, setOffset] = useState(0)
  const [statusFilter, setStatusFilter] = useState('')
  const [result, setResult] = useState({ key: '', items: [], total: 0, error: '' })
  const [reloadKey, setReloadKey] = useState(0)
  const [resolvingId, setResolvingId] = useState(null)
  const [actionMessage, setActionMessage] = useState('')
  const [actionError, setActionError] = useState('')

  const requestKey = `${tab}:${offset}:${statusFilter}:${reloadKey}`
  const loading = result.key !== requestKey

  useEffect(() => {
    if (!token) return

    let active = true
    const key = `${tab}:${offset}:${statusFilter}:${reloadKey}`

    fetch(buildUrl(tab, offset, statusFilter), { headers: { Authorization: `Bearer ${token}` } })
      .then(async (response) => {
        if (!active) return

        if (response.status === 401) {
          clearToken()
          navigate('/login', { replace: true, state: { message: SESSION_EXPIRED_MESSAGE } })
          return
        }
        if (response.status === 403) {
          setResult({ key, items: [], total: 0, error: FORBIDDEN_MESSAGE })
          return
        }
        if (!response.ok) {
          const data = await response.json().catch(() => ({}))
          setResult({ key, items: [], total: 0, error: data.detail || SERVER_UNAVAILABLE_MESSAGE })
          return
        }

        const items = await response.json()
        const total = Number(response.headers.get('X-Total-Count')) || items.length
        if (active) {
          setResult({ key, items, total, error: '' })
        }
      })
      .catch(() => {
        if (active) {
          setResult({ key, items: [], total: 0, error: SERVER_UNAVAILABLE_MESSAGE })
        }
      })

    return () => {
      active = false
    }
  }, [token, tab, offset, statusFilter, reloadKey, navigate])

  if (!token) {
    return <Navigate to="/login" replace />
  }

    function clearActionMessages() {
    setActionMessage('')
    setActionError('')
  }

  function changeTab(nextTab) {
    setTab(nextTab)
    setOffset(0)
    clearActionMessages()
  }

  function changeStatusFilter(e) {
    setStatusFilter(e.target.value)
    setOffset(0)
    clearActionMessages()
  }

  async function resolveRequest(request, approve) {
    const owner = request.user_email
      ? `${request.user_first_name} ${request.user_last_name} (${request.user_email})`
      : 'obrisanog korisnika'
    const question = `${approve ? 'Odobriti' : 'Odbiti'} zahtev korisnika ${owner} za ${formatGb(request.requested_quota_bytes)}?`
    if (!window.confirm(question)) {
      return
    }

    clearActionMessages()
    setResolvingId(request.id)
    try {
      const response = await fetch(
        `${API_URL}/admin/quota-requests/${encodeURIComponent(request.id)}/${approve ? 'approve' : 'reject'}`,
        { method: 'POST', headers: { Authorization: `Bearer ${token}` } },
      )
      const data = await response.json().catch(() => ({}))

      if (response.status === 401) {
        clearToken()
        navigate('/login', { replace: true, state: { message: SESSION_EXPIRED_MESSAGE } })
        return
      }
      if (response.ok) {
        setActionMessage(approve ? 'Zahtev je odobren.' : 'Zahtev je odbijen.')
      } else {
        setActionError(data.detail || 'Rešavanje zahteva nije uspelo.')
      }
      if (response.ok || response.status === 404 || response.status === 409) {
        setReloadKey((key) => key + 1)
      }
    } catch {
      setActionError(SERVER_UNAVAILABLE_MESSAGE)
    } finally {
      setResolvingId(null)
    }
  }

  const errorMessage = loading ? '' : result.error
  const items = loading ? [] : result.items
  const firstItem = result.total === 0 ? 0 : offset + 1
  const lastItem = Math.min(offset + PAGE_SIZE, result.total)

  return (
    <div>
      <h2>Administracija</h2>

      <p>
        <button type="button" onClick={() => changeTab('users')} disabled={tab === 'users'}>
          Korisnici
        </button>{' '}
        <button type="button" onClick={() => changeTab('requests')} disabled={tab === 'requests'}>
          Zahtevi za kvotu
        </button>
      </p>

      {tab === 'requests' && (
        <p>
          <label htmlFor="statusFilter">Status: </label>
          <select id="statusFilter" value={statusFilter} onChange={changeStatusFilter}>
            {STATUS_FILTERS.map((filter) => (
              <option key={filter.value} value={filter.value}>
                {filter.label}
              </option>
            ))}
          </select>
        </p>
      )}

      {actionMessage && <p style={{ color: 'green' }}>{actionMessage}</p>}
      {actionError && <p style={{ color: 'red' }}>{actionError}</p>}
      {loading && <p>Učitavanje...</p>}
      {errorMessage && <p style={{ color: 'red' }}>{errorMessage}</p>}

      {!loading && !errorMessage && items.length === 0 && (
        <p>{tab === 'users' ? 'Nema korisnika.' : 'Nema zahteva.'}</p>
      )}

      {!loading && !errorMessage && items.length > 0 && tab === 'users' && (
        <div style={{ overflowX: 'auto' }}>
          <table className="drive-table">
            <thead>
              <tr>
                <th>Ime i prezime</th>
                <th>Imejl</th>
                <th>Uloga</th>
                <th>Potvrđen</th>
                <th>Zauzeće</th>
                <th>Registrovan</th>
              </tr>
            </thead>
            <tbody>
              {items.map((user) => (
                <tr key={user.id}>
                  <td>
                    {user.first_name} {user.last_name}
                  </td>
                  <td>{user.email}</td>
                  <td>{user.role === 'admin' ? 'Administrator' : 'Korisnik'}</td>
                  <td>{user.is_verified ? 'Da' : 'Ne'}</td>
                  <td>
                    {formatGb(user.used_bytes)} / {formatGb(user.quota_bytes)}{' '}
                    <progress value={user.used_bytes} max={user.quota_bytes || 1} />
                  </td>
                  <td>{formatDateTime(user.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {!loading && !errorMessage && items.length > 0 && tab === 'requests' && (
        <div style={{ overflowX: 'auto' }}>
          <table className="drive-table">
            <thead>
              <tr>
                <th>Podnet</th>
                <th>Korisnik</th>
                <th>Trenutna kvota</th>
                <th>Željena kvota</th>
                <th>Status</th>
                <th>Rešen</th>
                <th>Rešio</th>
                <th>Akcije</th>
              </tr>
            </thead>
            <tbody>
              {items.map((request) => (
                <tr key={request.id}>
                  <td>{formatDateTime(request.created_at)}</td>
                  <td>
                    {request.user_email
                      ? `${request.user_first_name} ${request.user_last_name} (${request.user_email})`
                      : 'Obrisan korisnik'}
                  </td>
                  <td>{formatGb(request.current_quota_bytes)}</td>
                  <td>{formatGb(request.requested_quota_bytes)}</td>
                  <td>{STATUS_LABELS[request.status] || request.status}</td>
                  <td>{formatDateTime(request.resolved_at)}</td>
                  <td>{request.resolved_by_email || '–'}</td>
                  <td>
                    {request.status === 'PENDING' ? (
                      <>
                        <button
                          type="button"
                          onClick={() => resolveRequest(request, true)}
                          disabled={resolvingId !== null}
                        >
                          Odobri
                        </button>{' '}
                        <button
                          type="button"
                          onClick={() => resolveRequest(request, false)}
                          disabled={resolvingId !== null}
                        >
                          Odbij
                        </button>
                      </>
                    ) : (
                      '–'
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {!loading && !errorMessage && result.total > 0 && (
        <p>
          {firstItem}–{lastItem} od {result.total}{' '}
          <button type="button" onClick={() => setOffset(offset - PAGE_SIZE)} disabled={offset === 0}>
            Prethodna
          </button>{' '}
          <button
            type="button"
            onClick={() => setOffset(offset + PAGE_SIZE)}
            disabled={offset + PAGE_SIZE >= result.total}
          >
            Sledeća
          </button>
        </p>
      )}

      <p>
        <Link to="/">Početna</Link>
      </p>
    </div>
  )
}

export default AdminPage
