
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from 'react'
import { useAuth } from './AuthContext'
import {
  getCart,
  deleteCartItem,
  updateCartItem,
} from '../services/cartService'
import { ApiError } from '../services/apiClient'
import type { CartResponse } from '../types/cart'

type CartContextValue = {
  cart: CartResponse | null
  loading: boolean
  error: string
  isOpen: boolean
  openCart: () => void
  closeCart: () => void
  toggleCart: () => void
  refreshCart: () => Promise<void>
  removeCartItem: (dishId: string) => Promise<void>
  updateCartItemQuantity: (dishId: string, quantity: number) => Promise<void>
  clearCart: () => void
}

const CartContext = createContext<CartContextValue | null>(null)

export function CartProvider({ children }: { children: ReactNode }) {
  const { isAuthenticated, user, getAccessToken } = useAuth()
  const [cart, setCart] = useState<CartResponse | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [isOpen, setIsOpen] = useState(false)
  const activeUserIdRef = useRef<number | null>(null)
  const requestGenerationRef = useRef(0)
  const refreshPromiseRef = useRef<Promise<void> | null>(null)

  const clearCart = useCallback(() => {
    requestGenerationRef.current += 1
    setCart(null)
    setError('')
  }, [])

  const refreshCart = useCallback(async () => {
    if (!isAuthenticated || !user) {
      clearCart()
      return
    }

    if (refreshPromiseRef.current) {
      return refreshPromiseRef.current
    }

    const token = getAccessToken()
    if (!token) {
      clearCart()
      return
    }

    const userId = user.id
    const generation = requestGenerationRef.current
    setLoading(true)
    setError('')

    const request = getCart(token)
      .then((response) => {
        if (
          activeUserIdRef.current !== userId
          || generation !== requestGenerationRef.current
        ) return
        setCart(response.user_id === userId ? response : null)
      })
      .catch((caught) => {
        if (
          activeUserIdRef.current !== userId
          || generation !== requestGenerationRef.current
        ) return
        setError(
          caught instanceof ApiError
            ? caught.message
            : 'Could not load the cart.',
        )
      })
      .finally(() => {
        if (
          activeUserIdRef.current === userId
          && generation === requestGenerationRef.current
        ) {
          setLoading(false)
        }
        refreshPromiseRef.current = null
      })

    refreshPromiseRef.current = request
    return request
  }, [clearCart, getAccessToken, isAuthenticated, user])

  const removeCartItem = useCallback(async (dishId: string) => {
    if (!isAuthenticated || !user) {
      throw new Error('Please sign in to update your cart.')
    }

    const token = getAccessToken()
    if (!token) {
      throw new Error('Your session has expired. Please sign in again.')
    }

    const userId = user.id
    const generation = ++requestGenerationRef.current

    setLoading(true)
    setError('')

    try {
      await deleteCartItem(token, dishId)

      const response = await getCart(token)

      if (
        activeUserIdRef.current !== userId
        || generation !== requestGenerationRef.current
      ) return

      setCart(response.user_id === userId ? response : null)
    } catch (caught) {
      if (
        activeUserIdRef.current === userId
        && generation === requestGenerationRef.current
      ) {
        setError(
          caught instanceof ApiError
            ? caught.message
            : caught instanceof Error
              ? caught.message
              : 'Could not remove this item.',
        )
      }
      throw caught
    } finally {
      if (
        activeUserIdRef.current === userId
        && generation === requestGenerationRef.current
      ) {
        setLoading(false)
      }
    }
  }, [getAccessToken, isAuthenticated, user])

  const updateCartItemQuantity = useCallback(async (dishId: string, quantity: number) => {
    if (!isAuthenticated || !user) {
      throw new Error('Please sign in to update your cart.')
    }

    if (!Number.isInteger(quantity) || quantity < 1 || quantity > 20) {
      throw new Error('Quantity must be between 1 and 20.')
    }

    const token = getAccessToken()
    if (!token) {
      throw new Error('Your session has expired. Please sign in again.')
    }

    const userId = user.id
    const generation = ++requestGenerationRef.current

    setLoading(true)
    setError('')

    try {
      await updateCartItem(token, dishId, quantity)
      const response = await getCart(token)

      if (
        activeUserIdRef.current !== userId
        || generation !== requestGenerationRef.current
      ) return

      setCart(response.user_id === userId ? response : null)
    } catch (caught) {
      if (
        activeUserIdRef.current === userId
        && generation === requestGenerationRef.current
      ) {
        setError(
          caught instanceof ApiError
            ? caught.message
            : caught instanceof Error
              ? caught.message
              : 'Could not update this item.',
        )
      }
      throw caught
    } finally {
      if (
        activeUserIdRef.current === userId
        && generation === requestGenerationRef.current
      ) {
        setLoading(false)
      }
    }
  }, [getAccessToken, isAuthenticated, user])
  useEffect(() => {
    if (!isAuthenticated || !user) {
      activeUserIdRef.current = null
      clearCart()
      setIsOpen(false)
      return
    }

    if (activeUserIdRef.current !== user.id) {
      activeUserIdRef.current = user.id
      requestGenerationRef.current += 1
      setCart(null)
      setError('')
    }

    void refreshCart()
  }, [clearCart, isAuthenticated, refreshCart, user])

  const value = useMemo<CartContextValue>(() => ({
    cart,
    loading,
    error,
    isOpen,
    openCart: () => {
      setIsOpen(true)
      void refreshCart()
    },
    closeCart: () => setIsOpen(false),
    toggleCart: () => setIsOpen((open) => !open),
    refreshCart,
    removeCartItem,
    updateCartItemQuantity,
    clearCart,
  }), [
    cart,
    clearCart,
    error,
    isOpen,
    loading,
    refreshCart,
    removeCartItem,
    updateCartItemQuantity,
  ])

  return (
    <CartContext.Provider value={value}>
      {children}
    </CartContext.Provider>
  )
}

export function useCart() {
  const context = useContext(CartContext)
  if (!context) throw new Error('useCart must be used within CartProvider')
  return context
}




