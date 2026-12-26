import { apiRequest } from './apiClient'
import type { CartResponse } from '../types/cart'

export async function getCart(token: string) {
  return apiRequest<CartResponse>('/api/cart', {
    method: 'GET',
    token,
  })
}

export async function updateCartItem(
  token: string,
  dishId: string,
  quantity: number,
) {
  return apiRequest<{
    message: string
    dish_id: string
    quantity: number
    subtotal: number
  }>(
    `/api/cart/items/${encodeURIComponent(dishId)}`,
    {
      method: 'PUT',
      token,
      body: JSON.stringify({ quantity }),
    },
  )
}

export async function deleteCartItem(token: string, dishId: string) {
  return apiRequest<{ message: string; dish_id: string }>(
    `/api/cart/items/${encodeURIComponent(dishId)}`,
    {
      method: 'DELETE',
      token,
    },
  )
}
