from typing import Annotated
from datetime import datetime, timedelta
from uuid import uuid4
import os
from jose import JWTError, jwt
from fastapi import HTTPException
from mcp.server.auth.provider import AccessToken, TokenVerifier
from mcp.server.auth.settings import AuthSettings
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.mcpserver.context import Context
from pydantic import Field

from .auth import ALGORITHM, SECRET_KEY
from .commerce import (
    AddToCartRequest,
    UpdateCartRequest,
    PlaceOrderRequest,
    _cart_contents,
    view_cart as commerce_view_cart,
    preview_order as commerce_preview_order,
    get_menu as commerce_get_menu,
    search_restaurants as commerce_search_restaurants,
    add_to_cart as commerce_add_to_cart,
    update_cart_item as commerce_update_cart_item,
    remove_cart_item as commerce_remove_cart_item,
    place_order as commerce_place_order,
    track_order as commerce_track_order,
    cancel_order as commerce_cancel_order,
    CANCELLABLE_STATUSES,
)
from .database import SessionLocal
from .models import Confirmation, CancellationConfirmation, CartItem, Dish, Order, Restaurant, User


class TwiggyJWTVerifier(TokenVerifier):
    async def verify_token(self, token: str) -> AccessToken | None:
        try:
            payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
            user_id = int(payload.get("sub"))
        except (JWTError, TypeError, ValueError):
            return None

        db = SessionLocal()
        try:
            user = db.query(User).filter(User.id == user_id).first()
        finally:
            db.close()

        if user is None:
            return None

        return AccessToken(
            token=token,
            client_id=str(user.id),
            subject=str(user.id),
            scopes=[],
        )


mcp = MCPServer(
    name="Twiggy Genie",
    token_verifier=TwiggyJWTVerifier(),
    auth=AuthSettings(
    issuer_url=os.getenv("RENDER_EXTERNAL_URL", "http://127.0.0.1:8001"),
    resource_server_url=os.getenv("RENDER_EXTERNAL_URL", "http://127.0.0.1:8001"),
        validate_token_resource=False,
        required_scopes=None,
    ),
)


@mcp.tool(
    name="search_restaurants",
    description="Search restaurants using the authenticated user's city and dietary profile.",
)
async def search_restaurants(
    cuisine: str | None = None,
    dish_name: Annotated[str | None, Field(max_length=100)] = None,
    min_rating: Annotated[float | None, Field(ge=0, le=5)] = None,
    max_price_band: Annotated[int | None, Field(ge=1, le=4)] = None,
    max_dish_price: Annotated[int | None, Field(ge=0, le=100000)] = None,
    min_spice_level: Annotated[int | None, Field(ge=0, le=5)] = None,
    max_eta_minutes: Annotated[int | None, Field(ge=1)] = None,
    only_open: bool = True,
    ctx: Context | None = None,
) -> dict:
    if min_rating is not None and not 0 <= min_rating <= 5:
        raise ToolError("min_rating must be between 0 and 5")

    if max_price_band is not None and not 1 <= max_price_band <= 4:
        raise ToolError("max_price_band must be between 1 and 4")

    if max_eta_minutes is not None and max_eta_minutes < 1:
        raise ToolError("max_eta_minutes must be at least 1")

    headers = ctx.headers if ctx is not None else None
    authorization = headers.get("authorization") if headers else None

    if not authorization or not authorization.lower().startswith("bearer "):
        raise ToolError("Authentication required")

    token = authorization[7:].strip()
    if not token:
        raise ToolError("Authentication required")

    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = int(payload.get("sub"))
    except (JWTError, TypeError, ValueError):
        raise ToolError("Invalid or expired access token")

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == user_id).first()
        if user is None:
            raise ToolError("Invalid or expired access token")

        return commerce_search_restaurants(
            cuisine=cuisine,
            dish_name=dish_name,
            min_rating=min_rating if min_rating is not None else 0,
            max_price_band=max_price_band,
            max_eta_minutes=max_eta_minutes,
            only_open=only_open,
            max_dish_price=max_dish_price,
            min_spice_level=min_spice_level,
            db=db,
            current_user=user,
        )
    finally:
        db.close()


@mcp.tool(
    name="get_menu",
    description="Get a filtered, profile-safe menu for a restaurant in the authenticated user's city.",
)
async def get_menu(
    restaurant_id: str,
    min_price: Annotated[int | None, Field(ge=0)] = None,
    max_price: Annotated[int | None, Field(ge=0)] = None,
    min_spice_level: Annotated[int | None, Field(ge=0, le=5)] = None,
    dish_name: Annotated[str | None, Field(max_length=100)] = None,
    ctx: Context | None = None,
) -> dict:
    if min_price is not None and min_price < 0:
        raise ToolError("min_price must be non-negative")
    if max_price is not None and max_price < 0:
        raise ToolError("max_price must be non-negative")
    if min_price is not None and max_price is not None and min_price > max_price:
        raise ToolError("min_price cannot exceed max_price")

    headers = ctx.headers if ctx is not None else None
    authorization = headers.get("authorization") if headers else None

    if not authorization or not authorization.lower().startswith("bearer "):
        raise ToolError("Authentication required")

    token = authorization[7:].strip()
    if not token:
        raise ToolError("Authentication required")

    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = int(payload.get("sub"))
    except (JWTError, TypeError, ValueError):
        raise ToolError("Invalid or expired access token")

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == user_id).first()
        if user is None:
            raise ToolError("Invalid or expired access token")

        menu = commerce_get_menu(
            restaurant_id=restaurant_id,
            min_price=min_price,
            max_price=max_price,
            min_spice_level=min_spice_level,
            dish_name=dish_name,
            db=db,
            current_user=user,
        )
        for dish in menu["menu"]:
            dish["preparation_time_minutes"] = dish["delivery"]["prep_minutes"]
        return menu
    except HTTPException as exc:
        raise ToolError(str(exc.detail)) from exc
        raise
    finally:
        db.close()


@mcp.tool(
    name="add_to_cart",
    description="Add a safe dish to the authenticated user's cart.",
)
async def add_to_cart(
    dish_id: str,
    quantity: Annotated[int, Field(ge=1, le=20)] = 1,
    ctx: Context | None = None,
) -> dict:
    headers = ctx.headers if ctx is not None else None
    authorization = headers.get("authorization") if headers else None

    if not authorization or not authorization.lower().startswith("bearer "):
        raise ToolError("Authentication required")

    token = authorization[7:].strip()
    if not token:
        raise ToolError("Authentication required")

    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = int(payload.get("sub"))
    except (JWTError, TypeError, ValueError):
        raise ToolError("Invalid or expired access token")

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == user_id).first()
        if user is None:
            raise ToolError("Invalid or expired access token")

        try:
            result = commerce_add_to_cart(
                request=AddToCartRequest(dish_id=dish_id, quantity=quantity),
                db=db,
                current_user=user,
            )
        except HTTPException as exc:
            raise ToolError(str(exc.detail)) from exc

        _, _, cart_total = _cart_contents(user, db)
        return {
            **result,
            "cart_total": cart_total,
        }
    finally:
        db.close()


@mcp.tool(
    name="update_cart_item",
    description="Set the exact quantity of an existing safe dish in the authenticated user's cart. This replaces the previous quantity; it does not add to it.",
)
async def update_cart_item(
    dish_id: str,
    quantity: Annotated[int, Field(ge=1, le=20)],
    ctx: Context | None = None,
) -> dict:
    headers = ctx.headers if ctx is not None else None
    authorization = headers.get("authorization") if headers else None

    if not authorization or not authorization.lower().startswith("bearer "):
        raise ToolError("Authentication required")

    token = authorization[7:].strip()
    if not token:
        raise ToolError("Authentication required")

    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = int(payload.get("sub"))
    except (JWTError, TypeError, ValueError):
        raise ToolError("Invalid or expired access token")

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == user_id).first()
        if user is None:
            raise ToolError("Invalid or expired access token")

        try:
            cart_row = db.query(CartItem).filter(
                CartItem.user_id == user.id,
                CartItem.dish_id == dish_id,
            ).first()
            result = commerce_update_cart_item(
    dish_id=dish_id,
    request=UpdateCartRequest(quantity=quantity),
    db=db,
    current_user=user,
)
        except HTTPException as exc:
            raise ToolError(str(exc.detail)) from exc

        _, _, cart_total = _cart_contents(user, db)

        return {
            **result,
            "cart_total": cart_total,
            "currency": "INR",
        }
    finally:
        db.close()


@mcp.tool(
    name="remove_from_cart",
    description="Remove a dish from the authenticated user's cart.",
)
async def remove_from_cart(
    dish_id: str,
    ctx: Context | None = None,
) -> dict:
    headers = ctx.headers if ctx is not None else None
    authorization = headers.get("authorization") if headers else None

    if not authorization or not authorization.lower().startswith("bearer "):
        raise ToolError("Authentication required")

    token = authorization[7:].strip()
    if not token:
        raise ToolError("Authentication required")

    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = int(payload.get("sub"))
    except (JWTError, TypeError, ValueError):
        raise ToolError("Invalid or expired access token")

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == user_id).first()
        if user is None:
            raise ToolError("Invalid or expired access token")

        try:
            result = commerce_remove_cart_item(
                dish_id=dish_id,
                db=db,
                current_user=user,
            )
        except HTTPException as exc:
            raise ToolError(str(exc.detail)) from exc

        _, _, cart_total = _cart_contents(user, db)

        return {
            **result,
            "cart_total": cart_total,
            "currency": "INR",
        }
    finally:
        db.close()

@mcp.tool(
    name="view_cart",
    description="View the authenticated user's current cart.",
)
async def view_cart(
    ctx: Context | None = None,
) -> dict:
    headers = ctx.headers if ctx is not None else None
    authorization = headers.get("authorization") if headers else None

    if not authorization or not authorization.lower().startswith("bearer "):
        raise ToolError("Authentication required")

    token = authorization[7:].strip()
    if not token:
        raise ToolError("Authentication required")

    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = int(payload.get("sub"))
    except (JWTError, TypeError, ValueError):
        raise ToolError("Invalid or expired access token")

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == user_id).first()
        if user is None:
            raise ToolError("Invalid or expired access token")

        cart = commerce_view_cart(db=db, current_user=user)
        restaurant_details = {}

        for item in cart["items"]:
            dish = db.query(Dish).filter(Dish.id == item["dish_id"]).first()
            restaurant = (
                db.query(Restaurant).filter(Restaurant.id == dish.restaurant_id).first()
                if dish is not None
                else None
            )
            if restaurant is not None:
                restaurant_details[item["dish_id"]] = {
                    "restaurant_id": restaurant.id,
                    "restaurant_name": restaurant.name,
                }

        items = [
            {
                **restaurant_details.get(item["dish_id"], {
                    "restaurant_id": None,
                    "restaurant_name": None,
                }),
                **item,
            }
            for item in cart["items"]
        ]

        return {
            "item_count": cart["item_count"],
            "total_amount": cart["total_amount"],
            "currency": "INR",
            "items": items,
        }
    finally:
        db.close()


@mcp.tool(
    name="preview_order",
    description="Generate a confirmation preview for the authenticated user's current cart.",
)
async def preview_order(
    ctx: Context | None = None,
) -> dict:
    headers = ctx.headers if ctx is not None else None
    authorization = headers.get("authorization") if headers else None

    if not authorization or not authorization.lower().startswith("bearer "):
        raise ToolError("Authentication required")

    token = authorization[7:].strip()
    if not token:
        raise ToolError("Authentication required")

    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = int(payload.get("sub"))
    except (JWTError, TypeError, ValueError):
        raise ToolError("Invalid or expired access token")

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == user_id).first()
        if user is None:
            raise ToolError("Invalid or expired access token")

        try:
            preview = commerce_preview_order(db=db, current_user=user)
        except HTTPException as exc:
            if exc.status_code in (400, 401, 403, 404, 409, 422):
                return {
            "success": False,
            "error": str(exc.detail),
            "status_code": exc.status_code,
            "currency": "INR",
        }
            raise RuntimeError(
        "Unexpected backend error during order preview"
    ) from exc

        confirmation = db.query(Confirmation).filter(
            Confirmation.id == preview["confirmation_id"],
            Confirmation.user_id == user.id,
        ).first()
        if confirmation is None:
            raise RuntimeError("Confirmation could not be created")

        items = []
        restaurant_ids = set()
        restaurant_names = {}

        for item in preview["items"]:
            dish = db.query(Dish).filter(Dish.id == item["dish_id"]).first()
            restaurant = (
                db.query(Restaurant).filter(Restaurant.id == dish.restaurant_id).first()
                if dish is not None
                else None
            )
            if restaurant is not None:
                restaurant_ids.add(restaurant.id)
                restaurant_names[restaurant.id] = restaurant.name

            items.append({
                "dish_id": item["dish_id"],
                "dish_name": item["dish_name"],
                "quantity": item["quantity"],
                "unit_price": item["unit_price"],
                "subtotal": item["subtotal"],
            })

        restaurant_id = next(iter(restaurant_ids)) if len(restaurant_ids) == 1 else None
        restaurant_name = restaurant_names.get(restaurant_id) if restaurant_id else None

        return {
            "confirmation_id": preview["confirmation_id"],
            "expires_at": confirmation.expires_at.isoformat(),
            "expires_in_minutes": preview["expires_in_minutes"],
            "restaurant_id": restaurant_id,
            "restaurant_name": restaurant_name,
            "items": items,
            "total_amount": preview["total_amount"],
            "currency": "INR",
            "delivery_address": preview["delivery_address"],
            "requires_extra_confirmation": preview["requires_extra_confirmation"],
            "profile_budget": preview["profile_budget"],
            "exceeds_profile_budget": preview["exceeds_profile_budget"],
        }
    finally:
        db.close()


@mcp.tool(
    name="place_order",
    description="Place an order from a valid preview confirmation for the authenticated user.",
)
async def place_order(
    confirmation_id: str,
    confirm_high_value: bool = False,
    ctx: Context | None = None,
) -> dict:
    headers = ctx.headers if ctx is not None else None
    authorization = headers.get("authorization") if headers else None

    if not authorization or not authorization.lower().startswith("bearer "):
        raise ToolError("Authentication required")

    token = authorization[7:].strip()
    if not token:
        raise ToolError("Authentication required")

    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = int(payload.get("sub"))
    except (JWTError, TypeError, ValueError):
        raise ToolError("Invalid or expired access token")

    db = SessionLocal()

    try:
        user = db.query(User).filter(User.id == user_id).first()

        if user is None:
            raise ToolError("Invalid or expired access token")

        try:
            result = commerce_place_order(
                request=PlaceOrderRequest(
                    confirmation_id=confirmation_id,
                    confirm_high_value=confirm_high_value,
                ),
                db=db,
                current_user=user,
            )

        except HTTPException as exc:
            if exc.status_code in (400, 401, 403, 404, 409, 422):
                raise ToolError(str(exc.detail)) from exc

            raise RuntimeError(
                "Unexpected backend error during order placement"
            ) from exc

        order = db.query(Order).filter(
            Order.id == result["order_id"],
            Order.user_id == user.id,
        ).first()

        if order is None:
            raise RuntimeError("Order could not be verified")

        items = [
            {
                "dish_id": item.dish_id,
                "dish_name": item.dish_name,
                "quantity": item.quantity,
                "unit_price": item.unit_price,
                "subtotal": item.quantity * item.unit_price,
            }
            for item in order.items
        ]

        restaurant_ids = set()
        restaurant_names = {}

        for item in items:
            dish = db.query(Dish).filter(
                Dish.id == item["dish_id"]
            ).first()

            if dish is not None:
                restaurant = db.query(Restaurant).filter(
                    Restaurant.id == dish.restaurant_id
                ).first()

                if restaurant is not None:
                    restaurant_ids.add(restaurant.id)
                    restaurant_names[restaurant.id] = restaurant.name

        restaurant_id = (
            next(iter(restaurant_ids))
            if len(restaurant_ids) == 1
            else None
        )

        restaurant_name = (
            restaurant_names.get(restaurant_id)
            if restaurant_id
            else None
        )

        return {
            "order_id": order.id,
            "confirmation_id": order.confirmation_id,
            "restaurant_id": restaurant_id,
            "restaurant_name": restaurant_name,
            "items": items,
            "total_amount": order.total_amount,
            "currency": "INR",
            "delivery_address": order.delivery_address,
            "status": order.status,
            "created_at": order.created_at.isoformat(),
        }

    finally:
        db.close()

@mcp.tool(
    name="track_order",
    description="Read tracking information for an order owned by the authenticated user.",
)
async def track_order(
    order_id: int,
    ctx: Context | None = None,
) -> dict:
    headers = ctx.headers if ctx is not None else None
    authorization = headers.get("authorization") if headers else None

    if not authorization or not authorization.lower().startswith("bearer "):
        raise ToolError("Authentication required")

    token = authorization[7:].strip()
    if not token:
        raise ToolError("Authentication required")

    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = int(payload.get("sub"))
    except (JWTError, TypeError, ValueError):
        raise ToolError("Invalid or expired access token")

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == user_id).first()
        if user is None:
            raise ToolError("Invalid or expired access token")

        try:
            tracking = commerce_track_order(
                order_id=order_id,
                db=db,
                current_user=user,
            )
        except HTTPException as exc:
            raise ToolError(str(exc.detail)) from exc

        order = db.query(Order).filter(
            Order.id == order_id,
            Order.user_id == user.id,
        ).first()
        if order is None:
            raise ToolError("Order not found")

        items = [
            {
                "dish_id": item.dish_id,
                "dish_name": item.dish_name,
                "quantity": item.quantity,
                "unit_price": item.unit_price,
                "subtotal": item.quantity * item.unit_price,
            }
            for item in order.items
        ]

        restaurant_ids = set()
        restaurant_names = {}
        for item in items:
            dish = db.query(Dish).filter(Dish.id == item["dish_id"]).first()
            if dish is not None:
                restaurant = db.query(Restaurant).filter(
                    Restaurant.id == dish.restaurant_id
                ).first()
                if restaurant is not None:
                    restaurant_ids.add(restaurant.id)
                    restaurant_names[restaurant.id] = restaurant.name

        restaurant_id = next(iter(restaurant_ids)) if len(restaurant_ids) == 1 else None
        restaurant_name = restaurant_names.get(restaurant_id) if restaurant_id else None

        return {
            "order_id": tracking["order_id"],
            "status": tracking["status"],
            "restaurant_id": restaurant_id,
            "restaurant_name": restaurant_name,
            "items": items,
            "total_amount": tracking["total_amount"],
            "currency": "INR",
            "delivery_address": tracking["delivery_address"],
            "created_at": tracking["created_at"].isoformat(),
            "updated_at": tracking["updated_at"].isoformat(),
            "status_sequence": tracking["status_sequence"],
            "is_final": tracking["is_final"],
            "can_cancel": tracking["can_cancel"],
        }
    finally:
        db.close()


@mcp.tool(
    name="cancel_order",
    description="List cancellable orders or cancel an owned order using a valid one-time backend confirmation.",
)
async def cancel_order(
    order_id: int | None = None,
    confirmation_id: str | None = None,
    ctx: Context | None = None,
) -> dict:
    headers = ctx.headers if ctx is not None else None
    authorization = headers.get("authorization") if headers else None

    if not authorization or not authorization.lower().startswith("bearer "):
        raise ToolError("Authentication required")

    token = authorization[7:].strip()
    if not token:
        raise ToolError("Authentication required")

    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = int(payload.get("sub"))
    except (JWTError, TypeError, ValueError):
        raise ToolError("Invalid or expired access token")

    if confirmation_id is not None and order_id is None:
        raise ToolError("An order ID is required with a cancellation confirmation.")

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == user_id).first()
        if user is None:
            raise ToolError("Invalid or expired access token")

        # No confirmation token: this path is read-only.
        if confirmation_id is None:
            if order_id is None:
                eligible_orders = (
                    db.query(Order)
                    .filter(
                        Order.user_id == user.id,
                        Order.status.in_(CANCELLABLE_STATUSES),
                    )
                    .order_by(Order.created_at.desc(), Order.id.desc())
                    .all()
                )
            else:
                selected = db.query(Order).filter(
                    Order.id == order_id,
                    Order.user_id == user.id,
                ).first()

                if selected is None:
                    raise ToolError("Order not found")
                if selected.status not in CANCELLABLE_STATUSES:
                    raise ToolError(
                        f"Order #{selected.id} cannot be cancelled at status {selected.status}."
                    )
                eligible_orders = [selected]

            if not eligible_orders:
                raise ToolError(
                    "You don't have any orders that can currently be cancelled."
                )

            summaries = [
                {
                    "order_id": item.id,
                    "status": item.status,
                    "total_amount": item.total_amount,
                    "created_at": item.created_at.isoformat() if item.created_at else None,
                }
                for item in eligible_orders
            ]
            order_ids = [item.id for item in eligible_orders]

            if order_id is not None:
                message = (
                    f"Order #{order_id} is eligible for cancellation. "
                    "Please review the order details and explicitly confirm before cancellation."
                )
                clarification_type = "confirm_selected_order"
            else:
                labels = ", ".join(f"#{item_id}" for item_id in order_ids)
                message = (
                    f"Your cancellable orders are: {labels}. "
                    "Which order would you like to cancel?"
                )
                clarification_type = "select_order"

            return {
                "success": True,
                "needs_clarification": True,
                "clarification_type": clarification_type,
                "order_ids": order_ids,
                "orders": summaries,
                "message": message,
                "cancelled": False,
            }

        # Confirmation path: validate owner, order, expiry and expected status.
        now = datetime.utcnow()
        approval = db.query(CancellationConfirmation).filter(
            CancellationConfirmation.id == confirmation_id,
            CancellationConfirmation.user_id == user.id,
            CancellationConfirmation.order_id == order_id,
            CancellationConfirmation.used_at.is_(None),
            CancellationConfirmation.expires_at > now,
        ).first()

        if approval is None:
            raise ToolError(
                "Cancellation confirmation is invalid, expired, or already used. "
                "No order was cancelled."
            )

        order = db.query(Order).filter(
            Order.id == order_id,
            Order.user_id == user.id,
        ).first()

        if order is None:
            raise ToolError("Order not found")

        if (
            order.status != approval.expected_status
            or order.status not in CANCELLABLE_STATUSES
        ):
            raise ToolError(
                "The order status has changed since confirmation. "
                "Please review the order again. No order was cancelled."
            )

        # Atomic one-time token consumption prevents replay.
        consumed = db.query(CancellationConfirmation).filter(
            CancellationConfirmation.id == confirmation_id,
            CancellationConfirmation.user_id == user.id,
            CancellationConfirmation.order_id == order_id,
            CancellationConfirmation.expected_status == order.status,
            CancellationConfirmation.used_at.is_(None),
            CancellationConfirmation.expires_at > now,
        ).update(
            {CancellationConfirmation.used_at: now},
            synchronize_session=False,
        )

        if consumed != 1:
            db.rollback()
            raise ToolError(
                "Cancellation confirmation has already been used or expired. "
                "No order was cancelled."
            )

        db.commit()

        previous_status = order.status

        try:
            result = commerce_cancel_order(
                order_id=order_id,
                db=db,
                current_user=user,
            )
        except HTTPException as exc:
            raise ToolError(str(exc.detail)) from exc

        return {
            "order_id": result["order_id"],
            "previous_status": previous_status,
            "status": result["status"],
            "new_status": result["status"],
            "cancelled": True,
            "cancellation_success": True,
            "updated_at": result["updated_at"].isoformat(),
            "message": result["message"],
        }
    finally:
        db.close()

if __name__ == "__main__":
    import os

    mcp.run(
        transport="streamable-http",
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 8001)),
        streamable_http_path="/mcp",
    )



