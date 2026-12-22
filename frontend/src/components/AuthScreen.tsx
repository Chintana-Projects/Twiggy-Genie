
import { useState, type FormEvent } from 'react'
import { ApiError } from '../services/apiClient'
import { useAuth } from '../context/AuthContext'
import type { SignupRequest } from '../types/auth'
import { BrandLogo } from './BrandLogo'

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
        await login({
          email: email.trim(),
          password,
        })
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
      <section className="auth-identity" aria-label="Twiggy Genie introduction">
        <a className="auth-brand" href="/" aria-label="Twiggy Genie home">
          <BrandLogo size="lg" showTagline />
        </a>

        <div className="auth-copy">
          <p className="eyebrow">THOUGHTFUL FOOD DISCOVERY</p>

          <h1>
            Good food starts with a good conversation.
          </h1>

          <p className="auth-description">
            Discover meals that match your taste, dietary preferences
            and budget. Let Twiggy Genie help you decide what to eat.
          </p>

          <div className="auth-highlights">
            <span>01&nbsp; Personalised discovery</span>
            <span>02&nbsp; Dietary-aware suggestions</span>
            <span>03&nbsp; Conversational ordering</span>
          </div>
        </div>

        <p className="auth-side-caption">
          DISCOVER. DECIDE. DINE.
        </p>
      </section>

      <section
        className="auth-panel"
        aria-label={mode === 'login' ? 'Sign in' : 'Create account'}
      >
        <div className="auth-card">
          <div className="auth-card-heading">
            <p className="eyebrow">
              {mode === 'login' ? 'WELCOME BACK' : 'GET STARTED'}
            </p>

            <h2>
              {mode === 'login'
                ? 'Good to see you.'
                : 'Your food journey starts here.'}
            </h2>

            <p>
              {mode === 'login'
                ? 'Sign in to continue discovering great food.'
                : 'Create an account for personalised food discovery.'}
            </p>
          </div>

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
                  <input
                    value={name}
                    onChange={(event) => setName(event.target.value)}
                    autoComplete="name"
                    placeholder="Your full name"
                    required
                  />
                </label>

                <div className="auth-form-row">
                  <label>
                    <span>City</span>
                    <input
                      value={city}
                      onChange={(event) => setCity(event.target.value)}
                      autoComplete="address-level2"
                      placeholder="Your city"
                      required
                    />
                  </label>

                  <label>
                    <span>Diet</span>
                    <select
                      value={diet}
                      onChange={(event) =>
                        setDiet(event.target.value as SignupRequest['diet'])
                      }
                    >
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
              <span>Email address</span>
              <input
                type="email"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                autoComplete="email"
                placeholder="you@example.com"
                required
              />
            </label>

            <label>
              <span>Password</span>

              <div className="password-field">
                <input
                  type={showPassword ? 'text' : 'password'}
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  autoComplete={
                    mode === 'login' ? 'current-password' : 'new-password'
                  }
                  placeholder="Enter your password"
                  required
                  minLength={mode === 'signup' ? 8 : undefined}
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
                  <span>
                    Address <small>Optional</small>
                  </span>

                  <input
                    value={address}
                    onChange={(event) => setAddress(event.target.value)}
                    autoComplete="street-address"
                    placeholder="Your delivery address"
                  />
                </label>

                <div className="auth-form-row">
                  <label>
                    <span>
                      Allergens <small>Comma separated</small>
                    </span>

                    <input
                      value={allergens}
                      onChange={(event) => setAllergens(event.target.value)}
                      placeholder="Peanut, dairy"
                    />
                  </label>

                  <label>
                    <span>
                      Budget <small>INR</small>
                    </span>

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

            {error && (
              <div className="auth-error" role="alert">
                {error}
              </div>
            )}

            <button
              className="auth-submit"
              type="submit"
              disabled={isLoading}
            >
              {isLoading
                ? 'Please wait…'
                : mode === 'login'
                  ? 'Sign in'
                  : 'Create account'}
            </button>

            <p className="auth-secure-note">
              Your food preferences stay connected to your account.
            </p>
          </form>
        </div>

        <p className="auth-panel-footer">
          TWIGGY GENIE <span>·</span> YOUR FOOD, YOUR WAY
        </p>
      </section>
    </main>
  )
}
