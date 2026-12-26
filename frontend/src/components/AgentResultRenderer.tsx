import type {
  AgentAction,
  AddToCartResult,
  CancelOrderResult,
  GetMenuResult,
  PlaceOrderResult,
  PreviewOrderResult,
  SearchRestaurantsResult,
  TrackOrderResult,
  ViewCartResult,
} from '../types/chat'

type Props = {
  action: AgentAction
  toolName: string | null
  result: unknown
  onStructuredAction: (
    action: 'GET_MENU' | 'ADD_TO_CART',
    arguments_: Record<string, unknown>,
  ) => void | Promise<void>
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function asRecord(value: unknown): Record<string, unknown> {
  return isRecord(value) ? value : {}
}

function asArray(value: unknown): unknown[] {
  return Array.isArray(value) ? value : []
}

function asText(value: unknown, fallback = '—'): string {
  return typeof value === 'string' && value.trim() ? value : fallback
}

function asNumber(value: unknown): number | null {
  return typeof value === 'number' && Number.isFinite(value) ? value : null
}

function asBoolean(value: unknown): boolean | null {
  return typeof value === 'boolean' ? value : null
}

function formatInr(value: unknown): string {
  const amount = asNumber(value)
  return amount === null
    ? '—'
    : `₹${amount.toLocaleString('en-IN', { maximumFractionDigits: 2 })}`
}

function formatTimestamp(value: unknown): string {
  if (typeof value !== 'string' || !value) return '—'
  const date = new Date(value)
  return Number.isNaN(date.getTime())
    ? value
    : date.toLocaleString(undefined, {
        dateStyle: 'medium',
        timeStyle: 'short',
      })
}

function priceBand(value: unknown): string {
  const band = asNumber(value)
  return band === null ? 'Price band unavailable' : `Price band ${band}`
}

export function AgentResultRenderer({
  action,
  toolName,
  result,
  onStructuredAction,
}: Props) {
  const data = asRecord(result)
  if (Object.keys(data).length === 0) return null

  
  if (action === 'SEARCH_RESTAURANTS') {
    const restaurants = asArray(data.restaurants)

    return (
      <div className="result-card restaurant-results" aria-label="Restaurant results">
        <div className="result-heading">
          <span>{asText(data.city, 'Restaurants')}</span>
          <strong>{asNumber(data.restaurants_found) ?? restaurants.length} results</strong>
        </div>

        {restaurants.length === 0 ? (
          <p className="result-empty">No matching restaurants are available.</p>
        ) : (
          <div className="result-list">
            {restaurants.map((raw, index) => {
              const restaurant = asRecord(raw)
              const eta = asNumber(restaurant.delivery_eta_minutes)
              const etaAvailable = asBoolean(restaurant.eta_available) === true

              return (
                <article
                  className="result-row restaurant-result-row"
                  key={asText(restaurant.id, String(index))}
                >
                  <div className="restaurant-card-main">
                    <div className="restaurant-title-group">
                      <strong>{asText(restaurant.name)}</strong>
                      <span>
                        {asText(restaurant.cuisine)} · {asText(restaurant.city)}
                      </span>
                    </div>

                    <div className="restaurant-meta-top">
                      {asNumber(restaurant.rating) !== null && (
                        <span>Rating {asNumber(restaurant.rating)}</span>
                      )}
                      <span>{priceBand(restaurant.price_band)}</span>
                      <span>
                        {asBoolean(restaurant.is_open) ? 'Open' : 'Closed/unavailable'}
                      </span>
                    </div>
                  </div>

                  <div className="restaurant-card-bottom">
                    <div className="restaurant-meta-bottom">
                      <span className="restaurant-eta">
                        {etaAvailable && eta !== null
                          ? `~${eta} min estimated delivery`
                          : 'ETA unavailable'}
                      </span>

                      {asNumber(restaurant.safe_dish_count) !== null && (
                        <span className="restaurant-safe-count">
                          {asNumber(restaurant.safe_dish_count)} safe dishes
                        </span>
                      )}
                    </div>

                    <button
                      type="button"
                      className="result-action-button"
                      disabled={
                        typeof restaurant.id !== 'string' &&
                        typeof restaurant.id !== 'number'
                      }
                      onClick={() => {
                        void onStructuredAction('GET_MENU', {
                          restaurant_id: String(restaurant.id),
                        })
                      }}
                    >
                      View Menu →
                    </button>
                  </div>
                </article>
              )
            })}
          </div>
        )}
      </div>
    )
  }


  if (action === 'GET_MENU') {
    const menu = asArray(data.menu)
    return (
      <div className="result-card" aria-label="Menu results">
        <div className="result-heading">
          <span>{asText(data.restaurant_name)}</span>
          <strong>{asNumber(data.menu_count) ?? menu.length} dishes</strong>
        </div>
        {asBoolean(data.is_open) !== null
          ? <p className="preview-address">{asBoolean(data.is_open) ? 'Restaurant open' : 'Restaurant closed'}</p>
          : null}
        {menu.length === 0 ? (
          <p className="result-empty">No dishes match the current menu filters.</p>
        ) : (
          <div className="result-list">
            {menu.map((raw, index) => {
              const dish = asRecord(raw)
              const delivery = asRecord(dish.delivery)
              const allergens = asArray(dish.allergens)
                .filter((item): item is string => typeof item === 'string')
              const eta = asNumber(delivery.eta_minutes)
const etaAvailable = asBoolean(delivery.eta_available) === true
              const prep = asNumber(dish.preparation_time_minutes)
                ?? asNumber(delivery.prep_minutes)
              return (
                <article className="result-row" key={asText(dish.id, String(index))}>
                  <div>
                    <strong>{asText(dish.name)}</strong>
                    <span>
                      {asText(dish.veg_type)}
                      {asNumber(dish.rating) !== null ? ` · Rating ${asNumber(dish.rating)}` : ''}
                      {asBoolean(dish.jain_friendly) ? ' · Jain friendly' : ''}
                      {asNumber(dish.spice_level) !== null ? ` · Spice ${asNumber(dish.spice_level)}/5` : ''}
                    </span>
                    {allergens.length > 0
                      ? <small>Allergens: {allergens.join(', ')}</small>
                      : <small>No listed allergens</small>}
                  </div>
                  <div className="result-meta">
  <span>{formatInr(dish.price)}</span>
  {prep !== null ? <span>{prep} min prep</span> : null}
<span>
  {etaAvailable && eta !== null
    ? `~${eta} min estimated delivery`
    : 'ETA unavailable'}
</span>

  <button
    type="button"
    className="result-action-button"
    disabled={
      typeof dish.id !== 'string' &&
      typeof dish.id !== 'number'
    }
    onClick={() =>
      onStructuredAction('ADD_TO_CART', {
        dish_id: String(dish.id),
        quantity: 1,
      })
    }
  >
    + Add to Cart
  </button>
</div>
                </article>
              )
            })}
          </div>
        )}
      </div>
    )
  }

  if (action === 'ADD_TO_CART') {
    const cartResult = data as unknown as Partial<AddToCartResult>
    return (
      <div className="result-card" aria-label="Cart updated">
        <div className="result-heading">
          <span>{asText(cartResult.dish_name, 'Cart updated')}</span>
          <strong>{formatInr(cartResult.cart_total)}</strong>
        </div>
        <div className="result-row">
          <div>
            <strong>{asText(cartResult.message, 'Item updated')}</strong>
            {cartResult.dish_id ? <span>Dish {cartResult.dish_id}</span> : null}
          </div>
          <div className="result-meta">
            {cartResult.quantity !== undefined ? <span>Qty {cartResult.quantity}</span> : null}
            {cartResult.unit_price !== undefined ? <span>{formatInr(cartResult.unit_price)} each</span> : null}
            {cartResult.subtotal !== undefined ? <span>{formatInr(cartResult.subtotal)} subtotal</span> : null}
          </div>
        </div>
      </div>
    )
  }

  if (action === 'VIEW_CART') {
    const cart = data as unknown as Partial<ViewCartResult>
    const items = asArray(cart.items)
    return (
      <div className="result-card" aria-label="Cart contents">
        <div className="result-heading">
          <span>Your cart</span>
          <strong>{formatInr(cart.total_amount)}</strong>
        </div>
        {asNumber(cart.item_count) !== null
          ? <p className="preview-address">{asNumber(cart.item_count)} cart items</p>
          : null}
        {items.length === 0 ? (
          <p className="result-empty">The cart is empty.</p>
        ) : (
          <div className="result-list">
            {items.map((raw, index) => {
              const item = asRecord(raw)
              return (
                <article className="result-row" key={asText(item.dish_id, String(index))}>
                  <div>
                    <strong>{asText(item.dish_name)}</strong>
                    {item.restaurant_name ? <span>{asText(item.restaurant_name)}</span> : null}
                  </div>
                  <div className="result-meta">
                    {asNumber(item.quantity) !== null ? <span>Qty {asNumber(item.quantity)}</span> : null}
                    {asNumber(item.unit_price) !== null ? <span>{formatInr(item.unit_price)} each</span> : null}
                    {asNumber(item.subtotal) !== null ? <strong>{formatInr(item.subtotal)}</strong> : null}
                  </div>
                </article>
              )
            })}
          </div>
        )}
      </div>
    )
  }

  
  if (action === 'PREVIEW_ORDER') {
    const preview = data as unknown as Partial<PreviewOrderResult> & {
  success?: boolean
  error?: unknown
}
    const items = asArray(preview.items)

    // Display expected checkout rejections as errors, not previews.
    const previewError =
  (preview as { error?: unknown }).error
  if (preview.success === false || previewError) {
      return (
        <div className="result-card" aria-label="Order preview unavailable">
          <p className="result-empty">
            {asText(
              previewError,
              'Your cart is empty. Add items before previewing your order.',
            )}
          </p>
        </div>
      )
    }

    return (
      <div className="result-card preview-card" aria-label="Order preview">
        <div className="result-heading">
          <span>Order preview</span>
          <strong>{formatInr(preview.total_amount)}</strong>
        </div>
        {preview.restaurant_name ? (
          <p className="preview-restaurant">{preview.restaurant_name}</p>
        ) : null}
        {items.length > 0 ? (
          <div className="result-list">
            {items.map((raw, index) => {
              const item = asRecord(raw)
              return (
                <article className="result-row" key={asText(item.dish_id, String(index))}>
                  <div>
                    <strong>{asText(item.dish_name)}</strong>
                    {asNumber(item.quantity) !== null ? <span>Qty {asNumber(item.quantity)}</span> : null}
                  </div>
                  <strong>{formatInr(item.subtotal)}</strong>
                </article>
              )
            })}
          </div>
        ) : (
          <p className="result-empty">No preview items are available.</p>
        )}
        {preview.delivery_address ? (
          <p className="preview-address">Deliver to: {preview.delivery_address}</p>
        ) : null}
        {preview.expires_at ? (
          <p className="preview-address">Preview expires: {formatTimestamp(preview.expires_at)}</p>
        ) : preview.expires_in_minutes !== undefined ? (
          <p className="preview-address">Preview expires in {preview.expires_in_minutes} minutes</p>
        ) : null}
        {preview.requires_extra_confirmation
          ? <p className="high-value-note">This preview exceeds ₹2,000 and requires additional confirmation.</p>
          : null}
      </div>
    )
  }


  if (action === 'PLACE_ORDER') {
    const placed = data as unknown as Partial<PlaceOrderResult>
    const items = asArray(placed.items)
    return (
      <div className="result-card" aria-label="Placed order">
        <div className="result-heading">
          <span>{placed.order_id !== undefined ? `Order #${placed.order_id}` : 'Order placed'}</span>
          <strong>{formatInr(placed.total_amount)}</strong>
        </div>
        <dl className="detail-grid">
          {placed.status ? <div><dt>Status</dt><dd>{placed.status}</dd></div> : null}
          {placed.restaurant_name ? <div><dt>Restaurant</dt><dd>{placed.restaurant_name}</dd></div> : null}
          {placed.delivery_address ? <div><dt>Delivery</dt><dd>{placed.delivery_address}</dd></div> : null}
          {placed.created_at ? <div><dt>Created</dt><dd>{formatTimestamp(placed.created_at)}</dd></div> : null}
        </dl>
        {items.length > 0 ? (
          <div className="result-list placed-items">
            {items.map((raw, index) => {
              const item = asRecord(raw)
              return (
                <article className="result-row" key={asText(item.dish_id, String(index))}>
                  <div><strong>{asText(item.dish_name)}</strong></div>
                  <div className="result-meta">
                    {asNumber(item.quantity) !== null ? <span>Qty {asNumber(item.quantity)}</span> : null}
                    <strong>{formatInr(item.subtotal)}</strong>
                  </div>
                </article>
              )
            })}
          </div>
        ) : null}
      </div>
    )
  }

  if (action === 'TRACK_ORDER') {
    const tracked = data as unknown as Partial<TrackOrderResult>
    const items = asArray(tracked.items)
    const statuses = asArray(tracked.status_sequence).filter(
      (status): status is string => typeof status === 'string',
    )
    return (
      <div className="result-card" aria-label="Order tracking">
        <div className="result-heading">
          <span>{tracked.order_id !== undefined ? `Order #${tracked.order_id}` : 'Order tracking'}</span>
          <strong>{asText(tracked.status)}</strong>
        </div>
        {tracked.restaurant_name ? (
          <p className="preview-restaurant">{tracked.restaurant_name}</p>
        ) : null}
        {statuses.length > 0 ? (
          <div className="status-sequence">
            {statuses.map((status) => (
              <span className={status === tracked.status ? 'status-current' : ''} key={status}>
                {status}
              </span>
            ))}
          </div>
        ) : null}
        <dl className="detail-grid">
          {tracked.total_amount !== undefined
            ? <div><dt>Total</dt><dd>{formatInr(tracked.total_amount)}</dd></div>
            : null}
          {tracked.delivery_address
            ? <div><dt>Delivery</dt><dd>{tracked.delivery_address}</dd></div>
            : null}
          {tracked.created_at
            ? <div><dt>Created</dt><dd>{formatTimestamp(tracked.created_at)}</dd></div>
            : null}
          {tracked.updated_at
            ? <div><dt>Updated</dt><dd>{formatTimestamp(tracked.updated_at)}</dd></div>
            : null}
          {tracked.can_cancel !== undefined
            ? <div><dt>Cancellation</dt><dd>{tracked.can_cancel ? 'Available' : 'Unavailable'}</dd></div>
            : null}
          {tracked.is_final !== undefined
            ? <div><dt>Final status</dt><dd>{tracked.is_final ? 'Yes' : 'No'}</dd></div>
            : null}
        </dl>
        {items.length > 0 ? (
          <div className="result-list placed-items">
            {items.map((raw, index) => {
              const item = asRecord(raw)
              return (
                <article className="result-row" key={asText(item.dish_id, String(index))}>
                  <div><strong>{asText(item.dish_name)}</strong></div>
                  <div className="result-meta">
                    {asNumber(item.quantity) !== null ? <span>Qty {asNumber(item.quantity)}</span> : null}
                    <strong>{formatInr(item.subtotal)}</strong>
                  </div>
                </article>
              )
            })}
          </div>
        ) : null}
      </div>
    )
  }

  if (action === 'CANCEL_ORDER') {
    const cancelled = data as unknown as Partial<CancelOrderResult>
    return (
      <div className="result-card" aria-label="Cancellation result">
        <div className="result-heading">
          <span>{cancelled.order_id !== undefined ? `Order #${cancelled.order_id}` : 'Cancellation'}</span>
          <strong>{asText(cancelled.new_status ?? cancelled.status)}</strong>
        </div>
        <dl className="detail-grid">
          {cancelled.previous_status
            ? <div><dt>Previous status</dt><dd>{cancelled.previous_status}</dd></div>
            : null}
          {cancelled.updated_at
            ? <div><dt>Updated</dt><dd>{formatTimestamp(cancelled.updated_at)}</dd></div>
            : null}
          {cancelled.cancellation_success !== undefined
            ? <div><dt>Cancellation</dt><dd>{cancelled.cancellation_success ? 'Successful' : 'Unsuccessful'}</dd></div>
            : null}
        </dl>
        {cancelled.message ? <p className="preview-address">{cancelled.message}</p> : null}
      </div>
    )
  }

  if (action === 'ASK_QUESTION') return null

  if (toolName) {
    return (
      <div className="result-card">
        <p className="result-empty">The result is available, but no detailed renderer is required.</p>
      </div>
    )
  }

  return null
}
