export type CartItem = {
  dish_id: string
  dish_name: string
  quantity: number
  unit_price: number
  subtotal: number
  restaurant_id?: string
  restaurant_name?: string
}

export type CartResponse = {
  user_id: number
  item_count: number
  total_amount: number
  items: CartItem[]
}
