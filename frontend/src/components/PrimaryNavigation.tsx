
export type AppView =
  | 'home'
  | 'discover'
  | 'menu'
  | 'assistant'
  | 'profile'
  | 'settings'

type PrimaryNavigationProps = {
  activeView: AppView
  onNavigate: (view: AppView) => void
}

const navigationItems: {
  id: AppView
  label: string
  icon: string
}[] = [
  { id: 'home', label: 'Home', icon: '⌂' },
  { id: 'discover', label: 'Discover', icon: '◉' },
  { id: 'menu', label: 'Menu', icon: '▤' },
  { id: 'assistant', label: 'AI Assistant', icon: '✧' },
  { id: 'profile', label: 'Profile', icon: '♙' },
  { id: 'settings', label: 'Settings', icon: '⚙' },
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
