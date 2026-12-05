import { useEffect, useRef, useState } from 'react'
import { Link, Navigate, useNavigate, useParams } from 'react-router-dom'
import { clearToken, getToken } from '../utils/auth.js'

const API_URL = import.meta.env.VITE_API_URL
const FILES_API_URL = import.meta.env.VITE_FILES_API_URL
const SERVER_UNAVAILABLE_MESSAGE = 'Server trenutno nije dostupan. Pokušajte kasnije.'
const SESSION_EXPIRED_MESSAGE = 'Sesija je istekla. Prijavite se ponovo.'
const FORBIDDEN_NAME_CHARS = /[/\\]/

function validateFolderName(name) {
  const value = name.trim()
  if (!value) return 'Naziv foldera je obavezan.'
  if (value.length > 255) return 'Naziv foldera može imati najviše 255 karaktera.'
  if (FORBIDDEN_NAME_CHARS.test(value)) return 'Naziv foldera ne sme sadržati znakove / i \\.'
  if (/^\.+$/.test(value)) return 'Naziv foldera nije dozvoljen.'
  return ''
}

function formatSize(bytes) {
  if (bytes < 1024) return `${bytes} B`
  const units = ['KB', 'MB', 'GB', 'TB']
  let value = bytes / 1024
  let unitIndex = 0
  while (value >= 1024 && unitIndex < units.length - 1) {
    value /= 1024
    unitIndex += 1
  }
  return `${value.toFixed(1)} ${units[unitIndex]}`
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

function usagePercent(quota) {
  if (!quota.quota_bytes) return 100
  return Math.min(100, Math.round((quota.used_bytes / quota.quota_bytes) * 100))
}

function sendFile(url, token, file, onProgress) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open('POST', url)
    xhr.setRequestHeader('Authorization', `Bearer ${token}`)
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) {
        onProgress(Math.round((e.loaded / e.total) * 100))
      }
    }
    xhr.onload = () => {
      let data
      try {
        data = JSON.parse(xhr.responseText)
      } catch {
        data = {}
      }
      resolve({ status: xhr.status, data })
    }
    xhr.onerror = () => reject(new Error('Network error'))

    const formData = new FormData()
    formData.append('file', file)
    xhr.send(formData)
  })
}

function DrivePage() {
  const navigate = useNavigate()
  const { folderId = 'root' } = useParams()
  const [token] = useState(() => getToken())
  const [reloadKey, setReloadKey] = useState(0)
  const [result, setResult] = useState({ key: null, items: [], path: [], error: '' })
  const [newName, setNewName] = useState('')
  const [nameError, setNameError] = useState('')
  const [creating, setCreating] = useState(false)
  const fileInputRef = useRef(null)
  const [selectedFile, setSelectedFile] = useState(null)
  const [uploadProgress, setUploadProgress] = useState(null)
  const [uploadMessage, setUploadMessage] = useState('')
  const [uploadError, setUploadError] = useState('')
  const [quota, setQuota] = useState(null)
  const versionInputRef = useRef(null)
  const [versionTarget, setVersionTarget] = useState(null)
  const [versionProgress, setVersionProgress] = useState(null)
  const [versionMessage, setVersionMessage] = useState('')
  const [versionError, setVersionError] = useState('')

  const requestKey = `${folderId}:${reloadKey}`
  const loading = result.key !== requestKey
  const errorMessage = loading ? '' : result.error
  const uploading = uploadProgress !== null
  const versionUploading = versionProgress !== null
  const busy = uploading || versionUploading

  useEffect(() => {
    if (!token) return

    let active = true
    const key = `${folderId}:${reloadKey}`
    const headers = { Authorization: `Bearer ${token}` }
    const id = encodeURIComponent(folderId)

    Promise.all([
      fetch(`${FILES_API_URL}/folders/${id}/content`, { headers }),
      fetch(`${FILES_API_URL}/folders/${id}/path`, { headers }),
    ])
      .then(async ([contentResponse, pathResponse]) => {
        if (!active) return

        if (contentResponse.status === 401 || pathResponse.status === 401) {
          clearToken()
          navigate('/login', { replace: true, state: { message: SESSION_EXPIRED_MESSAGE } })
          return
        }
        if (!contentResponse.ok || !pathResponse.ok) {
          const data = await contentResponse.json().catch(() => ({}))
          setResult({ key, items: [], path: [], error: data.detail || SERVER_UNAVAILABLE_MESSAGE })
          return
        }

        const items = await contentResponse.json()
        const path = await pathResponse.json()
        if (active) {
          setResult({ key, items, path, error: '' })
        }
      })
      .catch(() => {
        if (active) {
          setResult({ key, items: [], path: [], error: SERVER_UNAVAILABLE_MESSAGE })
        }
      })

    return () => {
      active = false
    }
  }, [token, folderId, reloadKey, navigate])

  useEffect(() => {
    if (!token) return

    let active = true
    fetch(`${API_URL}/users/me/quota`, { headers: { Authorization: `Bearer ${token}` } })
      .then((response) => (response.ok ? response.json() : null))
      .then((data) => {
        if (active && data) {
          setQuota(data)
        }
      })
      .catch(() => null)

    return () => {
      active = false
    }
  }, [token, reloadKey])

  if (!token) {
    return <Navigate to="/login" replace />
  }

  async function handleCreateFolder(e) {
    e.preventDefault()

    const validationError = validateFolderName(newName)
    setNameError(validationError)
    if (validationError) return

    setCreating(true)
    try {
      const response = await fetch(`${FILES_API_URL}/folders`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          name: newName.trim(),
          parent_id: folderId === 'root' ? null : folderId,
        }),
      })
      const data = await response.json().catch(() => ({}))

      if (response.status === 401) {
        clearToken()
        navigate('/login', { replace: true, state: { message: SESSION_EXPIRED_MESSAGE } })
        return
      }
      if (!response.ok) {
        setNameError(data.errors?.name || data.detail || 'Kreiranje foldera nije uspelo.')
        return
      }

      setNewName('')
      setReloadKey((current) => current + 1)
    } catch {
      setNameError(SERVER_UNAVAILABLE_MESSAGE)
    } finally {
      setCreating(false)
    }
  }

  function handleFileChange(e) {
    setSelectedFile(e.target.files[0] || null)
    setUploadError('')
    setUploadMessage('')
  }

  async function handleUpload(e) {
    e.preventDefault()
    setUploadError('')
    setUploadMessage('')

    if (!selectedFile) {
      setUploadError('Izaberite datoteku.')
      return
    }
    if (quota && selectedFile.size > quota.available_bytes) {
      setUploadError(
        `Nemate dovoljno slobodnog prostora za ovu datoteku. Slobodno: ${formatSize(quota.available_bytes)}.`,
      )
      return
    }

    setUploadProgress(0)
    try {
      const { status, data } = await sendFile(
        `${FILES_API_URL}/folders/${encodeURIComponent(folderId)}/files`,
        token,
        selectedFile,
        setUploadProgress,
      )

      if (status === 401) {
        clearToken()
        navigate('/login', { replace: true, state: { message: SESSION_EXPIRED_MESSAGE } })
        return
      }
      if (status !== 201) {
        setUploadError(data.errors?.file || data.detail || 'Otpremanje datoteke nije uspelo.')
        if (status === 507) {
          setReloadKey((current) => current + 1)
        }
        return
      }

      setUploadMessage(`Datoteka „${data.name}“ je otpremljena.`)
      setSelectedFile(null)
      if (fileInputRef.current) {
        fileInputRef.current.value = ''
      }
      setReloadKey((current) => current + 1)
    } catch {
      setUploadError(SERVER_UNAVAILABLE_MESSAGE)
    } finally {
      setUploadProgress(null)
    }
  }

  function handleVersionClick(item) {
    setVersionTarget(item)
    setVersionMessage('')
    setVersionError('')
    if (versionInputRef.current) {
      versionInputRef.current.value = ''
      versionInputRef.current.click()
    }
  }

  async function handleVersionFileChange(e) {
    const file = e.target.files[0]
    const target = versionTarget
    if (!file || !target) return

    const sizeDifference = file.size - (target.size || 0)
    if (quota && sizeDifference > quota.available_bytes) {
      setVersionError(
        `Nemate dovoljno slobodnog prostora za novu verziju datoteke „${target.name}“. Slobodno: ${formatSize(quota.available_bytes)}.`,
      )
      setVersionTarget(null)
      return
    }

    setVersionProgress(0)
    try {
      const { status, data } = await sendFile(
        `${FILES_API_URL}/files/${encodeURIComponent(target.id)}/versions`,
        token,
        file,
        setVersionProgress,
      )

      if (status === 401) {
        clearToken()
        navigate('/login', { replace: true, state: { message: SESSION_EXPIRED_MESSAGE } })
        return
      }
      if (status !== 200) {
        setVersionError(data.detail || 'Otpremanje nove verzije nije uspelo.')
        if (status === 507 || status === 404) {
          setReloadKey((current) => current + 1)
        }
        return
      }

      setVersionMessage(`Nova verzija datoteke „${data.name}“ je otpremljena (verzija ${data.version}).`)
      setReloadKey((current) => current + 1)
    } catch {
      setVersionError(SERVER_UNAVAILABLE_MESSAGE)
    } finally {
      setVersionProgress(null)
      setVersionTarget(null)
      if (versionInputRef.current) {
        versionInputRef.current.value = ''
      }
    }
  }

  return (
    <div>
      <h2>Moj disk</h2>

      {quota && (
        <p>
          Iskorišćeno {formatSize(quota.used_bytes)} od {formatSize(quota.quota_bytes)}{' '}
          <progress value={quota.used_bytes} max={quota.quota_bytes || 1} /> {usagePercent(quota)}%
        </p>
      )}

      <nav>
        <Link to="/drive">Moj disk</Link>
        {result.path.map((folder) => (
          <span key={folder.id}>
            {' / '}
            <Link to={`/drive/${folder.id}`}>{folder.name}</Link>
          </span>
        ))}
      </nav>

      <form onSubmit={handleCreateFolder} noValidate>
        <input
          aria-label="Naziv novog foldera"
          placeholder="Naziv novog foldera"
          value={newName}
          onChange={(e) => setNewName(e.target.value)}
          maxLength={255}
        />
        <button type="submit" disabled={creating || loading || Boolean(errorMessage)}>
          {creating ? 'Kreiranje...' : 'Novi folder'}
        </button>
        {nameError && <p style={{ color: 'red' }}>{nameError}</p>}
      </form>

      <form onSubmit={handleUpload} noValidate>
        <input
          ref={fileInputRef}
          type="file"
          aria-label="Datoteka za otpremanje"
          onChange={handleFileChange}
          disabled={busy}
        />
        <button type="submit" disabled={busy || loading || Boolean(errorMessage)}>
          {uploading ? 'Otpremanje...' : 'Otpremi'}
        </button>
        {uploading && <p>Otpremanje... {uploadProgress}%</p>}
        {uploadMessage && <p style={{ color: 'green' }}>{uploadMessage}</p>}
        {uploadError && <p style={{ color: 'red' }}>{uploadError}</p>}
      </form>

      {loading && <p>Učitavanje...</p>}
      {errorMessage && (
        <p style={{ color: 'red' }}>
          {errorMessage} <Link to="/drive">Nazad na Moj disk</Link>
        </p>
      )}

      {!loading && !errorMessage && result.items.length === 0 && <p>Folder je prazan.</p>}

      {!loading && !errorMessage && result.items.length > 0 && (
        <ul>
          {result.items.map((item) => (
            <li key={item.id}>
              {item.type === 'folder' ? (
                <Link to={`/drive/${item.id}`}>📁 {item.name}</Link>
              ) : (
                <span>
                  📄 {item.name}
                  {item.size != null && ` — ${formatSize(item.size)}`}
                  {` · izmenjeno ${formatDateTime(item.updated_at)} `}
                  {versionUploading && versionTarget?.id === item.id ? (
                    <span>Otpremanje nove verzije... {versionProgress}%</span>
                  ) : (
                    <button type="button" onClick={() => handleVersionClick(item)} disabled={busy}>
                      Nova verzija
                    </button>
                  )}
                </span>
              )}
            </li>
          ))}
        </ul>
      )}

      <input
        ref={versionInputRef}
        type="file"
        hidden
        aria-label="Nova verzija datoteke"
        onChange={handleVersionFileChange}
      />
      {versionMessage && <p style={{ color: 'green' }}>{versionMessage}</p>}
      {versionError && <p style={{ color: 'red' }}>{versionError}</p>}

      <p>
        <Link to="/">Nazad na početnu</Link>
      </p>
    </div>
  )
}

export default DrivePage