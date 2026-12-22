type SidebarProps = {
  open: boolean
  onClose: () => void
  onNewConversation: () => void
  processing: boolean
  userName?: string
  onLogout?: () => void
}

export function Sidebar({
  open,
  onClose,
  onNewConversation,
  processing,
  userName,
  onLogout,
}: SidebarProps) {
  return (
    <aside className={`sidebar ${open ? 'sidebar-open' : ''}`} aria-label="Conversations">
      <div className="sidebar-mobile-head">
        <span>Conversations</span>
        <button type="button" aria-label="Close navigation" onClick={onClose}>
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <path d="m6 6 12 12M18 6 6 18" />
          </svg>
        </button>
      </div>
      <button
        className="new-chat-button"
        type="button"
        disabled={processing}
        onClick={() => {
          onNewConversation()
          onClose()
        }}
      >
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M12 5v14M5 12h14" />
        </svg>
        New conversation
      </button>
      <div className="sidebar-section">
        <p>Recent</p>
        <button className="conversation-active" type="button" onClick={onClose}>
          <span className="conversation-dot" aria-hidden="true" />
          <span>
            <strong>Current conversation</strong>
            <small>Active chat</small>
          </span>
        </button>
      </div>
      <div className="sidebar-note">
        <span className="sidebar-note-icon" aria-hidden="true">
          {userName?.trim().charAt(0).toUpperCase() || 'G'}
        </span>
        <span>
          <strong>{userName || 'Guest'}</strong>
          <small>Signed in</small>
        </span>
        {onLogout ? (
          <button type="button" onClick={onLogout} aria-label="Sign out">
            Logout
          </button>
        ) : null}
      </div>
    </aside>
  )
}
