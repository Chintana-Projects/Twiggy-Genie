import { useEffect, useState } from 'react'
import { getWeatherSuggestions } from '../services/weatherSuggestionService'
import { ApiError } from '../services/apiClient'
import type { WeatherSuggestionsResponse } from '../types/weatherSuggestions'
import './weather-suggestions.css'
type WeatherSuggestionsProps = {
  getAccessToken: () => string | null
}

export function WeatherSuggestions({ getAccessToken }: WeatherSuggestionsProps) {
  const [data, setData] = useState<WeatherSuggestionsResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true

    async function loadSuggestions() {
      const token = getAccessToken()

      if (!token) {
        if (active) {
          setError('Please sign in to see your weather-based recommendations.')
          setLoading(false)
        }
        return
      }

      try {
        const response = await getWeatherSuggestions(token)
        if (active) setData(response)
      } catch (requestError) {
        if (active) {
          setError(
            requestError instanceof ApiError
  ? `${requestError.message} (HTTP ${requestError.status || 'network error'})`
  : requestError instanceof Error
    ? requestError.message
    : 'Unable to load weather recommendations.',
          )
        }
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
      <section className="weather-suggestions">
        <p className="weather-suggestions-status">Checking your local weather...</p>
      </section>
    )
  }

  if (error || !data?.recommendations?.length) {
    return (
      <section className="weather-suggestions">
        <p className="weather-suggestions-status">
          {error || 'No suitable dishes found for the current weather.'}
        </p>
      </section>
    )
  }

  return (
    <section className="weather-suggestions">
      <div className="weather-suggestions-heading">
        <div>
          <span className="weather-suggestions-eyebrow">INSPIRED BY YOUR LOCAL WEATHER</span>
          <h2>{data.weather.label} in {data.city}</h2>
          <p>{data.weather.message}</p>
        </div>
        <span className="weather-suggestions-temperature">
          {Math.round(data.weather.temperature_c)}°C
        </span>
      </div>

      <div className="weather-suggestions-details">
        <span>Feels like {data.weather.feels_like_c}°C</span>
        <span>Humidity {data.weather.humidity_percent}%</span>
        <span>Rain {data.weather.precipitation_mm} mm</span>
      </div>

      <div className="weather-suggestions-list">
        {data.recommendations.slice(0, 4).map((dish) => (
          <article className="weather-suggestion-item" key={dish.dish_id}>
            <div className="weather-suggestion-info">
              <span className="weather-suggestion-name">{dish.dish_name}</span>
              <span className="weather-suggestion-restaurant">{dish.restaurant_name}</span>
              <span className="weather-suggestion-meta">
                {dish.cuisine} · {dish.prep_minutes} min · {'\u2605'} {dish.rating.toFixed(1)}
              </span>
            </div>
            <span className="weather-suggestion-price">
              {'\u20B9'}{dish.price}
            </span>
          </article>
        ))}
      </div>
    </section>
  )
}
