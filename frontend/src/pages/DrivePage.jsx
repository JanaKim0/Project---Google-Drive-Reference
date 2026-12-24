import { useEffect, useRef, useState } from 'react'
import { Link, Navigate, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { clearToken, getToken } from '../utils/auth.js'
import { validateItemName } from '../utils/validation.js'

import { API_URL, FILES_API_URL } from '../config.js'

const SERVER_UNAVAILABLE_MESSAGE = 'Server trenutno nije dostupan. Pokušajte kasnije.'
const SESSION_EXPIRED_MESSAGE = 'Sesija je istekla. Prijavite se ponovo.'
const PAGE_SIZE = 50
const SORT_FIELDS = ['name', 'size', 'updated_at']
const SORT_ORDERS = ['asc', 'desc']
const SORTABLE_COLUMNS = [
  { field: 'name', label: 'Naziv' },
  { field: null, label: 'Tip' },
  { field: 'size', label: 'Veličina' },
  { field: 'updated_at', label: 'Izmenjeno' },
]

function fileExtension(name) {
  const dot = name.lastIndexOf('.')
  return dot > 0 ? name.slice(dot + 1).toLowerCase() : ''
}

function fileTypeError(name, allowedExtensions) {
  if (allowedExtensions.length === 0 || allowedExtensions.includes(fileExtension(name))) return ''
  return `Tip datoteke nije dozvoljen. Dozvoljeni tipovi: ${allowedExtensions.join(', ')}.`
}

async function sha256Hex(file) {
  const digest = await crypto.subtle.digest('SHA-256', await file.arrayBuffer())
  return Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, '0')).join('')
}

function selectBaseName(e, item) {
  const dot = item.type === 'file' ? item.name.lastIndexOf('.') : -1
  e.target.setSelectionRange(0, dot > 0 ? dot : e.target.value.length)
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

function typeLabel(item) {
  if (item.type === 'folder') return 'Folder'
  const contentType = item.content_type || ''
  if (contentType.startsWith('image/')) return 'Slika'
  if (contentType === 'application/pdf') return 'PDF'
  if (contentType.startsWith('text/')) return 'Tekst'
  if (contentType.startsWith('video/')) return 'Video'
  if (contentType.startsWith('audio/')) return 'Audio'
  if (/zip|rar|7z|tar|gzip/.test(contentType)) return 'Arhiva'
  if (/msword|officedocument|ms-excel|ms-powerpoint|opendocument/.test(contentType)) return 'Dokument'
  return 'Datoteka'
}

function contentUrl(folderId, sort, order, offset) {
  const params = new URLSearchParams({ sort, order, limit: String(PAGE_SIZE), offset: String(offset) })
  return `${FILES_API_URL}/folders/${encodeURIComponent(folderId)}/content?${params}`
}

function sendFile(url, token, file, sha256, onProgress) {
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
    formData.append('sha256', sha256)
    xhr.send(formData)
  })
}

function DrivePage() {
  const navigate = useNavigate()
  const { folderId = 'root' } = useParams()
  const [searchParams, setSearchParams] = useSearchParams()
  const sort = SORT_FIELDS.includes(searchParams.get('sort')) ? searchParams.get('sort') : 'name'
  const order = SORT_ORDERS.includes(searchParams.get('order')) ? searchParams.get('order') : 'asc'
  const query = searchParams.toString()
  const [token] = useState(() => getToken())
  const [reloadKey, setReloadKey] = useState(0)
  const [result, setResult] = useState({ key: null, items: [], total: 0, path: [], error: '' })
  const [loadingMore, setLoadingMore] = useState(false)
  const [loadMoreError, setLoadMoreError] = useState('')
  const [newName, setNewName] = useState('')
  const [nameError, setNameError] = useState('')
  const [creating, setCreating] = useState(false)
  const fileInputRef = useRef(null)
  const [selectedFile, setSelectedFile] = useState(null)
  const [uploadProgress, setUploadProgress] = useState(null)
  const [uploadMessage, setUploadMessage] = useState('')
  const [uploadError, setUploadError] = useState('')
  const [quota, setQuota] = useState(null)
  const [allowedExtensions, setAllowedExtensions] = useState([])
  const [hashing, setHashing] = useState(null)
  const versionInputRef = useRef(null)
  const [versionTarget, setVersionTarget] = useState(null)
  const [versionProgress, setVersionProgress] = useState(null)
  const [versionMessage, setVersionMessage] = useState('')
  const [versionError, setVersionError] = useState('')
  const [editingId, setEditingId] = useState(null)
  const [editName, setEditName] = useState('')
  const [renameError, setRenameError] = useState('')
  const [renameMessage, setRenameMessage] = useState('')
  const [renaming, setRenaming] = useState(false)
  const [integrityCheckingId, setIntegrityCheckingId] = useState(null)
  const [integrityResult, setIntegrityResult] = useState(null)

  const requestKey = `${folderId}:${sort}:${order}:${reloadKey}`
  const loading = result.key !== requestKey
  const errorMessage = loading ? '' : result.error
  const uploading = uploadProgress !== null
  const versionUploading = versionProgress !== null
  const busy = uploading || versionUploading || hashing !== null

  useEffect(() => {
    if (!token) return

    let active = true
    const key = `${folderId}:${sort}:${order}:${reloadKey}`
    const headers = { Authorization: `Bearer ${token}` }

    Promise.all([
      fetch(contentUrl(folderId, sort, order, 0), { headers }),
      fetch(`${FILES_API_URL}/folders/${encodeURIComponent(folderId)}/path`, { headers }),
    ])
      .then(async ([contentResponse, pathResponse]) => {
        if (!active) return

        if (contentResponse.status === 401 || pathResponse.status === 401) {
          clearToken()
          navigate('/login', { replace: true, state: { message: SESSION_EXPIRED_MESSAGE } })
          return
        }
        if (!contentResponse.ok || !pathResponse.ok) {
          const failedResponse = contentResponse.ok ? pathResponse : contentResponse
          const data = await failedResponse.json().catch(() => ({}))
          setResult({ key, items: [], total: 0, path: [], error: data.detail || SERVER_UNAVAILABLE_MESSAGE })
          return
        }

        const items = await contentResponse.json()
        const path = await pathResponse.json()
        const total = Number(contentResponse.headers.get('X-Total-Count')) || items.length
        if (active) {
          setResult({ key, items, total, path, error: '' })
        }
      })
      .catch(() => {
        if (active) {
          setResult({ key, items: [], total: 0, path: [], error: SERVER_UNAVAILABLE_MESSAGE })
        }
      })

    return () => {
      active = false
    }
  }, [token, folderId, sort, order, reloadKey, navigate])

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

  useEffect(() => {
    if (!token) return

    let active = true
    fetch(`${FILES_API_URL}/allowed-types`, { headers: { Authorization: `Bearer ${token}` } })
      .then((response) => (response.ok ? response.json() : null))
      .then((data) => {
        if (active && data) {
          setAllowedExtensions(data.extensions)
        }
      })
      .catch(() => null)

    return () => {
      active = false
    }
  }, [token])

  if (!token) {
    return <Navigate to="/login" replace />
  }

  function folderLink(id) {
    const path = id ? `/drive/${id}` : '/drive'
    return `${path}${query ? `?${query}` : ''}`
  }

  function handleSort(field) {
    const nextOrder = sort === field && order === 'asc' ? 'desc' : 'asc'
    setLoadMoreError('')
    setSearchParams({ sort: field, order: nextOrder })
  }

  async function handleLoadMore() {
    setLoadingMore(true)
    setLoadMoreError('')
    try {
      const response = await fetch(contentUrl(folderId, sort, order, result.items.length), {
        headers: { Authorization: `Bearer ${token}` },
      })

      if (response.status === 401) {
        clearToken()
        navigate('/login', { replace: true, state: { message: SESSION_EXPIRED_MESSAGE } })
        return
      }
      if (!response.ok) {
        const data = await response.json().catch(() => ({}))
        setLoadMoreError(data.detail || SERVER_UNAVAILABLE_MESSAGE)
        return
      }

      const more = await response.json()
      const total = Number(response.headers.get('X-Total-Count'))
      setResult((current) =>
        current.key === requestKey
          ? { ...current, items: [...current.items, ...more], total: total || current.total }
          : current,
      )
    } catch {
      setLoadMoreError(SERVER_UNAVAILABLE_MESSAGE)
    } finally {
      setLoadingMore(false)
    }
  }

  async function handleCreateFolder(e) {
    e.preventDefault()

    const validationError = validateItemName(newName, 'Naziv foldera')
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
    const fileNameError = validateItemName(selectedFile.name, 'Naziv datoteke')
    if (fileNameError) {
      setUploadError(fileNameError)
      return
    }
    const typeError = fileTypeError(selectedFile.name, allowedExtensions)
    if (typeError) {
      setUploadError(typeError)
      return
    }
    if (quota && selectedFile.size > quota.available_bytes) {
      setUploadError(
        `Nemate dovoljno slobodnog prostora za ovu datoteku. Slobodno: ${formatSize(quota.available_bytes)}.`,
      )
      return
    }

    setHashing('upload')
    try {
      const fileSha256 = await sha256Hex(selectedFile)
      setHashing(null)
      setUploadProgress(0)
      const { status, data } = await sendFile(
        `${FILES_API_URL}/folders/${encodeURIComponent(folderId)}/files`,
        token,
        selectedFile,
        fileSha256,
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
      setHashing(null)
      setUploadProgress(null)
    }
  }

  function handleVersionClick(item) {
    setVersionTarget(item)
    setVersionMessage('')
    setVersionError('')
    if (versionInputRef.current) {
      versionInputRef.current.value = ''
      versionInputRef.current.accept = `.${fileExtension(item.name)}`
      versionInputRef.current.click()
    }
  }

  async function handleVersionFileChange(e) {
    const file = e.target.files[0]
    const target = versionTarget
    if (!file || !target) return

    const targetExtension = fileExtension(target.name)
    if (fileExtension(file.name) !== targetExtension) {
      setVersionError(`Nova verzija mora biti istog tipa kao datoteka „${target.name}“ (.${targetExtension}).`)
      setVersionTarget(null)
      return
    }

    const sizeDifference = file.size - (target.size || 0)
    if (quota && sizeDifference > quota.available_bytes) {
      setVersionError(
        `Nemate dovoljno slobodnog prostora za novu verziju datoteke „${target.name}“. Slobodno: ${formatSize(quota.available_bytes)}.`,
      )
      setVersionTarget(null)
      return
    }

    setHashing('version')
    try {
      const fileSha256 = await sha256Hex(file)
      setHashing(null)
      setVersionProgress(0)
      const { status, data } = await sendFile(
        `${FILES_API_URL}/files/${encodeURIComponent(target.id)}/versions`,
        token,
        file,
        fileSha256,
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
      setHashing(null)
      setVersionProgress(null)
      setVersionTarget(null)
      if (versionInputRef.current) {
        versionInputRef.current.value = ''
      }
    }
  }

  async function handleIntegrityCheck(item) {
    setIntegrityResult(null)
    setIntegrityCheckingId(item.id)
    try {
      const response = await fetch(`${FILES_API_URL}/files/${encodeURIComponent(item.id)}/integrity`, {
        headers: { Authorization: `Bearer ${token}` },
      })
      if (response.status === 401) {
        clearToken()
        navigate('/login', { replace: true, state: { message: SESSION_EXPIRED_MESSAGE } })
        return
      }
      const data = await response.json().catch(() => ({}))
      if (!response.ok) {
        setIntegrityResult({ color: 'red', text: data.detail || 'Provera integriteta nije uspela.' })
      } else if (data.status === 'INTACT') {
        setIntegrityResult({ color: 'green', text: `Integritet datoteke „${item.name}“ je potvrđen.` })
      } else if (data.status === 'MODIFIED') {
        setIntegrityResult({ color: 'red', text: `Datoteka „${item.name}“ je izmenjena ili oštećena.` })
      } else {
        setIntegrityResult({ color: null, text: `Za datoteku „${item.name}“ nije sačuvana kontrolna suma.` })
      }
    } catch {
      setIntegrityResult({ color: 'red', text: SERVER_UNAVAILABLE_MESSAGE })
    } finally {
      setIntegrityCheckingId(null)
    }
  }

  function startRename(item) {
    setEditingId(item.id)
    setEditName(item.name)
    setRenameError('')
    setRenameMessage('')
  }

  function cancelRename() {
    setEditingId(null)
    setEditName('')
    setRenameError('')
  }

  async function saveRename(item) {
    const validationError = validateItemName(editName, 'Naziv')
    if (validationError) {
      setRenameError(validationError)
      return
    }
    if (item.type === 'file' && fileExtension(editName.trim()) !== fileExtension(item.name)) {
      setRenameError('Ekstenzija datoteke se ne može menjati.')
      return
    }

    const name = editName.trim()
    if (name === item.name) {
      cancelRename()
      return
    }

    setRenaming(true)
    setRenameError('')
    try {
      const response = await fetch(`${FILES_API_URL}/items/${encodeURIComponent(item.id)}`, {
        method: 'PATCH',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ name }),
      })
      const data = await response.json().catch(() => ({}))

      if (response.status === 401) {
        clearToken()
        navigate('/login', { replace: true, state: { message: SESSION_EXPIRED_MESSAGE } })
        return
      }
      if (response.status === 404) {
        setEditingId(null)
        setRenameError(data.detail || 'Stavka nije pronađena.')
        setReloadKey((current) => current + 1)
        return
      }
      if (!response.ok) {
        setRenameError(data.errors?.name || data.detail || 'Preimenovanje nije uspelo.')
        return
      }

      setEditingId(null)
      setEditName('')
      setRenameMessage(`Naziv je promenjen u „${data.name}“.`)
      setReloadKey((current) => current + 1)
    } catch {
      setRenameError(SERVER_UNAVAILABLE_MESSAGE)
    } finally {
      setRenaming(false)
    }
  }

  function handleRenameKeyDown(e, item) {
    if (e.key === 'Enter') {
      e.preventDefault()
      saveRename(item)
    } else if (e.key === 'Escape') {
      e.preventDefault()
      cancelRename()
    }
  }

  return (
    <div>
      <h2>Moj disk</h2>

      {quota && (
        <p>
          Iskorišćeno {formatSize(quota.used_bytes)} od {formatSize(quota.quota_bytes)}{' '}
          <progress value={quota.used_bytes} max={quota.quota_bytes || 1} /> {usagePercent(quota)}%{' '}
          <Link to="/quota">Zatražite više prostora</Link>
        </p>
      )}

      <nav>
        <Link to={folderLink(null)}>Moj disk</Link>
        {result.path.map((folder) => (
          <span key={folder.id}>
            {' / '}
            <Link to={folderLink(folder.id)}>{folder.name}</Link>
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
          accept={allowedExtensions.map((extension) => `.${extension}`).join(',')}
          onChange={handleFileChange}
          disabled={busy}
        />
        <button type="submit" disabled={busy || loading || Boolean(errorMessage)}>
          {uploading ? 'Otpremanje...' : 'Otpremi'}
        </button>
        {allowedExtensions.length > 0 && <p>Dozvoljeni tipovi: {allowedExtensions.join(', ')}</p>}
        {hashing === 'upload' && <p>Računanje kontrolne sume...</p>}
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
        <>
          <table className="drive-table">
            <thead>
              <tr>
                {SORTABLE_COLUMNS.map((column) => (
                  <th
                    key={column.label}
                    aria-sort={
                      column.field && column.field === sort
                        ? order === 'asc'
                          ? 'ascending'
                          : 'descending'
                        : undefined
                    }
                  >
                    {column.field ? (
                      <button type="button" onClick={() => handleSort(column.field)}>
                        {column.label}
                        {column.field === sort && (order === 'asc' ? ' ▲' : ' ▼')}
                      </button>
                    ) : (
                      column.label
                    )}
                  </th>
                ))}
                <th aria-label="Akcije" />
              </tr>
            </thead>
            <tbody>
              {result.items.map((item) => (
                <tr key={item.id}>
                  <td>
                    {editingId === item.id ? (
                      <>
                        {item.type === 'folder' ? '📁 ' : '📄 '}
                        <input
                          aria-label="Novi naziv"
                          value={editName}
                          onChange={(e) => setEditName(e.target.value)}
                          onKeyDown={(e) => handleRenameKeyDown(e, item)}
                          onFocus={(e) => selectBaseName(e, item)}
                          maxLength={255}
                          disabled={renaming}
                          autoFocus
                        />
                        {renameError && <p style={{ color: 'red' }}>{renameError}</p>}
                      </>
                    ) : item.type === 'folder' ? (
                      <Link to={folderLink(item.id)}>📁 {item.name}</Link>
                    ) : (
                      <span title={item.sha256 ? `SHA-256: ${item.sha256}` : undefined}>📄 {item.name}</span>
                    )}
                  </td>
                  <td>{typeLabel(item)}</td>
                  <td>{item.size != null ? formatSize(item.size) : '—'}</td>
                  <td>{formatDateTime(item.updated_at)}</td>
                  <td>
                    {editingId === item.id ? (
                      <>
                        <button type="button" onClick={() => saveRename(item)} disabled={renaming}>
                          {renaming ? 'Čuvanje...' : 'Sačuvaj'}
                        </button>{' '}
                        <button type="button" onClick={cancelRename} disabled={renaming}>
                          Otkaži
                        </button>
                      </>
                    ) : (
                      <>
                        <button
                          type="button"
                          onClick={() => startRename(item)}
                          disabled={busy || renaming || editingId !== null}
                        >
                          Preimenuj
                        </button>
                        {item.type === 'file' && ' '}
                        {item.type === 'file' &&
                          (versionUploading && versionTarget?.id === item.id ? (
                            <span>Otpremanje nove verzije... {versionProgress}%</span>
                          ) : (
                            <button type="button" onClick={() => handleVersionClick(item)} disabled={busy}>
                              Nova verzija
                            </button>
                          ))}
                        {item.type === 'file' && ' '}
                        {item.type === 'file' && (
                          <button
                            type="button"
                            onClick={() => handleIntegrityCheck(item)}
                            disabled={integrityCheckingId !== null}
                          >
                            {integrityCheckingId === item.id ? 'Provera...' : 'Proveri integritet'}
                          </button>
                        )}
                      </>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>

          <p>
            Prikazano {result.items.length} od {result.total}{' '}
            {result.items.length < result.total && (
              <button type="button" onClick={handleLoadMore} disabled={loadingMore}>
                {loadingMore ? 'Učitavanje...' : 'Učitaj još'}
              </button>
            )}
          </p>
          {loadMoreError && <p style={{ color: 'red' }}>{loadMoreError}</p>}
        </>
      )}

      <input
        ref={versionInputRef}
        type="file"
        hidden
        aria-label="Nova verzija datoteke"
        onChange={handleVersionFileChange}
      />
      {hashing === 'version' && <p>Računanje kontrolne sume...</p>}
      {versionMessage && <p style={{ color: 'green' }}>{versionMessage}</p>}
      {versionError && <p style={{ color: 'red' }}>{versionError}</p>}
      {renameMessage && <p style={{ color: 'green' }}>{renameMessage}</p>}
      {!editingId && renameError && <p style={{ color: 'red' }}>{renameError}</p>}
      {integrityResult && (
        <p style={integrityResult.color ? { color: integrityResult.color } : undefined}>{integrityResult.text}</p>
      )}

      <p>
        <Link to="/">Nazad na početnu</Link>
      </p>
    </div>
  )
}

export default DrivePage
