import { apiRequest } from './apiClient'
import type { MealSuggestionsResponse } from '../types/mealSuggestions'

export function getTimeOfDaySuggestions(token: string) {
  return apiRequest<MealSuggestionsResponse>(
    '/api/suggestions/time-of-day',
    { token },
  )
}
