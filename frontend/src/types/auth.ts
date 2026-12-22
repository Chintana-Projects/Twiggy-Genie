export type UserProfile = {
  id: number
  name: string
  email: string
  city: string
  address?: string
  diet: 'veg' | 'nonveg' | 'jain' | 'eggetarian'
  allergens: string[]
  budget: number
}

export type LoginRequest = {
  email: string
  password: string
}

export type SignupRequest = {
  name: string
  email: string
  password: string
  city: string
  address: string
  diet: 'veg' | 'nonveg' | 'jain' | 'eggetarian'
  allergens: string[]
  budget: number
}

export type AuthTokenResponse = {
  message?: string
  token: string
  token_type: string
  user?: UserProfile
}
