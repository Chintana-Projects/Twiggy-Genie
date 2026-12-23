
import { useEffect, useState, type FormEvent } from 'react'
import { useAuth } from '../context/AuthContext'
import type { UserProfile } from '../types/auth'

const dietOptions: UserProfile['diet'][] = [
  'veg',
  'nonveg',
  'jain',
  'eggetarian',
]

const citySuggestions = [
  'Bengaluru',
  'Mumbai',
  'Delhi',
  'Hyderabad',
  'Chennai',
  'Pune',
  'Kolkata',
]

export function ProfileView() {
  const { user, updateProfile } = useAuth()

  const [name, setName] = useState(user?.name ?? '')
  const [city, setCity] = useState(user?.city ?? '')
  const [address, setAddress] = useState(user?.address ?? '')
  const [diet, setDiet] = useState<UserProfile['diet']>(
    user?.diet ?? 'veg',
  )
  const [allergens, setAllergens] = useState(
    user?.allergens.join(', ') ?? '',
  )
  const [budget, setBudget] = useState(String(user?.budget ?? 500))
  const [saving, setSaving] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    if (!user) return

    setName(user.name)
    setCity(user.city)
    setAddress(user.address ?? '')
    setDiet(user.diet)
    setAllergens(user.allergens.join(', '))
    setBudget(String(user.budget))
  }, [user])

  if (!user) return null

  const isDirty =
    name !== user.name ||
    city !== user.city ||
    address !== (user.address ?? '') ||
    diet !== user.diet ||
    allergens !== user.allergens.join(', ') ||
    budget !== String(user.budget)

  const clearFeedback = () => {
    setMessage('')
    setError('')
  }

  const handleCancel = () => {
    setName(user.name)
    setCity(user.city)
    setAddress(user.address ?? '')
    setDiet(user.diet)
    setAllergens(user.allergens.join(', '))
    setBudget(String(user.budget))
    clearFeedback()
  }

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    clearFeedback()

    const parsedBudget = Number(budget)

    if (!name.trim() || !city.trim() || !address.trim()) {
      setError('Please complete your name, city and delivery address.')
      return
    }

    if (!Number.isFinite(parsedBudget) || parsedBudget <= 0) {
      setError('Please enter a valid budget greater than ₹0.')
      return
    }

    const allergenList = allergens
      .split(',')
      .map((item) => item.trim())
      .filter(Boolean)

    setSaving(true)

    try {
      await updateProfile({
        name: name.trim(),
        city: city.trim(),
        address: address.trim(),
        diet,
        allergens: [...new Set(allergenList)],
        budget: parsedBudget,
      })

      setMessage('Your profile has been updated successfully.')
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : 'Could not update your profile. Please try again.',
      )
    } finally {
      setSaving(false)
    }
  }

  return (
    <section className="account-page premium-profile-page">
      <div className="account-page-heading premium-profile-heading">
        <span className="account-eyebrow">YOUR ACCOUNT</span>
        <h1>My Profile</h1>
        <p>Manage your details and food preferences.</p>
      </div>

      <form
        className="account-card profile-form premium-profile-card"
        onSubmit={handleSubmit}
      >
        <div className="account-section-heading premium-section-heading">
          <div className="premium-section-title">
            <span className="account-avatar premium-avatar">
              {user.name.charAt(0).toUpperCase()}
            </span>
            <div>
              <h2>Personal information</h2>
              <p>Your account details and delivery location.</p>
            </div>
          </div>
          <span className="premium-section-tag">PERSONAL DETAILS</span>
        </div>

        <div className="account-form-grid premium-form-grid">
          <label className="account-field premium-field">
            <span>Full name</span>
            <input
              value={name}
              onChange={(event) => {
                setName(event.target.value)
                clearFeedback()
              }}
              placeholder="Your full name"
              required
              maxLength={100}
            />
          </label>

          <label className="account-field premium-field">
            <span>Email address</span>
            <div className="premium-readonly-field">
              <input value={user.email} readOnly disabled />
              <span className="premium-lock" aria-label="Read only">
                <svg
                  viewBox="0 0 24 24"
                  width="17"
                  height="17"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.8"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  aria-hidden="true"
                >
                  <rect x="4" y="10" width="16" height="11" rx="2" />
                  <path d="M8 10V7a4 4 0 0 1 8 0v3" />
                </svg>
              </span>
            </div>
            <small>Email cannot be changed here.</small>
          </label>

          <label className="account-field premium-field">
            <span>City</span>
            <input
              list="twiggy-city-suggestions"
              value={city}
              onChange={(event) => {
                setCity(event.target.value)
                clearFeedback()
              }}
              placeholder="Choose or enter your city"
              required
              maxLength={100}
            />
            <datalist id="twiggy-city-suggestions">
              {citySuggestions.map((suggestion) => (
                <option key={suggestion} value={suggestion} />
              ))}
            </datalist>
            <small>Start typing to see suggested cities.</small>
          </label>

          <label className="account-field premium-field">
            <span>Delivery address</span>
            <textarea
              value={address}
              onChange={(event) => {
                setAddress(event.target.value)
                clearFeedback()
              }}
              placeholder="Flat / house number, street, area and landmark"
              required
              maxLength={500}
              rows={3}
            />
            <small>
              Include your flat number, street, area and a nearby landmark.
            </small>
          </label>
        </div>

        <div className="account-divider premium-divider" />

        <div className="account-section-heading premium-section-heading">
          <div className="premium-section-title">
            <span className="premium-preference-icon" aria-hidden="true">
              ✳
            </span>
            <div>
              <h2>Food preferences</h2>
              <p>Help Genie recommend meals that suit you.</p>
            </div>
          </div>
          <span className="premium-section-tag">YOUR PREFERENCES</span>
        </div>

        <div className="account-form-grid premium-form-grid">
          <label className="account-field premium-field">
            <span>Dietary preference</span>
            <select
              value={diet}
              onChange={(event) => {
                setDiet(event.target.value as UserProfile['diet'])
                clearFeedback()
              }}
            >
              {dietOptions.map((option) => (
                <option key={option} value={option}>
                  {option.charAt(0).toUpperCase() + option.slice(1)}
                </option>
              ))}
            </select>
          </label>

          <label className="account-field premium-field">
            <span>Default food budget (₹)</span>
            <input
              type="number"
              min="1"
              step="1"
              value={budget}
              onChange={(event) => {
                setBudget(event.target.value)
                clearFeedback()
              }}
              required
            />
            <small>Your usual spending limit per order.</small>
          </label>

          <label className="account-field account-field-full premium-field">
            <span>Allergens</span>
            <input
              value={allergens}
              onChange={(event) => {
                setAllergens(event.target.value)
                clearFeedback()
              }}
              placeholder="Example: peanuts, dairy, soy"
            />
            <small>
              Separate multiple allergens with commas. Genie uses these to
              filter unsuitable dishes.
            </small>
          </label>
        </div>

        {error && (
          <p className="account-message account-error" role="alert">
            {error}
          </p>
        )}

        {message && (
          <p className="account-message account-success" role="status">
            {message}
          </p>
        )}

        <div className="premium-form-footer">
          <span className="premium-unsaved-note">
            {isDirty ? 'You have unsaved changes' : 'Your profile is up to date'}
          </span>

          <div className="account-form-actions premium-form-actions">
            <button
              className="premium-cancel-button"
              type="button"
              onClick={handleCancel}
              disabled={!isDirty || saving}
            >
              Cancel
            </button>

            <button
              className="account-save-button premium-save-button"
              type="submit"
              disabled={!isDirty || saving}
            >
              {saving ? 'Saving changes...' : 'Save Changes'}
              {!saving && <span aria-hidden="true"> →</span>}
            </button>
          </div>
        </div>
      </form>

      <p className="premium-profile-footer">
        TWIGGY GENIE <span>·</span> DISCOVER. DECIDE. DINE.
      </p>
    </section>
  )
}
