import { apiRequest } from './apiClient'
import type { WeatherSuggestionsResponse } from '../types/weatherSuggestions'

export function getWeatherSuggestions(token: string) {
  return apiRequest<WeatherSuggestionsResponse>(
    '/api/suggestions/weather',
    { token },
  )
}
