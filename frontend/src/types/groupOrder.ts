export type GroupRestaurant = {
  id: string
  name: string
  city: string
  cuisine: string
  rating: number
  price_band: number
  is_open: boolean
  delivery_eta_minutes?: number | null
}

export type GroupDish = {
  id: string
  name: string
  veg_type: string
  jain_friendly: boolean
  spice_level: number
  allergens: string[]
  price: number
  rating: number
}

export type GroupParticipantItem = {
  dish_id: string
  dish_name: string
  quantity: number
  unit_price: number
  subtotal: number
}

export type GroupParticipant = {
  user_id: number
  name: string
  is_creator: boolean
  items: GroupParticipantItem[]
  subtotal: number
}

export type GroupDetails = {
  group_id: string
  status: string
  restaurant: string | null
  city: string
  delivery_address: string
  creator_user_id: number
  expires_at: string
  participants: GroupParticipant[]
  participant_count: number
  participant_limit: number
}

export type GroupCreated = {
  message: string
  group_id: string
  invite_token: string
  restaurant: string
  expires_at: string
  participant_limit: number
}

export type GroupPreview = {
  message: string
  group_id: string
  confirmation_id: string
  expires_in_minutes: number
  items: Array<{
    dish_id: string
    dish_name: string
    quantity: number
    unit_price: number
    subtotal: number
  }>
  total_amount: number
  delivery_address: string
  requires_extra_confirmation: boolean
}

export type GroupPlaced = {
  message: string
  group_id: string
  order_id: number
  status: string
  total_amount: number
  delivery_address: string
  confirmation_id: string
}
