import { useEffect, useState } from 'react'
import { getTimeOfDaySuggestions } from '../services/mealSuggestionService'
import type { MealSuggestionsResponse } from '../types/mealSuggestions'
import './meal-suggestions.css'

type MealSuggestionsProps = {
  getAccessToken: () => string | null
}

export function MealSuggestions({ getAccessToken }: MealSuggestionsProps) {
  const [data, setData] = useState<MealSuggestionsResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true

    async function loadSuggestions() {
      const token = getAccessToken()

      if (!token) {
        if (active) {
          setError('Please sign in to see your recommendations.')
          setLoading(false)
        }
        return
      }

      try {
        const response = await getTimeOfDaySuggestions(token)
        if (active) setData(response)
      } catch {
        if (active) setError('Your recommendations are temporarily unavailable.')
      } finally {
        if (active) setLoading(false)
      }
    }

    void loadSuggestions()

    return () => {
      active = false
    }
  }, [getAccessToken])

  if (loading) {
    return (
      <section className="meal-suggestions">
        <p className="meal-suggestions-status">Finding something delicious for you...</p>
      </section>
    )
  }

  if (error || !data?.recommendations?.length) {
    return error ? (
      <section className="meal-suggestions">
        <p className="meal-suggestions-status">{error}</p>
      </section>
    ) : null
  }

  return (
    <section className="meal-suggestions">
      <div className="meal-suggestions-heading">
        <div>
          <span className="meal-suggestions-eyebrow">PICKED FOR THIS MOMENT</span>
          <h2>{data.greeting} {data.meal_label} picks</h2>
          <p>{data.message}</p>
        </div>
        <span className="meal-suggestions-period">{data.meal_label}</span>
      </div>

      <div className="meal-suggestions-list">
        {data.recommendations.slice(0, 4).map((dish) => (
          <article className="meal-suggestion-item" key={dish.dish_id}>
            <div className="meal-suggestion-info">
              <span className="meal-suggestion-name">{dish.dish_name}</span>
              <span className="meal-suggestion-restaurant">{dish.restaurant_name}</span>
              <span className="meal-suggestion-meta">
                {dish.cuisine} · {dish.prep_minutes} min · ★ {dish.rating.toFixed(1)}
              </span>
            </div>
            <span className="meal-suggestion-price">
              {'\u20B9'}{dish.price}
            </span>
          </article>
        ))}
      </div>
    </section>
  )
}
