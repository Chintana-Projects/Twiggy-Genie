export type WeatherInfo = {
  key: string
  label: string
  message: string
  temperature_c: number
  feels_like_c: number
  humidity_percent: number
  precipitation_mm: number
  weather_code: number
  observed_at: string
}

export type WeatherRecommendation = {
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
}

export type WeatherSuggestionsResponse = {
  success: boolean
  city: string
  weather: WeatherInfo
  recommendation_count: number
  recommendations: WeatherRecommendation[]
}
