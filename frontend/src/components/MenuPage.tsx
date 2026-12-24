
import { useEffect, useMemo, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import type {
  ChatMessage,
  SearchRestaurantsResult,
  SearchRestaurantResult,
  GetMenuResult,
} from '../types/chat'

type Props = {
  messages: ChatMessage[]
  processing: boolean
  onSearch: (query: string) => void
  onStructuredAction: (
    action: 'GET_MENU' | 'ADD_TO_CART',
    arguments_: Record<string, unknown>,
  ) => void | Promise<void>
}

type Category =
  | 'All'
  | 'Pizza'
  | 'Biryani'
  | 'Burger'
  | 'Healthy'
  | 'Desserts'

type SortOption = 'Popular' | 'Rating' | 'Delivery Time'

const categories: Category[] = [
  'All',
  'Pizza',
  'Biryani',
  'Burger',
  'Healthy',
  'Desserts',
]

const popularCuisines = [
  'South Indian',
  'North Indian',
  'Chinese',
  'Italian',
  'Pizza',
  'Biryani',
  'Burgers',
  'Desserts',
]

function unwrapResult(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== 'object' || Array.isArray(value)) {
    return {}
  }

  const record = value as Record<string, unknown>

  if (
    record.result &&
    typeof record.result === 'object' &&
    !Array.isArray(record.result)
  ) {
    return record.result as Record<string, unknown>
  }

  return record
}

function getLatestSearch(
  messages: ChatMessage[],
): SearchRestaurantsResult | null {
  for (let i = messages.length - 1; i >= 0; i--) {
    const message = messages[i]

    if (
      message.action !== 'SEARCH_RESTAURANTS' ||
      !message.toolResult
    ) {
      continue
    }

    const data = unwrapResult(message.toolResult)

    if (Array.isArray(data.restaurants)) {
      return data as unknown as SearchRestaurantsResult
    }
  }

  return null
}

function getMenuForRestaurant(
  messages: ChatMessage[],
  restaurantId: string,
): GetMenuResult | null {
  for (let i = messages.length - 1; i >= 0; i--) {
    const message = messages[i]

    if (
      message.action !== 'GET_MENU' ||
      !message.toolResult
    ) {
      continue
    }

    const data = unwrapResult(message.toolResult)

    if (
      data.restaurant_id === restaurantId &&
      Array.isArray(data.menu)
    ) {
      return data as unknown as GetMenuResult
    }
  }

  return null
}

function formatPriceBand(band: number): string {
  return '₹'.repeat(Math.max(1, Math.min(4, band)))
}

export function MenuPage({
  messages,
  processing,
  onSearch,
  onStructuredAction,
}: Props) {
  const [query, setQuery] = useState('')
  const [category, setCategory] = useState<Category>('All')
  const [sort, setSort] = useState<SortOption>('Popular')
  const [selectedRestaurantId, setSelectedRestaurantId] =
    useState<string | null>(null)

  const initialSearchStarted = useRef(false)

  const searchResult = getLatestSearch(messages)
  const restaurants = searchResult?.restaurants ?? []

  const selectedMenu = selectedRestaurantId
    ? getMenuForRestaurant(messages, selectedRestaurantId)
    : null

  // Automatically discover real restaurants when Menu is first opened.
  useEffect(() => {
    const previousSearchExists = messages.some(
      (message) => message.action === 'SEARCH_RESTAURANTS',
    )

    if (
      initialSearchStarted.current ||
      previousSearchExists
    ) {
      return
    }

    initialSearchStarted.current = true

    onSearch('Find trending popular restaurants in Bengaluru')
  }, [messages, onSearch])

  // Ctrl + K / Command + K focuses the search input.
  useEffect(() => {
    const handleShortcut = (event: KeyboardEvent) => {
      if (
        (event.metaKey || event.ctrlKey) &&
        event.key.toLowerCase() === 'k'
      ) {
        event.preventDefault()

        document
          .querySelector<HTMLInputElement>(
            '.menu-search-form input',
          )
          ?.focus()
      }
    }

    window.addEventListener('keydown', handleShortcut)

    return () => {
      window.removeEventListener('keydown', handleShortcut)
    }
  }, [])

  const filteredRestaurants = useMemo(() => {
    let result = [...restaurants]

    if (category !== 'All') {
      const term = category.toLowerCase()

      result = result.filter((restaurant) => {
        const searchable = [
          restaurant.name,
          restaurant.cuisine,
          restaurant.description ?? '',
        ]
          .join(' ')
          .toLowerCase()

        return searchable.includes(term)
      })
    }

    if (sort === 'Rating') {
      result.sort((a, b) => b.rating - a.rating)
    } else if (sort === 'Delivery Time') {
      result.sort(
        (a, b) =>
          (a.delivery_eta_minutes ?? Number.MAX_SAFE_INTEGER) -
          (b.delivery_eta_minutes ?? Number.MAX_SAFE_INTEGER),
      )
    } else {
      result.sort(
        (a, b) =>
          b.safe_dish_count - a.safe_dish_count ||
          b.rating - a.rating,
      )
    }

    return result
  }, [restaurants, category, sort])

  const handleSearch = (
    event: FormEvent<HTMLFormElement>,
  ) => {
    event.preventDefault()

    if (!query.trim() || processing) return

    setSelectedRestaurantId(null)

    onSearch(`Find restaurants for: ${query.trim()}`)
  }

  const handleCuisineSearch = (cuisine: string) => {
    if (processing) return

    setQuery(cuisine)
    setCategory('All')
    setSelectedRestaurantId(null)

    onSearch(`Find ${cuisine} restaurants in Bengaluru`)
  }

  const handleViewMenu = (
    restaurant: SearchRestaurantResult,
  ) => {
    setSelectedRestaurantId(restaurant.id)

    void onStructuredAction('GET_MENU', {
      restaurant_id: restaurant.id,
    })
  }

  const showSkeletons =
    processing &&
    !selectedRestaurantId

  const showInitialSkeletons =
    !searchResult &&
    initialSearchStarted.current &&
    !selectedRestaurantId

  return (
    <main className="menu-marketplace">

      {/* PAGE HEADER */}

      <header className="menu-marketplace-header">
        <div>
          <span className="menu-eyebrow">
            TWIGGY GENIE / 02
          </span>

          <h1>
            Explore <span>Menus.</span>
          </h1>

          <p>
            Find your next favourite meal.
          </p>
        </div>
      </header>

      {/* SEARCH */}

      <form
        className="menu-search-form"
        onSubmit={handleSearch}
      >
        <span aria-hidden="true">⌕</span>

        <input
          value={query}
          onChange={(event) =>
            setQuery(event.target.value)
          }
          placeholder="Search restaurants, cuisines or cravings..."
          aria-label="Search restaurants"
        />

        <kbd className="menu-search-shortcut">
          ⌘ K
        </kbd>

        <button
          type="submit"
          disabled={processing || !query.trim()}
        >
          {processing ? 'Searching...' : 'Search'}
        </button>
      </form>

      {/* CATEGORY FILTERS AND SORT */}

      <div className="menu-filter-toolbar">

        <div
          className="menu-category-filters"
          aria-label="Restaurant categories"
        >
          {categories.map((item) => (
            <button
              key={item}
              type="button"
              className={
                category === item ? 'active' : ''
              }
              onClick={() => setCategory(item)}
            >
              {item}
            </button>
          ))}
        </div>

        <label className="menu-sort-control">
          <span>Sort by</span>

          <select
            value={sort}
            onChange={(event) =>
              setSort(event.target.value as SortOption)
            }
          >
            <option value="Popular">Popular</option>
            <option value="Rating">Rating</option>
            <option value="Delivery Time">
              Delivery Time
            </option>
          </select>
        </label>

      </div>

      {/* SELECTED RESTAURANT MENU */}

      {selectedRestaurantId && (
        <section className="menu-selected-dishes">

          <div className="menu-section-heading">
            <div>
              <span className="menu-eyebrow">
                RESTAURANT MENU
              </span>

              <h2>
                {selectedMenu?.restaurant_name ??
                  'Loading menu...'}
              </h2>
            </div>

            <button
              type="button"
              onClick={() =>
                setSelectedRestaurantId(null)
              }
            >
              ← Back to restaurants
            </button>
          </div>

          {processing && !selectedMenu ? (
            <p className="menu-empty-state">
              Loading dishes...
            </p>
          ) : selectedMenu?.menu?.length ? (

            <div className="menu-dish-grid">

              {selectedMenu.menu.map((dish) => (
                <article
                  className="menu-dish-card"
                  key={dish.id}
                >
                  <div>
                    <span className="menu-dish-type">
                      {dish.veg_type === 'veg'
                        ? '● VEG'
                        : dish.veg_type.toUpperCase()}
                    </span>

                    <h3>{dish.name}</h3>

                    <p>
                      Rating {dish.rating} · Spice{' '}
                      {dish.spice_level}/5
                    </p>

                    <strong>
                      ₹{dish.price}
                    </strong>
                  </div>

                  <button
                    type="button"
                    onClick={() =>
                      void onStructuredAction(
                        'ADD_TO_CART',
                        {
                          dish_id: dish.id,
                          quantity: 1,
                        },
                      )
                    }
                  >
                    + Add
                  </button>
                </article>
              ))}

            </div>

          ) : (

            <p className="menu-empty-state">
              {selectedMenu
                ? 'No dishes are available for this restaurant.'
                : 'The menu will appear here when it loads.'}
            </p>

          )}

        </section>
      )}

      {/* RESTAURANT MARKETPLACE */}

      {!selectedRestaurantId && (
        <section className="menu-restaurant-section">

          <div className="menu-section-heading">
            <div>
              <span className="menu-eyebrow">
                CURATED FOR YOUR CRAVINGS
              </span>

              <h2>
                {searchResult
                  ? 'Restaurants'
                  : 'Trending in Bengaluru'}
              </h2>
            </div>

            <span className="menu-result-count">
              {showSkeletons || showInitialSkeletons
                ? 'Finding restaurants...'
                : `${filteredRestaurants.length} results`}
            </span>
          </div>

          {/* SIX SKELETON CARDS */}

          {showSkeletons || showInitialSkeletons ? (

            <div className="menu-restaurant-grid">
              {Array.from({ length: 6 }).map(
                (_, index) => (
                  <div
                    className="menu-skeleton-card"
                    key={index}
                  >
                    <div className="skeleton-line skeleton-short" />

                    <div className="skeleton-line skeleton-title" />

                    <div className="skeleton-line skeleton-description" />

                    <div className="skeleton-line skeleton-description" />

                    <div className="skeleton-footer" />
                  </div>
                ),
              )}
            </div>

          ) : filteredRestaurants.length > 0 ? (

            /* REAL RESTAURANT CARDS */

            <div className="menu-restaurant-grid">

              {filteredRestaurants.map((restaurant) => (
                <article
                  className="menu-restaurant-card"
                  key={restaurant.id}
                >

                  <div className="menu-card-topline">
                    <span>
                      {restaurant.cuisine}
                    </span>

                    <span
                      className={
                        restaurant.is_open
                          ? 'restaurant-open'
                          : 'restaurant-closed'
                      }
                    >
                      {restaurant.is_open
                        ? '● Open'
                        : '● Unavailable'}
                    </span>
                  </div>

                  <h3>
                    {restaurant.name}
                  </h3>

                  <p className="menu-restaurant-description">
                    {restaurant.description ||
                      `${restaurant.cuisine} cuisine in ${restaurant.city}`}
                  </p>

                  <div className="menu-restaurant-stats">
                    <span>
                      ★ {restaurant.rating.toFixed(1)}
                    </span>

                    <span>
                      {formatPriceBand(
                        restaurant.price_band,
                      )}
                    </span>

                    <span>
                      {restaurant.delivery_eta_minutes !== null
                        ? `${restaurant.delivery_eta_minutes} min`
                        : 'ETA unavailable'}
                    </span>
                  </div>

                  <div className="menu-card-footer">
                    <span>
                      {restaurant.safe_dish_count} safe dishes
                    </span>

                    <button
                      type="button"
                      disabled={
                        !restaurant.is_open || processing
                      }
                      onClick={() =>
                        handleViewMenu(restaurant)
                      }
                    >
                      View Menu →
                    </button>
                  </div>

                </article>
              ))}

            </div>

          ) : (

            /* SMALL, HELPFUL EMPTY STATE */

            <div className="menu-browse-empty">
              <h3>
                {query
                  ? `We couldn't find "${query}".`
                  : 'No restaurants found right now.'}
              </h3>

              <p>
                Try Pizza or Biryani, or browse popular cuisines below.
              </p>
            </div>

          )}

        </section>
      )}

      {/* BROWSE BY CUISINE */}

      {!selectedRestaurantId && (
        <section className="menu-cuisine-section">

          <span className="menu-eyebrow">
            FIND YOUR CRAVING
          </span>

          <h2>Browse by Cuisine</h2>

          <div className="menu-cuisine-grid">

            {popularCuisines.map((cuisine) => (
              <button
                key={cuisine}
                type="button"
                disabled={processing}
                onClick={() =>
                  handleCuisineSearch(cuisine)
                }
              >
                {cuisine}
                <span>↗</span>
              </button>
            ))}

          </div>

        </section>
      )}

    </main>
  )
}
