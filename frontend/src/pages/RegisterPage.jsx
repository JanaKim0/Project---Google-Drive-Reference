import { useState } from 'react'
import { Link } from 'react-router-dom'
import { validateRegisterForm } from '../utils/validation.js'
import { API_URL } from '../config.js'

const SERVER_UNAVAILABLE_MESSAGE = 'Server trenutno nije dostupan. Pokušajte kasnije.'

const EMPTY_FORM = {
  firstName: '',
  lastName: '',
  email: '',
  password: '',
  confirmPassword: '',
}

// Nazivi polja na serveru (snake_case) -> nazivi polja u formi (camelCase).
const SERVER_FIELDS = {
  first_name: 'firstName',
  last_name: 'lastName',
  email: 'email',
  password: 'password',
  confirm_password: 'confirmPassword',
}

const HINTS = {
  firstName: '2–50 characters. Letters, spaces, apostrophes and hyphens only.',
  lastName: '2–50 characters. Letters, spaces, apostrophes and hyphens only.',
  email: 'Up to 254 characters, e.g. name@example.com.',
  password:
    '8–64 characters. Must contain an uppercase letter, a lowercase letter, a digit and a special character.',
  confirmPassword: 'Must match the password (8–64 characters).',
}

function FieldHint({ text }) {
  return (
    <span className="field-hint" tabIndex={0} aria-label={text}>
      ?
      <span className="field-hint-text" role="tooltip">
        {text}
      </span>
    </span>
  )
}

function mapServerErrors(serverErrors = {}) {
  const mapped = {}
  for (const [field, message] of Object.entries(serverErrors)) {
    if (SERVER_FIELDS[field]) {
      mapped[SERVER_FIELDS[field]] = message
    }
  }
  return mapped
}

function RegisterPage() {
  const [form, setForm] = useState(EMPTY_FORM)
  const [errors, setErrors] = useState({})
  const [errorMessage, setErrorMessage] = useState('')
  const [successMessage, setSuccessMessage] = useState('')
  const [loading, setLoading] = useState(false)

  function handleChange(e) {
    const { name, value } = e.target
    setForm({ ...form, [name]: value })
  }

  async function handleSubmit(e) {
    e.preventDefault()
    setErrorMessage('')
    setSuccessMessage('')

    const validationErrors = validateRegisterForm(form)
    setErrors(validationErrors)
    if (Object.keys(validationErrors).length > 0) {
      return
    }

    setLoading(true)
    try {
      const response = await fetch(`${API_URL}/register`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          first_name: form.firstName.trim(),
          last_name: form.lastName.trim(),
          email: form.email.trim(),
          password: form.password,
          confirm_password: form.confirmPassword,
        }),
      })
      const data = await response.json().catch(() => ({}))

      if (response.ok) {
        setForm(EMPTY_FORM)
        setErrors({})
        setSuccessMessage(
          `Nalog je kreiran. Poslali smo link za potvrdu na ${data.email}. Potvrdite nalog pre prijave.`,
        )
      } else if (response.status === 409) {
        setErrors({ email: data.detail })
      } else {
        setErrors(mapServerErrors(data.errors))
        setErrorMessage(data.detail || 'Registracija nije uspela.')
      }
    } catch {
      setErrorMessage(SERVER_UNAVAILABLE_MESSAGE)
    } finally {
      setLoading(false)
    }
  }

  if (successMessage) {
    return (
      <div>
        <h2>Registracija</h2>
        <p style={{ color: 'green' }}>{successMessage}</p>
        <p>
          <Link to="/login">Idi na prijavu</Link>
        </p>
      </div>
    )
  }

  return (
    <form onSubmit={handleSubmit} noValidate>
      <h2>Registracija</h2>

      <div>
        <label htmlFor="firstName">Ime</label>
        <div className="field-row">
          <input id="firstName" name="firstName" value={form.firstName} onChange={handleChange} maxLength={50} />
          <FieldHint text={HINTS.firstName} />
        </div>
        {errors.firstName && <p style={{ color: 'red' }}>{errors.firstName}</p>}
      </div>

      <div>
        <label htmlFor="lastName">Prezime</label>
        <div className="field-row">
          <input id="lastName" name="lastName" value={form.lastName} onChange={handleChange} maxLength={50} />
          <FieldHint text={HINTS.lastName} />
        </div>
        {errors.lastName && <p style={{ color: 'red' }}>{errors.lastName}</p>}
      </div>

      <div>
        <label htmlFor="email">Imejl</label>
        <div className="field-row">
          <input
            id="email"
            name="email"
            type="email"
            value={form.email}
            onChange={handleChange}
            autoComplete="email"
            maxLength={254}
          />
          <FieldHint text={HINTS.email} />
        </div>
        {errors.email && <p style={{ color: 'red' }}>{errors.email}</p>}
      </div>

      <div>
        <label htmlFor="password">Lozinka</label>
        <div className="field-row">
          <input
            id="password"
            name="password"
            type="password"
            value={form.password}
            onChange={handleChange}
            autoComplete="new-password"
            maxLength={64}
          />
          <FieldHint text={HINTS.password} />
        </div>
        {errors.password && <p style={{ color: 'red' }}>{errors.password}</p>}
      </div>

      <div>
        <label htmlFor="confirmPassword">Ponovljena lozinka</label>
        <div className="field-row">
          <input
            id="confirmPassword"
            name="confirmPassword"
            type="password"
            value={form.confirmPassword}
            onChange={handleChange}
            autoComplete="new-password"
            maxLength={64}
          />
          <FieldHint text={HINTS.confirmPassword} />
        </div>
        {errors.confirmPassword && <p style={{ color: 'red' }}>{errors.confirmPassword}</p>}
      </div>

      {errorMessage && <p style={{ color: 'red' }}>{errorMessage}</p>}

      <button type="submit" disabled={loading}>
        {loading ? 'Slanje...' : 'Registruj se'}
      </button>

      <p>
        Već imate nalog? <Link to="/login">Prijavite se</Link>
      </p>
    </form>
  )
}

export default RegisterPage