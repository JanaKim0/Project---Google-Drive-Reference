import { API_URL } from '../config.js'

const SESSION_KEY = 'session'
const LEGACY_KEYS = ['access_token', 'access_token_expires_at']
const KEY_DB_NAME = 'drive-reference-session'
const KEY_STORE_NAME = 'keys'
const KEY_MAX_AGE_MS = 24 * 60 * 60 * 1000
const SESSION_TAMPERED_MESSAGE = 'Podaci o sesiji su oštećeni ili izmenjeni. Prijavite se ponovo.'

let session = null
let sessionNotice = ''

function openKeyDatabase() {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(KEY_DB_NAME, 1)
    request.onupgradeneeded = () => request.result.createObjectStore(KEY_STORE_NAME)
    request.onsuccess = () => resolve(request.result)
    request.onerror = () => reject(request.error)
  })
}

async function withKeyStore(mode, action) {
  const database = await openKeyDatabase()
  try {
    return await new Promise((resolve, reject) => {
      const transaction = database.transaction(KEY_STORE_NAME, mode)
      const request = action(transaction.objectStore(KEY_STORE_NAME))
      transaction.oncomplete = () => resolve(request?.result)
      transaction.onerror = () => reject(transaction.error)
      transaction.onabort = () => reject(transaction.error)
    })
  } finally {
    database.close()
  }
}

function removeOldKeys(currentId) {
  return withKeyStore('readwrite', (store) => {
    const request = store.openCursor()
    request.onsuccess = () => {
      const cursor = request.result
      if (!cursor) return
      if (cursor.key !== currentId && Date.now() - cursor.value.createdAt > KEY_MAX_AGE_MS) {
        cursor.delete()
      }
      cursor.continue()
    }
    return null
  })
}

function toBase64(bytes) {
  return btoa(String.fromCharCode(...new Uint8Array(bytes)))
}

function fromBase64(text) {
  return Uint8Array.from(atob(text), (char) => char.charCodeAt(0))
}

function additionalData(id) {
  return new TextEncoder().encode(`drive-reference-session:${id}`)
}

function readStoredSession() {
  try {
    return JSON.parse(sessionStorage.getItem(SESSION_KEY))
  } catch {
    return null
  }
}

export async function saveToken(token, expiresIn) {
  await clearToken()

  const expiresAt = Date.now() + expiresIn * 1000
  const id = crypto.randomUUID()
  const iv = crypto.getRandomValues(new Uint8Array(12))
  const key = await crypto.subtle.generateKey({ name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt'])
  const data = await crypto.subtle.encrypt(
    { name: 'AES-GCM', iv, additionalData: additionalData(id) },
    key,
    new TextEncoder().encode(JSON.stringify({ token, expiresAt })),
  )

  await withKeyStore('readwrite', (store) => store.put({ key, createdAt: Date.now() }, id))
  sessionStorage.setItem(SESSION_KEY, JSON.stringify({ id, iv: toBase64(iv), data: toBase64(data) }))
  session = { token, expiresAt }
  sessionNotice = ''
}

export async function loadSession() {
  LEGACY_KEYS.forEach((name) => sessionStorage.removeItem(name))
  const stored = readStoredSession()
  await removeOldKeys(stored?.id).catch(() => null)

  if (!sessionStorage.getItem(SESSION_KEY)) {
    return
  }

  try {
    const { id, iv, data } = stored
    const record = await withKeyStore('readonly', (store) => store.get(id))
    const plaintext = await crypto.subtle.decrypt(
      { name: 'AES-GCM', iv: fromBase64(iv), additionalData: additionalData(id) },
      record.key,
      fromBase64(data),
    )
    const { token, expiresAt } = JSON.parse(new TextDecoder().decode(plaintext))
    if (typeof token !== 'string' || typeof expiresAt !== 'number') {
      throw new Error('Neispravan sadržaj sesije.')
    }
    session = { token, expiresAt }
  } catch {
    await clearToken()
    sessionNotice = SESSION_TAMPERED_MESSAGE
  }
}

export function getSessionNotice() {
  return sessionNotice
}

export function clearToken() {
  const stored = readStoredSession()
  sessionStorage.removeItem(SESSION_KEY)
  LEGACY_KEYS.forEach((name) => sessionStorage.removeItem(name))
  session = null

  if (typeof stored?.id !== 'string') {
    return Promise.resolve()
  }
  return withKeyStore('readwrite', (store) => store.delete(stored.id)).catch(() => null)
}

export function getToken() {
  if (!session) {
    return null
  }
  if (Date.now() >= session.expiresAt) {
    clearToken()
    return null
  }
  return session.token
}

export async function logout() {
  const token = getToken()
  await clearToken()

  if (!token) {
    return
  }

  await fetch(`${API_URL}/logout`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${token}` },
  }).catch(() => null)
}
