import math
from datetime import datetime, timedelta
from uuid import uuid4
from .config import is_demo_mode
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from .auth import get_current_user
from .database import get_db
from .models import (
    CartItem,
    Confirmation,
    Dish,
    Order,
    OrderItem,
    Restaurant,
    User,
)

router = APIRouter(prefix="/api", tags=["Twiggy Commerce"])

# Order progression used by the deterministic demo simulator.
ORDER_STATUSES = [
    "PLACED",
    "ACCEPTED",
    "PREPARING",
    "OUT_FOR_DELIVERY",
    "DELIVERED",
]
CANCELLABLE_STATUSES = {"PLACED", "ACCEPTED"}
FINAL_STATUSES = {"DELIVERED", "CANCELLED"}
MAX_CART_QUANTITY_PER_DISH = 20
HIGH_VALUE_THRESHOLD = 2000
CONFIRMATION_TTL_MINUTES = 10


# ---------------------------------------------------------------------------
# Request schemas
# ---------------------------------------------------------------------------

class AddToCartRequest(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=1, le=MAX_CART_QUANTITY_PER_DISH)


class UpdateCartRequest(BaseModel):
    quantity: int = Field(ge=1, le=MAX_CART_QUANTITY_PER_DISH)


class PlaceOrderRequest(BaseModel):
    confirmation_id: str
    # Must be true when the previewed order total exceeds ₹2,000.
    confirm_high_value: bool = False


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

def _normalise(value: str | None) -> str:
    normalised = (value or "").strip().lower()
    normalised = normalised.replace("_", " ").replace("-", " ")
    normalised = " ".join(normalised.split())

    city_aliases = {
        "bangalore": "bengaluru",
        "bengaluru": "bengaluru",
    }

    return city_aliases.get(normalised, normalised)


def _same_city(first: str | None, second: str | None) -> bool:
    return _normalise(first) == _normalise(second)


def is_dish_safe(dish: Dish, user: User) -> bool:
    """Return True only when the dish satisfies the user's saved profile."""
    diet = _normalise(user.diet)
    veg_type = _normalise(dish.veg_type)

    allowed_types = {
        "veg": {"veg"},
        "jain": {"veg"},
        "eggetarian": {"veg", "egg"},
        "nonveg": {"veg", "egg", "nonveg"},
    }

    if veg_type not in allowed_types.get(diet, set()):
        return False

    if diet == "jain" and not bool(dish.jain_friendly):
        return False

    user_allergens = {
        _normalise(item) for item in (user.allergens or []) if _normalise(item)
    }
    dish_allergens = {
        _normalise(item) for item in (dish.allergens or []) if _normalise(item)
    }

    return not user_allergens.intersection(dish_allergens)


def get_destination(user: User, db: Session):
    """
    Use only the user's saved delivery coordinates.
    If the address has not been geocoded, ETA is unavailable.
    """
    if user.lat is None or user.lng is None:
        return None

    return float(user.lat), float(user.lng)



def calculate_distance(lat1, lng1, lat2, lng2) -> float:
    """Haversine distance in kilometres."""
    radius_km = 6371.0
    lat1, lng1, lat2, lng2 = map(
        math.radians, [lat1, lng1, lat2, lng2]
    )
    dlat = lat2 - lat1
    dlng = lng2 - lng1

    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(lat1)
        * math.cos(lat2)
        * math.sin(dlng / 2) ** 2
    )
    return 2 * radius_km * math.asin(math.sqrt(a))


def delivery_estimate(restaurant: Restaurant, dish: Dish, destination):
    if (
        destination is None
        or restaurant.lat is None
        or restaurant.lng is None
    ):
        return {
            "distance_km": None,
            "travel_minutes": None,
            "prep_minutes": dish.prep_minutes,
            "eta_minutes": None,
            "eta_is_estimate": True,
            "eta_available": False,
        }

    straight_line_km = calculate_distance(
        restaurant.lat,
        restaurant.lng,
        destination[0],
        destination[1],
    )
    # Approximate road distance and average urban travel speed.
    road_distance_km = straight_line_km * 1.3
    travel_minutes = math.ceil((road_distance_km / 25.0) * 60)

    return {
        "distance_km": round(straight_line_km, 2),
        "travel_minutes": travel_minutes,
        "prep_minutes": dish.prep_minutes,
        "eta_minutes": int(dish.prep_minutes) + travel_minutes,
        "eta_is_estimate": True,
        "eta_available": True,
    }


def _get_user_order(order_id: int, user_id: int, db: Session):
    order = db.query(Order).filter(
        Order.id == order_id,
        Order.user_id == user_id,
    ).first()

    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    return order


def _cart_contents(user: User, db: Session):
    """Build a deterministic cart representation and total."""
    cart_rows = db.query(CartItem).filter(
        CartItem.user_id == user.id
    ).order_by(CartItem.dish_id.asc()).all()

    result = []
    total = 0

    for row in cart_rows:
        dish = db.query(Dish).filter(Dish.id == row.dish_id).first()
        if dish is None:
            # Do not silently charge for an orphaned cart row.
            continue

        subtotal = int(dish.price) * int(row.quantity)
        total += subtotal
        result.append({
            "dish_id": dish.id,
            "dish_name": dish.name,
            "quantity": row.quantity,
            "unit_price": dish.price,
            "subtotal": subtotal,
        })

    return cart_rows, result, total


def _validate_cart_for_checkout(user: User, db: Session):
    """Re-check all cart constraints immediately before preview/place."""
    cart_rows, snapshot, total = _cart_contents(user, db)

    if not cart_rows or not snapshot:
        raise HTTPException(status_code=400, detail="Your cart is empty")

    # Enforce the user's saved budget at checkout.
    if user.budget is not None and total > user.budget:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Cart total ₹{total} exceeds your profile budget "
                f"of ₹{user.budget}. Please remove items before checkout."
            ),
        )

    restaurant_ids = set()

    for row in cart_rows:
        dish = db.query(Dish).filter(Dish.id == row.dish_id).first()

        if dish is None or not is_dish_safe(dish, user):
            raise HTTPException(
                status_code=403,
                detail="Cart contains an unsafe or unavailable dish",
            )

        restaurant = db.query(Restaurant).filter(
            Restaurant.id == dish.restaurant_id
        ).first()

        if restaurant is None or not restaurant.is_open:
            raise HTTPException(
                status_code=400,
                detail="A restaurant in your cart is closed or unavailable",
            )

        if _normalise(restaurant.city) != _normalise(user.city):
            raise HTTPException(
                status_code=400,
                detail="A restaurant in your cart is outside your city",
            )

        restaurant_ids.add(restaurant.id)

    if len(restaurant_ids) > 1:
        raise HTTPException(
            status_code=400,
            detail="Please order from one restaurant at a time",
        )

    return cart_rows, snapshot, total

def _order_response(order: Order):
    return {
        "order_id": order.id,
        "status": order.status,
        "total_amount": order.total_amount,
        "delivery_address": order.delivery_address,
        "created_at": order.created_at,
        "updated_at": order.updated_at,
        "items": [
            {
                "dish_id": item.dish_id,
                "dish_name": item.dish_name,
                "quantity": item.quantity,
                "unit_price": item.unit_price,
                "subtotal": item.quantity * item.unit_price,
            }
            for item in order.items
        ],
    }


# ---------------------------------------------------------------------------
# Restaurant discovery
# ---------------------------------------------------------------------------

@router.get("/restaurants")
def search_restaurants(
    cuisine: str | None = None,
    dish_name: str | None = Query(default=None, max_length=100),
    min_rating: float = Query(default=0, ge=0, le=5),
    max_price_band: int | None = Query(default=None, ge=1, le=4),
    max_dish_price: int | None = None,
    min_spice_level: int | None = None,
    max_eta_minutes: int | None = Query(default=None, ge=1),
    only_open: bool = True,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = db.query(Restaurant).filter(
        func.lower(Restaurant.city) == _normalise(current_user.city),
        Restaurant.rating >= min_rating,
    )

    if cuisine:
        query = query.filter(
            func.lower(Restaurant.cuisine).contains(_normalise(cuisine))
        )

    dish_name = dish_name.strip() if dish_name else None

    if max_price_band is not None:
        query = query.filter(Restaurant.price_band <= max_price_band)

    if only_open:
        query = query.filter(Restaurant.is_open.is_(True))

    destination = get_destination(current_user, db)
    eta_filter_unavailable = (
        max_eta_minutes is not None and destination is None
    )
    results = []

    for restaurant in query.all():
        dishes = db.query(Dish).filter(
            Dish.restaurant_id == restaurant.id
        ).all()
        safe_dishes = [
    dish for dish in dishes
    if is_dish_safe(dish, current_user)
    and (
        dish_name is None
        or any(
            _normalise(term) in _normalise(dish.name)
            for term in dish_name.split("|")
            if term.strip()
        )
    )
    and (
        max_dish_price is None
        or dish.price <= max_dish_price
    )
    and (
        min_spice_level is None
        or (
            dish.spice_level is not None
            and dish.spice_level >= min_spice_level
        )
    )
]

        if not safe_dishes:
            continue

        estimates = [
            delivery_estimate(restaurant, dish, destination)
            for dish in safe_dishes
        ]
        known_etas = [
            estimate["eta_minutes"]
            for estimate in estimates
            if estimate["eta_minutes"] is not None
        ]
        fastest_eta = min(known_etas) if known_etas else None

        if max_eta_minutes is not None and (
            fastest_eta is None or fastest_eta > max_eta_minutes
        ):
            continue

        results.append({
            "id": restaurant.id,
            "name": restaurant.name,
            "city": restaurant.city,
            "cuisine": restaurant.cuisine,
            "description": restaurant.description,
            "rating": restaurant.rating,
            "price_band": restaurant.price_band,
            "is_open": restaurant.is_open,
            "safe_dish_count": len(safe_dishes),
            "delivery_eta_minutes": fastest_eta,
            "eta_is_estimate": True,
            "eta_available": fastest_eta is not None,
        })

    results.sort(
        key=lambda item: (
            item["delivery_eta_minutes"] is None,
            item["delivery_eta_minutes"] or float("inf"),
            -(item["rating"] or 0),
        )
    )

    return {
        "city": current_user.city,
        "diet": current_user.diet,
        "restaurants_found": len(results),
        "restaurants": results,
        "eta_filter_unavailable": eta_filter_unavailable,
        "message": (
            "ETA filtering is unavailable because your saved delivery address "
            "has no verified coordinates. Update your delivery address to use "
            "a maximum delivery-time filter."
            if eta_filter_unavailable
            else None
        ),
    }


@router.get("/restaurants/{restaurant_id}/menu")
def get_menu(
    restaurant_id: str,
    min_price: int | None = Query(default=None, ge=0),
    max_price: int | None = Query(default=None, ge=0),
    min_spice_level: int | None = Query(default=None, ge=0, le=5),
    dish_name: str | None = Query(default=None, max_length=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    restaurant = db.query(Restaurant).filter(
        Restaurant.id == restaurant_id
    ).first()

    if restaurant is None or _normalise(restaurant.city) != _normalise(current_user.city):
        raise HTTPException(
            status_code=404,
            detail="Restaurant not found in your city",
        )

    if min_price is not None and max_price is not None and min_price > max_price:
        raise HTTPException(
            status_code=422,
            detail="min_price cannot exceed max_price",
        )

    query = db.query(Dish).filter(Dish.restaurant_id == restaurant_id)

    if min_price is not None:
        query = query.filter(Dish.price >= min_price)
    if max_price is not None:
        query = query.filter(Dish.price <= max_price)

    if min_spice_level is not None:
        query = query.filter(Dish.spice_level >= min_spice_level)

    dishes = query.order_by(Dish.price.asc(), Dish.id.asc()).all()
    safe_dishes = [
        dish for dish in dishes if is_dish_safe(dish, current_user)
    ]
    if dish_name and dish_name.strip():
        dish_name_normalised = _normalise(dish_name.strip())
        safe_dishes = [
            dish for dish in safe_dishes
            if dish_name_normalised in _normalise(dish.name)
        ]
    destination = get_destination(current_user, db)

    menu = []
    for dish in safe_dishes:
        menu.append({
            "id": dish.id,
            "name": dish.name,
            "veg_type": dish.veg_type,
            "jain_friendly": dish.jain_friendly,
            "spice_level": dish.spice_level,
            "allergens": dish.allergens or [],
            "price": dish.price,
            "rating": dish.rating,
            "delivery": delivery_estimate(restaurant, dish, destination),
        })

    return {
        "restaurant_id": restaurant.id,
        "restaurant_name": restaurant.name,
        "is_open": restaurant.is_open,
        "user_diet": current_user.diet,
        "menu_count": len(menu),
        "menu": menu,
    }


# ---------------------------------------------------------------------------
# Cart operations
# ---------------------------------------------------------------------------

@router.post("/cart/items")
def add_to_cart(
    request: AddToCartRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    dish = db.query(Dish).filter(Dish.id == request.dish_id).first()
    if dish is None:
        raise HTTPException(status_code=404, detail="Dish not found")

    if not is_dish_safe(dish, current_user):
        raise HTTPException(
            status_code=403,
            detail="This dish violates your dietary or allergen restrictions",
        )

    restaurant = db.query(Restaurant).filter(
        Restaurant.id == dish.restaurant_id
    ).first()

    if (
        restaurant is None
        or not restaurant.is_open
        or _normalise(restaurant.city) != _normalise(current_user.city)
    ):
        raise HTTPException(
            status_code=400,
            detail="Restaurant is closed or unavailable in your city",
        )

    item = db.query(CartItem).filter(
        CartItem.user_id == current_user.id,
        CartItem.dish_id == dish.id,
    ).first()

    new_quantity = request.quantity + (item.quantity if item else 0)
    if new_quantity > MAX_CART_QUANTITY_PER_DISH:
        raise HTTPException(
            status_code=422,
            detail=f"Maximum quantity per dish is {MAX_CART_QUANTITY_PER_DISH}",
        )

    if item:
        item.quantity = new_quantity
    else:
        item = CartItem(
            user_id=current_user.id,
            dish_id=dish.id,
            quantity=request.quantity,
        )
        db.add(item)

    db.commit()
    db.refresh(item)

    return {
        "message": "Item added to cart successfully",
        "dish_id": dish.id,
        "dish_name": dish.name,
        "quantity": item.quantity,
        "unit_price": dish.price,
        "subtotal": dish.price * item.quantity,
    }


@router.get("/cart")
def view_cart(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _, items, total = _cart_contents(current_user, db)
    return {
        "user_id": current_user.id,
        "item_count": len(items),
        "total_amount": total,
        "items": items,
    }


@router.put("/cart/items/{dish_id}")
def update_cart_item(
    dish_id: str,
    request: UpdateCartRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    item = db.query(CartItem).filter(
        CartItem.user_id == current_user.id,
        CartItem.dish_id == dish_id,
    ).first()

    if item is None:
        raise HTTPException(status_code=404, detail="Cart item not found")

    dish = db.query(Dish).filter(Dish.id == dish_id).first()
    if dish is None or not is_dish_safe(dish, current_user):
        raise HTTPException(
            status_code=403,
            detail="This dish is no longer available for your dietary profile",
        )

    restaurant = db.query(Restaurant).filter(
        Restaurant.id == dish.restaurant_id
    ).first()
    if (
        restaurant is None
        or not restaurant.is_open
        or _normalise(restaurant.city) != _normalise(current_user.city)
    ):
        raise HTTPException(
            status_code=400,
            detail="Restaurant is closed or unavailable in your city",
        )

    item.quantity = request.quantity
    db.commit()
    db.refresh(item)

    return {
        "message": "Cart quantity updated",
        "dish_id": dish_id,
        "quantity": item.quantity,
        "subtotal": dish.price * item.quantity,
    }


@router.delete("/cart/items/{dish_id}")
def remove_cart_item(
    dish_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    item = db.query(CartItem).filter(
        CartItem.user_id == current_user.id,
        CartItem.dish_id == dish_id,
    ).first()

    if item is None:
        raise HTTPException(status_code=404, detail="Cart item not found")

    db.delete(item)
    db.commit()
    return {"message": "Item removed from cart", "dish_id": dish_id}


@router.delete("/cart")
def clear_cart(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    deleted_count = db.query(CartItem).filter(
        CartItem.user_id == current_user.id
    ).delete(synchronize_session=False)
    db.commit()

    return {
        "message": "Cart cleared",
        "deleted_item_count": deleted_count,
    }


# ---------------------------------------------------------------------------
# Order preview and confirmation
# ---------------------------------------------------------------------------

@router.post("/orders/preview")
def preview_order(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _, snapshot, total = _validate_cart_for_checkout(current_user, db)

    confirmation_id = str(uuid4())
    confirmation = Confirmation(
        id=confirmation_id,
        user_id=current_user.id,
        cart_snapshot=snapshot,
        total_amount=total,
        expires_at=datetime.utcnow() + timedelta(
            minutes=CONFIRMATION_TTL_MINUTES
        ),
    )

    db.add(confirmation)
    db.commit()

    return {
        "message": "Order preview created. Review it before confirming.",
        "confirmation_id": confirmation_id,
        "expires_in_minutes": CONFIRMATION_TTL_MINUTES,
        "items": snapshot,
        "total_amount": total,
        "profile_budget": current_user.budget,
        "exceeds_profile_budget": (
            total > current_user.budget
            if current_user.budget is not None
            else False
        ),
        "requires_extra_confirmation": total > HIGH_VALUE_THRESHOLD,
        "delivery_address": current_user.address or current_user.city,
    }


# ---------------------------------------------------------------------------
# Place order - confirmation ID is mandatory
# ---------------------------------------------------------------------------

@router.post("/orders/place")
def place_order(
    request: PlaceOrderRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    confirmation = db.query(Confirmation).filter(
        Confirmation.id == request.confirmation_id,
        Confirmation.user_id == current_user.id,
    ).first()

    if confirmation is None:
        raise HTTPException(
            status_code=404,
            detail="Invalid confirmation ID",
        )

    if confirmation.used_at is not None:
        raise HTTPException(
            status_code=409,
            detail="This confirmation has already been used",
        )

    if confirmation.expires_at < datetime.utcnow():
        raise HTTPException(
            status_code=400,
            detail="Confirmation expired. Please preview your cart again.",
        )

    if (
        confirmation.total_amount > HIGH_VALUE_THRESHOLD
        and not request.confirm_high_value
    ):
        raise HTTPException(
            status_code=400,
            detail="Order exceeds ₹2,000. Explicit additional confirmation is required.",
        )

    cart_rows, current_snapshot, current_total = _validate_cart_for_checkout(
        current_user, db
    )

    # Compare canonical snapshots, so item ordering cannot invalidate a preview.
    if (
        current_snapshot != confirmation.cart_snapshot
        or current_total != confirmation.total_amount
    ):
        raise HTTPException(
            status_code=409,
            detail="Cart changed after preview. Please preview again.",
        )

    order = Order(
        user_id=current_user.id,
        status="PLACED",
        total_amount=current_total,
        delivery_address=current_user.address or current_user.city,
        confirmation_id=confirmation.id,
    )
    db.add(order)
    db.flush()

    for item in current_snapshot:
        db.add(OrderItem(
            order_id=order.id,
            dish_id=item["dish_id"],
            dish_name=item["dish_name"],
            quantity=item["quantity"],
            unit_price=item["unit_price"],
        ))

    confirmation.used_at = datetime.utcnow()

    for cart_row in cart_rows:
        db.delete(cart_row)

    db.commit()
    db.refresh(order)

    return {
        "message": "Order placed successfully",
        "order_id": order.id,
        "status": order.status,
        "total_amount": order.total_amount,
        "confirmation_id": order.confirmation_id,
        "delivery_address": order.delivery_address,
    }


# ---------------------------------------------------------------------------
# Order history and details
# ---------------------------------------------------------------------------

@router.get("/orders")
def list_orders(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    orders = db.query(Order).filter(
        Order.user_id == current_user.id
    ).order_by(Order.created_at.desc(), Order.id.desc()).offset(offset).limit(limit).all()

    return {
        "count": len(orders),
        "orders": [_order_response(order) for order in orders],
    }


@router.get("/orders/{order_id}")
def get_order_details(
    order_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    order = _get_user_order(order_id, current_user.id, db)
    return _order_response(order)


# ---------------------------------------------------------------------------
# Order tracking
# ---------------------------------------------------------------------------

@router.get("/orders/{order_id}/track")
def track_order(
    order_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    order = _get_user_order(order_id, current_user.id, db)

    return {
        **_order_response(order),
        "status_sequence": ORDER_STATUSES,
        "is_final": order.status in FINAL_STATUSES,
        "can_cancel": order.status in CANCELLABLE_STATUSES,
    }


# ---------------------------------------------------------------------------
# Order cancellation
# ---------------------------------------------------------------------------

@router.post("/orders/{order_id}/cancel")
def cancel_order(
    order_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    order = _get_user_order(order_id, current_user.id, db)

    if order.status not in CANCELLABLE_STATUSES:
        raise HTTPException(
            status_code=409,
            detail=f"Order cannot be cancelled at status {order.status}",
        )

    order.status = "CANCELLED"
    order.updated_at = datetime.utcnow()

    db.commit()
    db.refresh(order)

    return {
        "message": "Order cancelled successfully",
        "order_id": order.id,
        "status": order.status,
        "updated_at": order.updated_at,
    }


# ---------------------------------------------------------------------------
# Deterministic order-status simulator
# ---------------------------------------------------------------------------

@router.post("/orders/{order_id}/simulate")
def simulate_order_status(
    order_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Demo/testing endpoint: advances exactly one lifecycle state per call.
    In production, replace/manual-trigger this with a background worker or
    real restaurant/delivery partner status events.
    """
    if not is_demo_mode():
        raise HTTPException(
            status_code=403,
            detail="Order simulation is disabled outside demo mode.",
        )
    order = _get_user_order(order_id, current_user.id, db)

    if order.status in FINAL_STATUSES:
        return {
            "message": "Order has already reached a final status",
            "order_id": order.id,
            "status": order.status,
        }

    if order.status not in ORDER_STATUSES:
        raise HTTPException(
            status_code=409,
            detail=f"Unknown order status: {order.status}",
        )

    current_index = ORDER_STATUSES.index(order.status)
    next_status = ORDER_STATUSES[current_index + 1]

    order.status = next_status
    order.updated_at = datetime.utcnow()

    db.commit()
    db.refresh(order)

    return {
        "message": "Order status advanced by one stage",
        "order_id": order.id,
        "previous_status": ORDER_STATUSES[current_index],
        "current_status": order.status,
        "updated_at": order.updated_at,
        "is_final": order.status in FINAL_STATUSES,
    }