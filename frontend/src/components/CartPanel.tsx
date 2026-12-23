
import { useState } from 'react'
import { useCart } from '../context/CartContext'

function formatInr(value: number) {
  return `₹${value.toLocaleString('en-IN', { maximumFractionDigits: 2 })}`
}

export function CartPanel() {
  const {
    cart,
    loading,
    error,
    isOpen,
    closeCart,
    refreshCart,
    removeCartItem,
  } = useCart()

  const [removingDishId, setRemovingDishId] = useState<string | null>(null)
  const [removeError, setRemoveError] = useState('')

  async function handleRemove(dishId: string) {
    setRemovingDishId(dishId)
    setRemoveError('')

    try {
      await removeCartItem(dishId)
    } catch (caught) {
      setRemoveError(
        caught instanceof Error
          ? caught.message
          : 'Could not remove this item.',
      )
    } finally {
      setRemovingDishId(null)
    }
  }

  return (
    <>
      {isOpen ? (
        <button
          className="cart-backdrop"
          type="button"
          aria-label="Close cart"
          onClick={closeCart}
        />
      ) : null}

      <aside
        className={`cart-panel ${isOpen ? 'cart-panel-open' : ''}`}
        aria-label="Shopping cart"
        aria-hidden={!isOpen}
      >
        <header className="cart-panel-header">
          <div>
            <p className="eyebrow">Your order</p>
            <h2>Cart</h2>
          </div>
          <button type="button" aria-label="Close cart" onClick={closeCart}>
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <path d="m6 6 12 12M18 6 6 18" />
            </svg>
          </button>
        </header>

        <div className="cart-panel-body">
          {loading ? (
            <div className="cart-state" role="status">
              <span className="cart-spinner" aria-hidden="true" />
              Updating cart…
            </div>
          ) : error ? (
            <div className="cart-state cart-error" role="alert">
              <strong>Cart unavailable</strong>
              <span>{error}</span>
              <button type="button" onClick={() => void refreshCart()}>
                Try again
              </button>
            </div>
          ) : !cart || cart.items.length === 0 ? (
            <div className="cart-empty">
              <div className="cart-empty-icon" aria-hidden="true">0</div>
              <strong>Your cart is empty</strong>
              <span>Add a dish from the conversation to see it here.</span>
            </div>
          ) : (
            <div className="cart-items">
              {cart.items.map((item) => (
                <article className="cart-item" key={item.dish_id}>
                  {item.restaurant_name ? (
                    <p className="cart-restaurant">{item.restaurant_name}</p>
                  ) : null}

                  <div className="cart-item-main">
                    <div>
                      <strong>{item.dish_name}</strong>
                      <span>Qty {item.quantity}</span>
                    </div>

                    <div className="cart-item-prices">
                      <span>{formatInr(item.unit_price)} each</span>
                      <strong>{formatInr(item.subtotal)}</strong>
                    </div>
                  </div>

                  <button
                    className="cart-item-remove"
                    type="button"
                    disabled={loading || removingDishId !== null}
                    onClick={() => void handleRemove(item.dish_id)}
                  >
                    {removingDishId === item.dish_id
                      ? 'Removing…'
                      : 'Remove'}
                  </button>
                </article>
              ))}
            </div>
          )}

          {removeError ? (
            <p className="cart-remove-error" role="alert">
              {removeError}
            </p>
          ) : null}
        </div>

        {cart && cart.items.length > 0 && !loading && !error ? (
          <footer className="cart-footer">
            <div>
              <span>
                {cart.item_count} {cart.item_count === 1 ? 'item' : 'items'}
              </span>
              <strong>{formatInr(cart.total_amount)}</strong>
            </div>
          </footer>
        ) : null}
      </aside>
    </>
  )
}
