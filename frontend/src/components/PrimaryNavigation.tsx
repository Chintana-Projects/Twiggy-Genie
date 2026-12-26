
export type AppView =
  | 'home'
  | 'discover'
  | 'menu'
  | 'assistant'
  | 'profile'
  | 'settings'
  | 'group-order'

type PrimaryNavigationProps = {
  activeView: AppView
  onNavigate: (view: AppView) => void
}

const navigationItems: {
  id: AppView
  label: string
  icon: string
}[] = [
  { id: 'home', label: 'Home', icon: '\u2302' },
  { id: 'discover', label: 'Discover', icon: '\u25C9' },
  { id: 'menu', label: 'Menu', icon: '\u25A4' },
  { id: 'assistant', label: 'AI Assistant', icon: '\u2727' },
  { id: 'profile', label: 'Profile', icon: '\u2659' },
  { id: 'settings', label: 'Settings', icon: '\u2699' },
  { id: 'group-order', label: 'Group Order', icon: '\uD83D\uDC65' },
]

export function PrimaryNavigation({
  activeView,
  onNavigate,
}: PrimaryNavigationProps) {
  return (
    <nav className="primary-navigation header-navigation" aria-label="Main navigation">
      {navigationItems.map((item) => (
        <button
          key={item.id}
          type="button"
          className={`primary-nav-item ${
            activeView === item.id ? 'primary-nav-active' : ''
          }`}
          aria-current={activeView === item.id ? 'page' : undefined}
          onClick={() => onNavigate(item.id)}
        >
          <span className="primary-nav-icon" aria-hidden="true">
            {item.icon}
          </span>
          <span className="primary-nav-label">{item.label}</span>
        </button>
      ))}
    </nav>
  )
}
