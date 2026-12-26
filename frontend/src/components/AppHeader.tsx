
import { BrandLogo } from './BrandLogo'
import { PrimaryNavigation } from './PrimaryNavigation'
import type { AppView } from './PrimaryNavigation'

type AppHeaderProps = {
  sidebarOpen: boolean
  onMenuToggle: () => void
  userName: string
  onLogout: () => void
  onCartToggle: () => void
  activeView: AppView
  onNavigate: (view: AppView) => void
}

export function AppHeader({
  sidebarOpen,
  onMenuToggle,
  userName,
  onLogout,
  onCartToggle,
  activeView,
  onNavigate,
}: AppHeaderProps) {
  return (
    <header className="topbar premium-topbar" aria-label="Application header">
      <div className="topbar-left">
        <button
          className="menu-button premium-menu-button"
          type="button"
          aria-label={sidebarOpen ? 'Close navigation' : 'Open navigation'}
          aria-expanded={sidebarOpen}
          onClick={onMenuToggle}
        >
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <path d="M4 7h16M4 12h16M4 17h16" />
          </svg>
        </button>

        <a className="brand" href="/" aria-label="Twiggy Genie home">
          <BrandLogo size="sm" showTagline />
        </a>
      </div>

      <PrimaryNavigation
        activeView={activeView}
        onNavigate={onNavigate}
      />

      <div className="profile-actions premium-profile-actions">
        <span className="profile-dot" aria-hidden="true" />
        <span className="profile-name">{userName}</span>

        <button
          className="cart-button premium-cart-button"
          type="button"
          onClick={onCartToggle}
          aria-label="Open cart"
        >
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <path d="M4 5h2l2.2 9.2h8.9l2-6H7M10 18.5h.01M17 18.5h.01" />
          </svg>
          Cart
        </button>

        <button
          className="logout-button premium-logout-button"
          type="button"
          onClick={onLogout}
          aria-label="Sign out"
        >
          Sign out
        </button>
      </div>
    </header>
  )
}
