import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import type { UserProfile } from '../types/auth'
import type {
  GroupDetails,
  GroupDish,
  GroupPreview,
  GroupRestaurant,
} from '../types/groupOrder'
import { groupOrderService } from '../services/groupOrderService'
import './group-order.css'

type Props = {
  getAccessToken: () => string | null
  user: UserProfile | null
}

export function GroupOrderPage({ getAccessToken, user }: Props) {
  const [restaurants, setRestaurants] = useState<GroupRestaurant[]>([])
  const [restaurantId, setRestaurantId] = useState('')
  const [group, setGroup] = useState<GroupDetails | null>(null)
  const [menu, setMenu] = useState<GroupDish[]>([])
  const [inviteInput, setInviteInput] = useState('')
  const [inviteToken, setInviteToken] = useState('')
  const [preview, setPreview] = useState<GroupPreview | null>(null)
  const previewRef = useRef<HTMLElement | null>(null)
  const [confirmHighValue, setConfirmHighValue] = useState(false)
  const [orderMessage, setOrderMessage] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')


  const isCreator = !!group && group.creator_user_id === user?.id
  const myParticipant = group?.participants.find(
    (participant) => participant.user_id === user?.id,
  )

  const myItems = myParticipant?.items ?? []
  const mySubtotal = myParticipant?.subtotal ?? 0

  const money = (amount: number) =>
    `\u20B9${Number(amount).toLocaleString('en-IN')}`

  useEffect(() => {
    if (preview) {
      previewRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
    }
  }, [preview])

  const runAction = async (action: () => Promise<void>) => {
    setError('')
    setNotice('')
    setLoading(true)
    try {
      await action()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Something went wrong.')
    } finally {
      setLoading(false)
    }
  }

  const loadRestaurants = useCallback(async () => {
    const accessToken = getAccessToken()
    if (!accessToken) return
    try {
      const result = await groupOrderService.getRestaurants(accessToken)
      setRestaurants(result.restaurants ?? [])
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not load restaurants.')
    }
  }, [getAccessToken])

  useEffect(() => {
    void loadRestaurants()
  }, [loadRestaurants])

  const loadGroup = async (
    groupId: string,
    accessToken: string,
    knownRestaurantId?: string,
  ) => {
    const details = await groupOrderService.getGroup(accessToken, groupId)
    setGroup(details)
    setPreview(null)
    setOrderMessage('')

    let availableRestaurants = restaurants

    if (
      !knownRestaurantId &&
      !availableRestaurants.some(
        (restaurant) => restaurant.name === details.restaurant,
      )
    ) {
      const result = await groupOrderService.getRestaurants(accessToken)
      availableRestaurants = result.restaurants ?? []
      setRestaurants(availableRestaurants)
    }

    const matchingRestaurant = knownRestaurantId
      ? availableRestaurants.find((restaurant) => restaurant.id === knownRestaurantId)
      : availableRestaurants.find(
          (restaurant) => restaurant.name === details.restaurant,
        )

    if (matchingRestaurant) {
      setRestaurantId(matchingRestaurant.id)
      const result = await groupOrderService.getMenu(
        accessToken,
        matchingRestaurant.id,
      )
      setMenu(result.menu ?? [])
    } else {
      setRestaurantId('')
      setMenu([])
    }
  }

  const createGroup = () => runAction(async () => {
    const accessToken = getAccessToken()
    if (!accessToken) throw new Error('Please sign in again.')
    if (!restaurantId) throw new Error('Choose a restaurant first.')

    const created = await groupOrderService.create(
      accessToken,
      restaurantId,
      user?.address,
    )
    setInviteToken(created.invite_token)
    await loadGroup(created.group_id, accessToken, restaurantId)
    setNotice('Your group is ready. Share the invite code with everyone.')
  })

  const joinGroup = () => runAction(async () => {
    const accessToken = getAccessToken()
    if (!accessToken) throw new Error('Please sign in again.')
    if (!inviteInput.trim()) throw new Error('Enter an invite code.')

    const joined = await groupOrderService.join(
      accessToken,
      inviteInput.trim(),
    )
    await loadGroup(joined.group_id, accessToken)
    setInviteInput('')
    setNotice(joined.message)
  })

  const refreshGroup = async () => {
    const accessToken = getAccessToken()
    if (!accessToken || !group) return
    await loadGroup(group.group_id, accessToken)
  }

  const addDish = (dish: GroupDish) => runAction(async () => {
    const accessToken = getAccessToken()
    if (!accessToken || !group) throw new Error('Your group session has expired.')
    await groupOrderService.addItem(accessToken, group.group_id, dish.id)
    await refreshGroup()
    setNotice(`${dish.name} added to your selections.`)
  })

  const changeQuantity = (dishId: string, quantity: number) =>
    runAction(async () => {
      const accessToken = getAccessToken()
      if (!accessToken || !group) throw new Error('Your group session has expired.')
      if (quantity <= 0) {
        await groupOrderService.removeItem(accessToken, group.group_id, dishId)
      } else {
        await groupOrderService.updateItem(
          accessToken,
          group.group_id,
          dishId,
          quantity,
        )
      }
      await refreshGroup()
    })

  const createPreview = () => runAction(async () => {
    const accessToken = getAccessToken()
    if (!accessToken || !group) throw new Error('Your group session has expired.')
    const result = await groupOrderService.preview(accessToken, group.group_id)
    setPreview(result)
    setConfirmHighValue(false)
    setNotice('Review the combined order before placing it.')
  })

  const placeOrder = () => runAction(async () => {
    const accessToken = getAccessToken()
    if (!accessToken || !group || !preview) {
      throw new Error('Create a fresh order preview first.')
    }
    const result = await groupOrderService.place(
      accessToken,
      group.group_id,
      preview.confirmation_id,
      confirmHighValue,
    )
    setOrderMessage(
      `Order #${result.order_id} placed successfully · ${money(result.total_amount)}`,
    )
    setGroup({ ...group, status: result.status })
    setPreview(null)
    setInviteToken('')
    setNotice('')
  })

  const copyInvite = async () => {
    try {
      await navigator.clipboard.writeText(inviteToken)
      setNotice('Invite code copied.')
    } catch {
      setError('Could not copy automatically. Select and copy the invite code.')
    }
  }

  const currentRestaurant = useMemo(
    () => restaurants.find((restaurant) => restaurant.id === restaurantId),
    [restaurants, restaurantId],
  )

  const selectedQuantity = (dishId: string) =>
    myItems.find((item) => item.dish_id === dishId)?.quantity ?? 0

  return (
    <main className="tg-group-page">
      <header className="tg-group-heading">
        <div>
          <span className="tg-group-eyebrow">GOOD FOOD, BETTER TOGETHER</span>
          <h1>Group Order</h1>
          <p>Bring everyone’s cravings together in one order.</p>
        </div>
        {group && (
          <button
            className="tg-group-secondary"
            type="button"
            disabled={loading}
            onClick={() => void runAction(refreshGroup)}
          >
            Refresh group
          </button>
        )}
      </header>

      {error && <div className="tg-group-alert tg-group-error">{error}</div>}
      {notice && <div className="tg-group-alert tg-group-notice">{notice}</div>}
      {orderMessage && (
        <div className="tg-group-success">
          <span aria-hidden="true">?</span>
          <div>
            <strong>All set!</strong>
            <p>{orderMessage}</p>
          </div>
        </div>
      )}

      {!group && (
        <section className="tg-group-entry-grid">
          <article className="tg-group-panel">
            <span className="tg-group-step">01 · START A GROUP</span>
            <h2>Host a food party</h2>
            <p>Choose a restaurant in {user?.city || 'your city'} and invite your people.</p>
            <label htmlFor="tg-restaurant">Choose restaurant</label>
            <select
              id="tg-restaurant"
              value={restaurantId}
              onChange={(event) => setRestaurantId(event.target.value)}
              disabled={loading}
            >
              <option value="">Select a restaurant</option>
              {restaurants.filter((restaurant) => restaurant.is_open).map((restaurant) => (
                <option key={restaurant.id} value={restaurant.id}>
                  {restaurant.name} ({restaurant.cuisine})
                </option>
              ))}
            </select>
            {currentRestaurant && (
              <p className="tg-group-muted">
                ? {currentRestaurant.rating.toFixed(1)} · {currentRestaurant.city}
              </p>
            )}
            <button
              className="tg-group-primary"
              type="button"
              disabled={loading || !restaurantId}
              onClick={() => void createGroup()}
            >
              {loading ? 'Please wait…' : 'Create group'}
            </button>
            <p className="tg-group-footnote">
              Your saved delivery address will be used for the group order.
            </p>
          </article>

          <article className="tg-group-panel tg-group-join-panel">
            <span className="tg-group-step">02 · JOIN A GROUP</span>
            <h2>Joining the feast?</h2>
            <p>Enter the invite code shared by your friend.</p>
            <label htmlFor="tg-invite">Invite code</label>
            <input
              id="tg-invite"
              value={inviteInput}
              onChange={(event) => setInviteInput(event.target.value)}
              placeholder="Paste your invite code"
              disabled={loading}
            />
            <button
              className="tg-group-primary"
              type="button"
              disabled={loading || !inviteInput.trim()}
              onClick={() => void joinGroup()}
            >
              {loading ? 'Joining…' : 'Join group'}
            </button>
            <p className="tg-group-footnote">
              Group members must be in the same city.
            </p>
          </article>
        </section>
      )}

      {group && (
        <>
          <section className="tg-group-overview">
            <div>
              <span className="tg-group-step">YOUR GROUP</span>
              <h2>{group.restaurant || 'Group restaurant'}</h2>
              <p>{group.city} · {group.participant_count}/{group.participant_limit} members</p>
              <span className={`tg-group-status ${group.status === 'OPEN' ? '' : 'tg-group-closed'}`}>
                {group.status}
              </span>
            </div>
            <div className="tg-group-invite">
              <span>INVITE CODE</span>
              <strong>{inviteToken || 'Available with the host'}</strong>
              {inviteToken && (
                <button type="button" onClick={() => void copyInvite()}>
                  Copy code
                </button>
              )}
            </div>
          </section>

          <div className="tg-group-content-grid">
            <section className="tg-group-panel tg-group-menu-panel">
              <div className="tg-group-section-heading">
                <div>
                  <span className="tg-group-step">PICK YOUR FAVOURITES</span>
                  <h2>Restaurant menu</h2>
                </div>
                <span>{menu.length} dishes</span>
              </div>

              {menu.length === 0 && (
                <p className="tg-group-muted">
                  Menu unavailable. Refresh the group or check that the restaurant is listed.
                </p>
              )}

              <div className="tg-group-dish-list">
                {menu.map((dish) => {
                  const quantity = selectedQuantity(dish.id)
                  return (
                    <article className="tg-group-dish" key={dish.id}>
                      <div className="tg-group-dish-info">
                        <span className={`tg-group-food-mark ${dish.veg_type === 'veg' ? 'tg-group-veg' : 'tg-group-nonveg'}`} />
                        <div>
                          <strong>{dish.name}</strong>
                          <span>{dish.jain_friendly ? 'Jain friendly · ' : ''}Spice {dish.spice_level}/5</span>
                        </div>
                      </div>
                      <div className="tg-group-dish-action">
                        <strong>{money(dish.price)}</strong>
                        {quantity === 0 ? (
                          <button
                            type="button"
                            disabled={loading || group.status !== 'OPEN'}
                            onClick={() => void addDish(dish)}
                          >
                            + Add
                          </button>
                        ) : (
                          <div className="tg-group-quantity">
                            <button
                              type="button"
                              disabled={loading || group.status !== 'OPEN'}
                              onClick={() => void changeQuantity(dish.id, quantity - 1)}
                              aria-label={`Remove one ${dish.name}`}
                            >-</button>
                            <span>{quantity}</span>
                            <button
                              type="button"
                              disabled={loading || group.status !== 'OPEN' || quantity >= 20}
                              onClick={() => void changeQuantity(dish.id, quantity + 1)}
                              aria-label={`Add one ${dish.name}`}
                            >+</button>
                          </div>
                        )}
                      </div>
                    </article>
                  )
                })}
              </div>
            </section>

            <aside className="tg-group-side-column">
              <section className="tg-group-panel">
                <span className="tg-group-step">THE CREW</span>
                <h2>Who's ordering</h2>
                <div className="tg-group-members">
                  {group.participants.map((participant) => (
                    <article className="tg-group-member" key={participant.user_id}>
                      <div>
                        <strong>{participant.name}</strong>
                        <span>
                          {participant.is_creator ? 'Host' : 'Member'} · {participant.items.length} items
                        </span>
                      </div>
                      <strong>{money(participant.subtotal)}</strong>
                    </article>
                  ))}
                </div>
              </section>

              <section className="tg-group-panel tg-group-your-order">
                <span className="tg-group-step">YOUR SELECTION</span>
                <h2>Your items</h2>
                {myItems.length === 0 ? (
                  <p className="tg-group-muted">Add dishes from the menu to get started.</p>
                ) : (
                  myItems.map((item) => (
                    <div className="tg-group-summary-line" key={item.dish_id}>
                      <span>{item.quantity} × {item.dish_name}</span>
                      <strong>{money(item.subtotal)}</strong>
                    </div>
                  ))
                )}
                <div className="tg-group-total">
                  <span>Your subtotal</span>
                  <strong>{money(mySubtotal)}</strong>
                </div>
                {isCreator && group.status === 'OPEN' && (
                  <button
                    className="tg-group-primary"
                    type="button"
                    disabled={loading || group.participants.every((person) => person.items.length === 0)}
                    onClick={() => void createPreview()}
                  >
                    Preview combined order
                  </button>
                )}
                {!isCreator && (
                  <p className="tg-group-footnote">
                    The host will review and place the combined order.
                  </p>
                )}
              </section>
            </aside>
          </div>

          {preview && (
            <section ref={previewRef} className="tg-group-panel tg-group-checkout">
              <span className="tg-group-step">FINAL REVIEW</span>
              <h2>Combined order preview</h2>
              {preview.items.map((item, index) => (
                <div className="tg-group-summary-line" key={`${item.dish_id}-${index}`}>
                  <span>{item.quantity} × {item.dish_name}</span>
                  <strong>{money(item.subtotal)}</strong>
                </div>
              ))}
              <div className="tg-group-total">
                <span>Group total</span>
                <strong>{money(preview.total_amount)}</strong>
              </div>
              <p className="tg-group-footnote">Delivering to: {preview.delivery_address}</p>
              {preview.requires_extra_confirmation && (
                <label className="tg-group-confirm-check">
                  <input
                    type="checkbox"
                    checked={confirmHighValue}
                    onChange={(event) => setConfirmHighValue(event.target.checked)}
                  />
                  I confirm this order exceeds \u20B92,000.
                </label>
              )}
              <button
                className="tg-group-primary"
                type="button"
                disabled={loading || (preview.requires_extra_confirmation && !confirmHighValue)}
                onClick={() => void placeOrder()}
              >
                {loading ? 'Placing order…' : 'Confirm and place group order'}
              </button>
              <p className="tg-group-footnote">
                This preview expires in {preview.expires_in_minutes} minutes.
              </p>
            </section>
          )}
        </>
      )}
    </main>
  )
}
