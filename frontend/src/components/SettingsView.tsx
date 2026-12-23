
import { useAuth } from '../context/AuthContext'

type SettingsViewProps = {
  onLogout: () => void
  onOpenProfile: () => void
}

export function SettingsView({
  onLogout,
  onOpenProfile,
}: SettingsViewProps) {
  const { user } = useAuth()

  if (!user) return null

  const preferences = [
    {
      label: 'Dietary preference',
      value: user.diet.charAt(0).toUpperCase() + user.diet.slice(1),
      icon: '✳',
    },
    {
      label: 'Allergens',
      value: user.allergens.length
        ? user.allergens.join(', ')
        : 'None specified',
      icon: '◇',
    },
    {
      label: 'Default budget',
      value: `₹${user.budget.toLocaleString('en-IN')}`,
      icon: '₹',
    },
    {
      label: 'Delivery city',
      value: user.city,
      icon: '⌖',
    },
  ]

  return (
    <section className="account-page premium-settings-page">
      <div className="account-page-heading premium-settings-heading">
        <span className="account-eyebrow">PREFERENCES & ACCOUNT</span>
        <h1>Settings</h1>
        <p>Manage your Twiggy Genie account and preferences.</p>
      </div>

      <div className="account-card settings-card premium-settings-card">
        <div className="settings-account-row premium-settings-account">
          <span className="account-avatar premium-settings-avatar">
            {user.name.charAt(0).toUpperCase()}
          </span>

          <div className="settings-account-info">
            <h2>{user.name}</h2>
            <p>{user.email}</p>

            <span className="settings-account-status">
              <span /> Account active
            </span>
          </div>

          <button
            className="account-secondary-button premium-settings-button"
            type="button"
            onClick={onOpenProfile}
          >
            Edit profile <span aria-hidden="true">↗</span>
          </button>
        </div>

        <div className="account-divider premium-divider" />

        <div className="settings-section premium-settings-section">
          <div className="premium-settings-section-heading">
            <div>
              <span className="premium-settings-eyebrow">
                PERSONALIZATION
              </span>
              <h2>Food preferences</h2>
              <p>
                Your saved preferences used by Genie when recommending food.
              </p>
            </div>

            <span className="premium-preference-icon" aria-hidden="true">
              ✳
            </span>
          </div>

          <div className="settings-preference-list premium-preference-list">
            {preferences.map((preference) => (
              <div
                className="settings-preference-item premium-preference-item"
                key={preference.label}
              >
                <div className="premium-preference-label">
                  <span aria-hidden="true">{preference.icon}</span>
                  {preference.label}
                </div>

                <strong>{preference.value}</strong>
              </div>
            ))}
          </div>

          <button
            className="account-secondary-button premium-settings-button"
            type="button"
            onClick={onOpenProfile}
          >
            Manage food preferences <span aria-hidden="true">→</span>
          </button>
        </div>

        <div className="account-divider premium-divider" />

        <div className="settings-section settings-danger-section premium-signout-section">
          <div>
            <span className="premium-settings-eyebrow">ACCOUNT ACCESS</span>
            <h2>Sign out</h2>
            <p>Sign out of your Twiggy Genie account on this device.</p>
          </div>

          <button
            className="settings-logout-button premium-settings-logout"
            type="button"
            onClick={onLogout}
          >
            <span aria-hidden="true">↗</span> Sign out
          </button>
        </div>
      </div>

      <p className="settings-footer premium-settings-footer">
        TWIGGY GENIE <span>·</span> DISCOVER. DECIDE. DINE.
      </p>
    </section>
  )
}
