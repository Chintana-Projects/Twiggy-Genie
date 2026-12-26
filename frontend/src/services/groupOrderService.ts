import { apiRequest } from './apiClient'
import type {
  GroupCreated,
  GroupDetails,
  GroupDish,
  GroupPlaced,
  GroupPreview,
  GroupRestaurant,
} from '../types/groupOrder'

export const groupOrderService = {
  getRestaurants(token: string) {
    return apiRequest<{
      restaurants: GroupRestaurant[]
    }>('/api/restaurants', { token })
  },

  getMenu(token: string, restaurantId: string) {
    return apiRequest<{
      restaurant_id: string
      restaurant_name: string
      is_open: boolean
      menu: GroupDish[]
    }>(`/api/restaurants/${encodeURIComponent(restaurantId)}/menu`, {
      token,
    })
  },

  create(token: string, restaurantId: string, deliveryAddress?: string) {
    return apiRequest<GroupCreated>('/api/group-orders', {
      method: 'POST',
      token,
      body: {
        restaurant_id: restaurantId,
        delivery_address: deliveryAddress || undefined,
      },
    })
  },

  join(token: string, inviteToken: string) {
    return apiRequest<{ message: string; group_id: string }>(
      '/api/group-orders/join',
      {
        method: 'POST',
        token,
        body: { invite_token: inviteToken },
      },
    )
  },

  getGroup(token: string, groupId: string) {
    return apiRequest<GroupDetails>(
      `/api/group-orders/${encodeURIComponent(groupId)}`,
      { token },
    )
  },

  addItem(token: string, groupId: string, dishId: string, quantity = 1) {
    return apiRequest<{ message: string; dish_id: string; quantity: number }>(
      `/api/group-orders/${encodeURIComponent(groupId)}/items`,
      {
        method: 'POST',
        token,
        body: { dish_id: dishId, quantity },
      },
    )
  },

  updateItem(token: string, groupId: string, dishId: string, quantity: number) {
    return apiRequest<{ message: string; dish_id: string; quantity: number }>(
      `/api/group-orders/${encodeURIComponent(groupId)}/items/${encodeURIComponent(dishId)}`,
      {
        method: 'PUT',
        token,
        body: { quantity },
      },
    )
  },

  removeItem(token: string, groupId: string, dishId: string) {
    return apiRequest<{ message: string; dish_id: string }>(
      `/api/group-orders/${encodeURIComponent(groupId)}/items/${encodeURIComponent(dishId)}`,
      {
        method: 'DELETE',
        token,
      },
    )
  },

  preview(token: string, groupId: string) {
    return apiRequest<GroupPreview>(
      `/api/group-orders/${encodeURIComponent(groupId)}/preview`,
      { method: 'POST', token },
    )
  },

  place(
    token: string,
    groupId: string,
    confirmationId: string,
    confirmHighValue: boolean,
  ) {
    return apiRequest<GroupPlaced>(
      `/api/group-orders/${encodeURIComponent(groupId)}/place`,
      {
        method: 'POST',
        token,
        body: {
          confirmation_id: confirmationId,
          confirm_high_value: confirmHighValue,
        },
      },
    )
  },
}
