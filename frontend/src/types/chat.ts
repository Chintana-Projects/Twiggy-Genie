
export type ToolTraceItem = {
  id: string
  toolName: string
  status: 'running' | 'completed' | 'failed' | 'clarification' | 'clarification'
  error?: string
}

export type ChatMessage = {
  id: string
  role: 'user' | 'assistant' | 'error'
  content: string
  action?: AgentAction
  toolName?: string
  toolResult?: MCPToolResult | null
  toolTrace?: ToolTraceItem[]
  waitingForConfirmation?: boolean
  waitingForClarification?: boolean
}

export type AgentAction =
  | 'SEARCH_RESTAURANTS'
  | 'GET_MENU'
  | 'ADD_TO_CART'
  | 'VIEW_CART'
  | 'PREVIEW_ORDER'
  | 'PLACE_ORDER'
  | 'TRACK_ORDER'
  | 'CANCEL_ORDER'
  | 'ASK_QUESTION'

export type SearchRestaurantResult = {
  id: string
  name: string
  city: string
  cuisine: string
  description?: string
  rating: number
  price_band: number
  eta_available: boolean
  is_open: boolean
  safe_dish_count: number
  delivery_eta_minutes: number | null
  eta_is_estimate: boolean
}

export type SearchRestaurantsResult = {
  city: string
  diet: string
  restaurants_found: number
  restaurants: SearchRestaurantResult[]
}

export type DeliveryEstimateResult = {
  distance_km: number | null
  travel_minutes: number | null
  prep_minutes: number
  eta_minutes: number | null
  eta_available: boolean
  eta_is_estimate: boolean
}

export type MenuDishResult = {
  id: string
  name: string
  veg_type: 'veg' | 'egg' | 'nonveg'
  jain_friendly: boolean
  spice_level: number
  allergens: string[]
  price: number
  rating: number
  delivery: DeliveryEstimateResult
  preparation_time_minutes: number
}

export type GetMenuResult = {
  restaurant_id: string
  restaurant_name: string
  is_open: boolean
  user_diet: string
  menu_count: number
  menu: MenuDishResult[]
}

export type CartItemResult = {
  dish_id: string
  dish_name: string
  quantity: number
  unit_price: number
  subtotal: number
  restaurant_id?: string
  restaurant_name?: string
}

export type AddToCartResult = {
  message: string
  dish_id: string
  dish_name: string
  quantity: number
  unit_price: number
  subtotal: number
  cart_total: number
}

export type ViewCartResult = {
  item_count: number
  total_amount: number
  currency: 'INR'
  items: CartItemResult[]
}

export type OrderItemResult = {
  dish_id: string
  dish_name: string
  quantity: number
  unit_price: number
  subtotal: number
}

export type PreviewOrderResult = {
  confirmation_id: string
  expires_at: string
  expires_in_minutes: number
  restaurant_id: string | null
  restaurant_name: string | null
  items: OrderItemResult[]
  total_amount: number
  currency: 'INR'
  delivery_address: string
  requires_extra_confirmation: boolean
  profile_budget: number | null
  exceeds_profile_budget: boolean
}

export type PlaceOrderResult = {
  order_id: number
  confirmation_id: string
  restaurant_id: string | null
  restaurant_name: string | null
  items: OrderItemResult[]
  total_amount: number
  currency: 'INR'
  delivery_address: string
  status: string
  created_at: string
}

export type TrackOrderResult = {
  order_id: number
  status: string
  restaurant_id: string | null
  restaurant_name: string | null
  items: OrderItemResult[]
  total_amount: number
  currency: 'INR'
  delivery_address: string
  created_at: string
  updated_at: string
  status_sequence: string[]
  is_final: boolean
  can_cancel: boolean
}

export type CancelOrderResult = {
  order_id: number
  previous_status: string
  status: string
  new_status: string
  cancelled: boolean
  cancellation_success: boolean
  updated_at: string
  message: string
}

export type MCPToolResult =
  | SearchRestaurantsResult
  | GetMenuResult
  | AddToCartResult
  | ViewCartResult
  | PreviewOrderResult
  | PlaceOrderResult
  | TrackOrderResult
  | CancelOrderResult
  | Record<string, unknown>

export type AgentResponse = {
  success: boolean
  response: string
  action: AgentAction
  tool_name: string | null
  tool_result: MCPToolResult | null
  waiting_for_clarification: boolean
  waiting_for_confirmation: boolean
  error: string | null
}
