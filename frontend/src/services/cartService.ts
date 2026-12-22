import { apiRequest } from './apiClient'
import type { CartResponse } from '../types/cart'

export async function getCart(token: string) {
  return apiRequest<CartResponse>('/api/cart', {
    method: 'GET',
    token,
  })
}
