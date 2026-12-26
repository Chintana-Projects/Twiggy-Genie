export type MealSuggestion = {
  dish_id: string
  dish_name: string
  restaurant_id: string
  restaurant_name: string
  cuisine: string
  price: number
  rating: number
  prep_minutes: number
  veg_type: string
  jain_friendly: boolean
  meal_period: string
}

export type MealSuggestionsResponse = {
  success: boolean
  meal_period: string
  meal_label: string
  greeting: string
  message: string
  city: string
  local_time: string
  recommendation_count: number
  recommendations: MealSuggestion[]
}
