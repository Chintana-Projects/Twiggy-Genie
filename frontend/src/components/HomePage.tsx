
type HomePageProps = {
  userName?: string
  onExplore: (message: string) => void
}

const cuisines = [
  { name: 'All food', icon: '✦' },
  { name: 'North Indian', icon: '🍛' },
  { name: 'South Indian', icon: '🥘' },
  { name: 'Chinese', icon: '🥡' },
  { name: 'Italian', icon: '🍝' },
  { name: 'Desserts', icon: '🍰' },
]

const suggestions = [
  {
    title: 'Discover Indian flavours',
    description: 'Explore delicious South Indian vegetarian food.',
    message: 'Find the best South Indian restaurants near me',
    image:
      'https://www.sanidli.com/images/aboutus.jpeg',
  },
  {
    title: 'A meal within budget',
    description: 'Find delicious Indian meals within your budget.',
    message: 'Find restaurants with meals under ₹300',
    image:
      'https://desigros.com/cdn/shop/collections/Paneer_Idli_Dosa_Appam_Batter.png?v=1746956517&width=900',
  },
  {
    title: 'Your kind of food',
    description: 'Discover traditional Indian vegetarian meals.',
    message: 'Find vegetarian restaurants near me',
    image:
      'https://tb-static.uber.com/prod/image-proc/processed_images/5de57a197b2b7be42d0d91da3e58bf4c/5283d81c664b43c5f57a3a186d273063.jpeg',
  },
]

export function HomePage({ userName, onExplore }: HomePageProps) {
  const firstName = userName?.trim().split(/\s+/)[0]

  return (
    <main className="home-page">
      <section className="home-hero">
        <img
          className="home-hero-image"
          src="https://www.pbhealth.com/_next/image?q=75&url=https%3A%2F%2Fcdn.pbhealth.com%2Fblogs%2FSouth_Indian_Meal_Plans_4b50c7ef42.webp&w=3840"
          alt="Traditional South Indian vegetarian meal"
        />

        <div className="home-hero-overlay" />

        <div className="home-hero-content">
          <span className="home-eyebrow">
            <span /> GOOD FOOD. GOOD MOOD.
          </span>

          <h1>
            Your next
            <br />
            favourite meal
            <br />
            <span>starts here.</span>
          </h1>

          <p>
            {firstName ? `Hello, ${firstName}. ` : ''}
            Tell us what you're craving. We'll find something worth
            looking forward to.
          </p>

          <button
            className="home-hero-button"
            onClick={() =>
              onExplore('Find the best restaurants and food near me')
            }
          >
            Discover food <span>↗</span>
          </button>
        </div>

        <div className="home-hero-index">01 — FOOD DISCOVERY</div>
      </section>

      <section className="home-search-section">
        <div>
          <span className="home-section-eyebrow">
            THE GOOD STUFF STARTS HERE
          </span>
          <h2>What are you craving?</h2>
        </div>

        <form
          className="home-search"
          onSubmit={(event) => {
            event.preventDefault()

            const form = event.currentTarget
            const input = form.elements.namedItem(
              'craving',
            ) as HTMLInputElement

            if (input.value.trim()) {
              onExplore(input.value.trim())
            }
          }}
        >
          <span aria-hidden="true">⌕</span>

          <input
            name="craving"
            type="search"
            placeholder="Restaurants, dishes, cuisines..."
            aria-label="Search restaurants, dishes and cuisines"
          />

          <button type="submit">Search</button>
        </form>
      </section>

      <section className="home-cuisine-section">
        <div className="home-section-heading">
          <div>
            <span className="home-section-eyebrow">
              EXPLORE YOUR TASTE
            </span>
            <h2>Something for every craving.</h2>
          </div>
        </div>

        <div className="home-cuisine-list">
          {cuisines.map((cuisine) => (
            <button
              type="button"
              key={cuisine.name}
              onClick={() =>
                onExplore(
                  cuisine.name === 'All food'
                    ? 'Find popular restaurants near me'
                    : `Find ${cuisine.name} restaurants near me`,
                )
              }
            >
              <span>{cuisine.icon}</span>
              {cuisine.name}
            </button>
          ))}
        </div>
      </section>

      <section className="home-discovery-section">
        <div className="home-section-heading">
          <div>
            <span className="home-section-eyebrow">
              A LITTLE FOOD INSPIRATION
            </span>
            <h2>Follow your appetite.</h2>
          </div>

          <span className="home-section-number">03 / DISCOVER</span>
        </div>

        <div className="home-feature-grid">
          {suggestions.map((item, index) => (
            <button
              type="button"
              className="home-feature-card"
              key={item.title}
              onClick={() => onExplore(item.message)}
            >
              <div className="home-feature-image-wrap">
                <img
                  src={item.image}
                  alt={item.title}
                  loading="lazy"
                />

                <span className="home-feature-index">
                  0{index + 1}
                </span>

                <span className="home-feature-arrow">↗</span>
              </div>

              <div className="home-feature-copy">
                <h3>{item.title}</h3>
                <p>{item.description}</p>
              </div>
            </button>
          ))}
        </div>
      </section>

      <footer className="home-footer">
        <span>TG. TWIGGY GENIE</span>
        <span>MADE FOR THE LOVE OF GOOD FOOD.</span>
      </footer>
    </main>
  )
}
