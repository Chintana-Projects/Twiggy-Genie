
type WelcomeScreenProps = {
  onSuggestion: (message: string) => void
  userName?: string
}

export function WelcomeScreen({ onSuggestion, userName }: WelcomeScreenProps) {
  const firstName = userName?.trim().split(/\s+/)[0]

  return (
    <main className="welcome-screen">
      <section className="welcome-hero">
        <img
          className="welcome-food-image"
          src="https://images.unsplash.com/photo-1544025162-d76694265947?auto=format&fit=crop&w=1600&q=90"
          alt="Premium grilled food served on a dark plate"
        />
        <div className="welcome-image-overlay" />

        <div className="welcome-status">
          <span className="welcome-status-dot" />
          TWIGGY GENIE
        </div>

        <div className="welcome-content">
          <p className="welcome-eyebrow">
            {firstName ? `A LITTLE MAGIC FOR YOU, ${firstName.toUpperCase()}` : 'YOUR PERSONAL FOOD COMPANION'}
          </p>

          <h1>
            It Looks Like Art.
            <br />
            But It Tastes Like Magic.
          </h1>

          <p className="welcome-description">
            Discover extraordinary flavours in seconds.
            Find your next favourite meal with Twiggy Genie.
          </p>

          <button
            className="welcome-cta"
            type="button"
            onClick={() =>
              onSuggestion('Find the best restaurants and dishes for me')
            }
          >
            <span className="welcome-cta-icon">→</span>
            <span>Uncover the Flavor</span>
            <span className="welcome-cta-arrows">››</span>
          </button>

          <p className="welcome-footer">
            GOOD FOOD. GREAT MOMENTS. ALWAYS.
          </p>
        </div>
      </section>
    </main>
  )
}
