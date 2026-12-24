export function tokenFromHash(hash) {
  return new URLSearchParams(hash.replace(/^#/, '')).get('token') || ''
}
