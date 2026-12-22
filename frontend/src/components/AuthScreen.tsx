import { useState, type FormEvent } from 'react'
import { ApiError } from '../services/apiClient'
import { useAuth } from '../context/AuthContext'
import type { SignupRequest } from '../types/auth'

type AuthMode = 'login' | 'signup'

export function AuthScreen() {
  const { login, signup, isLoading } = useAuth()
  const [mode, setMode] = useState<AuthMode>('login')
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [city, setCity] = useState('')
  const [address, setAddress] = useState('')
  const [diet, setDiet] = useState<SignupRequest['diet']>('veg')
  const [allergens, setAllergens] = useState('')
  const [budget, setBudget] = useState('500')
  const [showPassword, setShowPassword] = useState(false)
  const [error, setError] = useState('')

  const switchMode = (nextMode: AuthMode) => {
    setMode(nextMode)
    setError('')
  }

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    setError('')

    if (!email.trim()) {
      setError('Enter your email address.')
      return
    }
    if (!password) {
      setError('Enter your password.')
      return
    }
    if (mode === 'signup') {
      if (!name.trim()) {
        setError('Enter your name.')
        return
      }
      if (!city.trim()) {
        setError('Enter your city.')
        return
      }
      if (password.length < 8) {
        setError('Password must be at least 8 characters.')
        return
      }
      if (!Number.isInteger(Number(budget)) || Number(budget) < 1) {
        setError('Budget must be a positive whole number.')
        return
      }
    }

    try {
      if (mode === 'login') {
        await login({ email: email.trim(), password })
      } else {
        await signup({
          name: name.trim(),
          email: email.trim(),
          password,
          city: city.trim(),
          address: address.trim(),
          diet,
          allergens: allergens
            .split(',')
            .map((item) => item.trim())
            .filter(Boolean),
          budget: Number(budget),
        })
      }
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? caught.message
          : 'Sign-in could not be completed. Please try again.',
      )
    }
  }

  return (
    <main className="auth-shell">
      <section className="auth-identity" aria-label="Savorly AI introduction">
        <div className="auth-brand">
          <span className="brand-mark" aria-hidden="true">SA</span>
          <span>Savorly AI · Discover. Decide. Dine.</span>
        </div>
        <div className="auth-copy">
          <p className="eyebrow">Thoughtful food discovery</p>
          <h1>Good food starts with a good conversation.</h1>
          <p>
            Find meals that fit your taste, dietary preferences and plans.
          </p>
        </div>
      </section>

      <section className="auth-panel" aria-label={mode === 'login' ? 'Sign in' : 'Create account'}>
        <div className="auth-card">
          <div className="auth-tabs" role="tablist" aria-label="Authentication mode">
            <button
              type="button"
              role="tab"
              aria-selected={mode === 'login'}
              className={mode === 'login' ? 'active' : ''}
              onClick={() => switchMode('login')}
            >
              Sign in
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={mode === 'signup'}
              className={mode === 'signup' ? 'active' : ''}
              onClick={() => switchMode('signup')}
            >
              Create account
            </button>
          </div>

          <form className="auth-form" onSubmit={submit}>
            {mode === 'signup' && (
              <>
                <label>
                  <span>Name</span>
                  <input value={name} onChange={(event) => setName(event.target.value)} autoComplete="name" />
                </label>
                <div className="auth-form-row">
                  <label>
                    <span>City</span>
                    <input value={city} onChange={(event) => setCity(event.target.value)} autoComplete="address-level2" />
                  </label>
                  <label>
                    <span>Diet</span>
                    <select value={diet} onChange={(event) => setDiet(event.target.value as SignupRequest['diet'])}>
                      <option value="veg">Vegetarian</option>
                      <option value="eggetarian">Eggetarian</option>
                      <option value="nonveg">Non-vegetarian</option>
                      <option value="jain">Jain</option>
                    </select>
                  </label>
                </div>
              </>
            )}

            <label>
              <span>Email</span>
              <input
                type="email"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                autoComplete="email"
              />
            </label>

            <label>
              <span>Password</span>
              <div className="password-field">
                <input
                  type={showPassword ? 'text' : 'password'}
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((visible) => !visible)}
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                >
                  {showPassword ? 'Hide' : 'Show'}
                </button>
              </div>
            </label>

            {mode === 'signup' && (
              <>
                <label>
                  <span>Address <small>Optional</small></span>
                  <input value={address} onChange={(event) => setAddress(event.target.value)} autoComplete="street-address" />
                </label>
                <div className="auth-form-row">
                  <label>
                    <span>Allergens <small>Comma separated</small></span>
                    <input
                      value={allergens}
                      onChange={(event) => setAllergens(event.target.value)}
                      placeholder="peanut, dairy"
                    />
                  </label>
                  <label>
                    <span>Budget <small>INR</small></span>
                    <input
                      type="number"
                      min="1"
                      value={budget}
                      onChange={(event) => setBudget(event.target.value)}
                      inputMode="numeric"
                    />
                  </label>
                </div>
              </>
            )}

            {error && <div className="auth-error" role="alert">{error}</div>}

            <button className="auth-submit" type="submit" disabled={isLoading}>
              {isLoading
                ? 'Please wait…'
                : mode === 'login'
                  ? 'Sign in'
                  : 'Create account'}
            </button>
          </form>
        </div>
      </section>
    </main>
  )
}
