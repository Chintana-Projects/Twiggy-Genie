type WelcomeScreenProps = {
  onSuggestion: (message: string) => void
  userName?: string
}

export function WelcomeScreen({ onSuggestion, userName }: WelcomeScreenProps) {
  const firstName = userName?.trim().split(/\s+/)[0]
  return (
    <div className="empty-state">
      <div className="empty-icon" aria-hidden="true">
        <svg viewBox="0 0 48 48" role="img">
          <path d="M24 6c-7.18 0-13 5.82-13 13 0 5.16 3 9.62 7.35 11.72L17 38h14l-1.35-7.28A13 13 0 1 0 24 6Z" />
          <path d="M19 40h10M21 44h6" />
        </svg>
      </div>
      <p className="eyebrow">
        {firstName ? `Hi ${firstName}, your table is ready` : 'Your food, thoughtfully found'}
      </p>
      <h1>Good food starts with a little magic.</h1>
      <p className="welcome-copy">
        Tell Savorly AI what you're craving. I'll help you discover restaurants,
        explore menus and make ordering easier.
      </p>
      <div className="suggestion-grid" aria-label="Suggested requests">
        <button type="button" onClick={() => onSuggestion('Find the best-rated restaurants near me')}>
          <span>Best rated</span>
          Restaurants near me
        </button>
        <button type="button" onClick={() => onSuggestion('Show vegetarian restaurants in Bengaluru')}>
          <span>Vegetarian</span>
          Restaurants in Bengaluru
        </button>
        <button type="button" onClick={() => onSuggestion('I am craving North Indian food')}>
          <span>Craving</span>
          Delicious North Indian food
        </button>
        <button type="button" onClick={() => onSuggestion('Find delicious meals within my budget')}>
          <span>Budget friendly</span>
          Meals within my budget
        </button>
      </div>
    </div>
  )
}
