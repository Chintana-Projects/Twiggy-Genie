
type HomePageProps = {
  userName?: string
  onExplore: (message: string) => void
}

const examplePrompts = [
  'Find spicy vegetarian food under ₹300',
  'Best South Indian restaurants near me',
  'Show me popular dishes',
]

export function HomePage({ userName, onExplore }: HomePageProps) {
  const firstName = userName?.trim().split(/\s+/)[0]

  return (
    <main className="home-page">
      <section className="home-hero">
        <img
          className="home-hero-image"
          src="https://www.pbhealth.com/_next/image?q=75&url=https%3A%2F%2Fcdn.pbhealth.com%2Fblogs%2FSouth_Indian_Meal_Plans_4b50c7ef42.webp&w=3840"
          alt="Traditional Indian vegetarian feast"
        />

        <div className="home-hero-overlay" />

        <div className="home-hero-status">
          <span className="home-status-dot" />
          <span>TWIGGY GENIE</span>
        </div>

        <div className="home-hero-content">
          <p className="home-eyebrow">
            {firstName
              ? `A LITTLE MAGIC FOR YOU, ${firstName.toUpperCase()}`
              : 'YOUR PERSONAL FOOD COMPANION'}
          </p>

          <h1>
            It Looks Like Art.
            <br />
            But It Tastes Like <span>Magic.</span>
          </h1>

          <p className="home-hero-description">
            Discover extraordinary flavours in seconds.
            Find your next favourite meal with Twiggy Genie.
          </p>

          <button
            className="home-hero-button"
            type="button"
            onClick={() =>
              onExplore('Find the best restaurants and dishes for me')
            }
          >
            <span>→</span>
            Uncover the Flavor
            <span className="home-button-arrows">››</span>
          </button>
        </div>

        <div className="home-hero-pagination" aria-label="Featured food">
          <span className="active" />
          <span />
          <span />
        </div>

        <p className="home-hero-tagline">
          GOOD FOOD. GREAT MOMENTS. ALWAYS.
        </p>
      </section>

      <section className="home-prompt-section">
        <form
          className="home-prompt-form"
          onSubmit={(event) => {
            event.preventDefault()

            const form = event.currentTarget
            const input = form.elements.namedItem(
              'craving',
            ) as HTMLInputElement

            const message = input.value.trim()

            if (message) {
              onExplore(message)
              input.value = ''
            }
          }}
        >
          <input
            name="craving"
            type="text"
            placeholder="Ask about restaurants, dishes or orders..."
            aria-label="Ask Twiggy Genie"
            autoComplete="off"
          />

          <button type="submit" aria-label="Send message">
            →
          </button>
        </form>

        <div className="home-example-prompts">
          <span>TRY ASKING</span>

          {examplePrompts.map((prompt) => (
            <button
              key={prompt}
              type="button"
              onClick={() => onExplore(prompt)}
            >
              {prompt}
            </button>
          ))}
        </div>

        <p className="home-disclaimer">
          Twiggy Genie can make mistakes. Confirm details before ordering.
        </p>
      </section>

      <footer className="home-footer">
        <span>TG. TWIGGY GENIE</span>
        <span>MADE FOR THE LOVE OF GOOD FOOD.</span>
      </footer>
    </main>
  )
}
