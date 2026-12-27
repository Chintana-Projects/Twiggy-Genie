
import './MenuPage.css'

type Props = {
  city: string
  onSelectDish: (query: string) => void
}

const foodCategories = [
  {
    name: 'Biryani',
    description: 'Rich, aromatic and flavourful',
    image: 'https://images.unsplash.com/photo-1631515243349-e0cb75fb8d3a?auto=format&fit=crop&w=900&q=85',
    query: 'biryani dishes',
    tag: 'POPULAR',
  },
  {
    name: 'Pizza',
    description: 'Cheesy slices and crispy crusts',
    image: 'https://images.unsplash.com/photo-1513104890138-7c749659a591?w=700',
    query: 'pizza dishes',
  },
  {
    name: 'Burgers',
    description: 'Juicy burgers and loaded bites',
    image: 'https://images.unsplash.com/photo-1568901346375-23c9450c58cd?w=700',
    query: 'burger dishes',
  },
  {
    name: 'South Indian',
    description: 'Dosas, idlis and more',
    image: 'https://images.unsplash.com/photo-1589301760014-d929f3979dbc?w=700',
    query: 'dosa idli uttapam medu vada sambar rasam pongal',
  },
  {
    name: 'Chinese',
    description: 'Noodles, rice and stir-fries',
    image: 'https://images.unsplash.com/photo-1569718212165-3a8278d5f624?w=700',
    query: 'noodles fried rice manchurian momos chilli paneer spring roll',
  },
  {
    name: 'Desserts',
    description: 'Sweet treats for every mood',
    image: 'https://images.unsplash.com/photo-1578985545062-69928b1d9587?auto=format&fit=crop&w=900&q=85',
    query: 'desserts cake ice cream gulab jamun brownie pastry halwa kulfi rasgulla',
  },
  {
    name: 'Healthy Bowls',
    description: 'Fresh, nourishing and delicious',
    image: 'https://images.unsplash.com/photo-1512621776951-a57141f2eefd?w=700',
    query: 'healthy bowls quinoa salad millet khichdi',
  },
  {
    name: 'Pasta',
    description: 'Comfort food with Italian flavours',
    image: 'https://images.unsplash.com/photo-1473093295043-cdd812d0e601?w=700',
    query: 'pasta dishes',
  },
  {
    name: 'Rolls & Wraps',
    description: 'Quick, tasty handheld meals',
    image: 'https://images.unsplash.com/photo-1626700051175-6818013e1d4f?w=700',
    query: 'rolls and wraps kathi rolls paneer kathi roll aloo kathi roll',
  },
]

export function MenuPage({ onSelectDish, city }: Props) {
  const normalizedCity =
    city.toLowerCase() === 'bangalore' ? 'Bengaluru' : city

  return (
    <main className="dish-discovery-page">
      <header className="dish-discovery-header">
        <span className="menu-eyebrow">
          TWIGGY GENIE / FOOD DISCOVERY
        </span>

        <h1>
          What are you <span>craving?</span>
        </h1>

        <p>
          Explore delicious choices. We'll find the restaurants
          that serve your favourites.
        </p>
      </header>

      <section className="dish-category-section">
        <div className="dish-section-heading">
          <div>
            <span className="menu-eyebrow">
              EXPLORE YOUR FAVOURITES
            </span>
            <h2>Choose your craving</h2>
          </div>

          <span className="dish-category-count">
            {foodCategories.length} categories
          </span>
        </div>

        <div className="dish-category-grid">
          {foodCategories.map((category) => (
            <button
              type="button"
              className="dish-category-card"
              key={category.name}
              onClick={() =>
                onSelectDish(
                  `Find restaurants in ${normalizedCity} that serve ${category.query}. Show me the available options.`,
                )
              }
              aria-label={`Find restaurants serving ${category.name}`}
            >
              <div className="dish-category-image">
                <img
                  src={category.image}
                  alt={category.name}
                  loading="lazy"
                />

                {category.tag && (
                  <span className="dish-category-tag">
                    {category.tag}
                  </span>
                )}

                <span className="dish-category-arrow">↗</span>
              </div>

              <div className="dish-category-info">
                <h3>{category.name}</h3>
                <p>{category.description}</p>
              </div>
            </button>
          ))}
        </div>
      </section>

      <section className="dish-discovery-footer">
        <span>NOT SURE WHAT TO EAT?</span>
        <h2>Let Twiggy help you decide.</h2>
        <p>
          Open your AI Assistant and tell Twiggy what you're
          in the mood for.
        </p>
      </section>
    </main>
  )
}
