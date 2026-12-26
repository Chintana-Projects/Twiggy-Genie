import secrets
from datetime import datetime, timedelta
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .auth import get_current_user
from .commerce import is_dish_safe, _normalise
from .database import get_db
from .models import Dish, Restaurant, User, Order, OrderItem
from .group_models import (
    GroupOrder,
    GroupOrderParticipant,
    GroupOrderItem,
    GroupOrderConfirmation,
)

router = APIRouter(prefix="/api/group-orders", tags=["Group Ordering"])

MAX_GROUP_PARTICIPANTS = 20
MAX_GROUP_QUANTITY_PER_DISH = 20
GROUP_ORDER_TTL_HOURS = 4
CONFIRMATION_TTL_MINUTES = 10
HIGH_VALUE_THRESHOLD = 2000


class CreateGroupRequest(BaseModel):
    restaurant_id: str
    delivery_address: str | None = None


class JoinGroupRequest(BaseModel):
    invite_token: str


class AddGroupItemRequest(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=1, le=MAX_GROUP_QUANTITY_PER_DISH)


class UpdateGroupItemRequest(BaseModel):
    quantity: int = Field(ge=1, le=MAX_GROUP_QUANTITY_PER_DISH)


class PlaceGroupOrderRequest(BaseModel):
    confirmation_id: str
    confirm_high_value: bool = False
def _get_group(group_id: str, db: Session) -> GroupOrder:
    group = db.query(GroupOrder).filter(
        GroupOrder.id == group_id
    ).first()

    if group is None:
        raise HTTPException(status_code=404, detail="Group order not found")

    if group.status != "OPEN":
        raise HTTPException(status_code=409, detail="Group order is not open")

    if group.expires_at <= datetime.utcnow():
        group.status = "EXPIRED"
        db.commit()
        raise HTTPException(status_code=410, detail="Group order has expired")

    return group


def _get_participant(
    group_id: str,
    user_id: int,
    db: Session,
) -> GroupOrderParticipant:
    participant = db.query(GroupOrderParticipant).filter(
        GroupOrderParticipant.group_order_id == group_id,
        GroupOrderParticipant.user_id == user_id,
        GroupOrderParticipant.is_active.is_(True),
    ).first()

    if participant is None:
        raise HTTPException(
            status_code=403,
            detail="You are not an active participant in this group",
        )

    return participant


def _group_snapshot(group: GroupOrder, db: Session):
    participants = db.query(GroupOrderParticipant).filter(
        GroupOrderParticipant.group_order_id == group.id,
        GroupOrderParticipant.is_active.is_(True),
    ).all()

    snapshot = []
    total = 0

    for participant in participants:
        user = db.query(User).filter(User.id == participant.user_id).first()
        items = db.query(GroupOrderItem).filter(
            GroupOrderItem.group_order_id == group.id,
            GroupOrderItem.participant_id == participant.id,
        ).all()

        participant_total = 0

        for item in items:
            dish = db.query(Dish).filter(Dish.id == item.dish_id).first()

            if dish is None or dish.restaurant_id != group.restaurant_id:
                raise HTTPException(
                    status_code=400,
                    detail="Group contains an unavailable dish",
                )

            if not is_dish_safe(dish, user):
                raise HTTPException(
                    status_code=403,
                    detail=f"A dish in {user.name}'s selection violates their dietary restrictions",
                )

            subtotal = int(dish.price) * int(item.quantity)
            participant_total += subtotal

            snapshot.append({
                "participant_id": participant.id,
                "user_id": user.id,
                "dish_id": dish.id,
                "dish_name": dish.name,
                "quantity": item.quantity,
                "unit_price": dish.price,
                "subtotal": subtotal,
            })

        if user.budget is not None and participant_total > user.budget:
            raise HTTPException(
                status_code=400,
                detail=f"{user.name}'s contribution exceeds their profile budget",
            )

        total += participant_total

    if not snapshot:
        raise HTTPException(status_code=400, detail="Group order is empty")

    return snapshot, total

@router.post("")
def create_group_order(
    request: CreateGroupRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    restaurant = db.query(Restaurant).filter(
        Restaurant.id == request.restaurant_id
    ).first()

    if (
        restaurant is None
        or not restaurant.is_open
        or _normalise(restaurant.city) != _normalise(current_user.city)
    ):
        raise HTTPException(
            status_code=404,
            detail="Open restaurant not found in your city",
        )

    address = (request.delivery_address or current_user.address or "").strip()
    if not address:
        raise HTTPException(
            status_code=400,
            detail="A delivery address is required",
        )

    group_id = str(uuid4())
    invite_token = secrets.token_urlsafe(32)

    group = GroupOrder(
        id=group_id,
        invite_token=invite_token,
        creator_user_id=current_user.id,
        restaurant_id=restaurant.id,
        city=current_user.city,
        delivery_address=address,
        status="OPEN",
        expires_at=datetime.utcnow() + timedelta(
            hours=GROUP_ORDER_TTL_HOURS
        ),
    )

    db.add(group)
    db.flush()

    db.add(GroupOrderParticipant(
        group_order_id=group_id,
        user_id=current_user.id,
        is_active=True,
    ))

    db.commit()

    return {
        "message": "Group order created successfully",
        "group_id": group_id,
        "invite_token": invite_token,
        "restaurant": restaurant.name,
        "expires_at": group.expires_at,
        "participant_limit": MAX_GROUP_PARTICIPANTS,
    }


@router.post("/join")
def join_group_order(
    request: JoinGroupRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    group = db.query(GroupOrder).filter(
        GroupOrder.invite_token == request.invite_token
    ).first()

    if group is None:
        raise HTTPException(status_code=404, detail="Invalid invite link")

    group = _get_group(group.id, db)

    if _normalise(group.city) != _normalise(current_user.city):
        raise HTTPException(
            status_code=403,
            detail="You must be in the same city to join this group",
        )

    existing = db.query(GroupOrderParticipant).filter(
        GroupOrderParticipant.group_order_id == group.id,
        GroupOrderParticipant.user_id == current_user.id,
    ).first()

    if existing:
        if existing.is_active:
            return {
                "message": "You are already in this group",
                "group_id": group.id,
            }

        count = db.query(GroupOrderParticipant).filter(
            GroupOrderParticipant.group_order_id == group.id,
            GroupOrderParticipant.is_active.is_(True),
        ).count()

        if count >= MAX_GROUP_PARTICIPANTS:
            raise HTTPException(
                status_code=409,
                detail="Group participant limit reached",
            )

        existing.is_active = True
        db.commit()
        return {
            "message": "You rejoined the group",
            "group_id": group.id,
        }

    count = db.query(GroupOrderParticipant).filter(
        GroupOrderParticipant.group_order_id == group.id,
        GroupOrderParticipant.is_active.is_(True),
    ).count()

    if count >= MAX_GROUP_PARTICIPANTS:
        raise HTTPException(
            status_code=409,
            detail="Group participant limit reached",
        )

    db.add(GroupOrderParticipant(
        group_order_id=group.id,
        user_id=current_user.id,
        is_active=True,
    ))
    db.commit()

    return {
        "message": "Joined group order successfully",
        "group_id": group.id,
    }
@router.get("/{group_id}")
def get_group_order(
    group_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    group = _get_group(group_id, db)
    _get_participant(group_id, current_user.id, db)

    participants = db.query(GroupOrderParticipant).filter(
        GroupOrderParticipant.group_order_id == group_id,
        GroupOrderParticipant.is_active.is_(True),
    ).all()

    restaurant = db.query(Restaurant).filter(
        Restaurant.id == group.restaurant_id
    ).first()

    members = []
    for participant in participants:
        user = db.query(User).filter(
            User.id == participant.user_id
        ).first()

        items = db.query(GroupOrderItem).filter(
            GroupOrderItem.participant_id == participant.id
        ).all()

        selections = []
        for item in items:
            dish = db.query(Dish).filter(
                Dish.id == item.dish_id
            ).first()

            if dish:
                selections.append({
                    "dish_id": dish.id,
                    "dish_name": dish.name,
                    "quantity": item.quantity,
                    "unit_price": dish.price,
                    "subtotal": dish.price * item.quantity,
                })

        members.append({
            "user_id": user.id,
            "name": user.name,
            "is_creator": user.id == group.creator_user_id,
            "items": selections,
            "subtotal": sum(item["subtotal"] for item in selections),
        })

    return {
        "group_id": group.id,
        "status": group.status,
        "restaurant": restaurant.name if restaurant else None,
        "city": group.city,
        "delivery_address": group.delivery_address,
        "creator_user_id": group.creator_user_id,
        "expires_at": group.expires_at,
        "participants": members,
        "participant_count": len(members),
        "participant_limit": MAX_GROUP_PARTICIPANTS,
    }

@router.post("/{group_id}/items")
def add_group_item(
    group_id: str,
    request: AddGroupItemRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    group = _get_group(group_id, db)
    participant = _get_participant(group_id, current_user.id, db)

    dish = db.query(Dish).filter(Dish.id == request.dish_id).first()
    if dish is None or dish.restaurant_id != group.restaurant_id:
        raise HTTPException(
            status_code=404,
            detail="Dish not found in this group's restaurant",
        )

    if not is_dish_safe(dish, current_user):
        raise HTTPException(
            status_code=403,
            detail="This dish violates your dietary or allergen restrictions",
        )

    existing = db.query(GroupOrderItem).filter(
        GroupOrderItem.participant_id == participant.id,
        GroupOrderItem.dish_id == dish.id,
    ).first()

    new_quantity = request.quantity + (existing.quantity if existing else 0)
    if new_quantity > MAX_GROUP_QUANTITY_PER_DISH:
        raise HTTPException(
            status_code=400,
            detail=f"Maximum quantity per dish is {MAX_GROUP_QUANTITY_PER_DISH}",
        )

    if existing:
        existing.quantity = new_quantity
    else:
        db.add(GroupOrderItem(
            group_order_id=group.id,
            participant_id=participant.id,
            dish_id=dish.id,
            quantity=request.quantity,
        ))

    db.commit()

    return {
        "message": "Group item added successfully",
        "dish_id": dish.id,
        "quantity": new_quantity,
    }


@router.put("/{group_id}/items/{dish_id}")
def update_group_item(
    group_id: str,
    dish_id: str,
    request: UpdateGroupItemRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    group = _get_group(group_id, db)
    participant = _get_participant(group_id, current_user.id, db)

    item = db.query(GroupOrderItem).filter(
        GroupOrderItem.group_order_id == group.id,
        GroupOrderItem.participant_id == participant.id,
        GroupOrderItem.dish_id == dish_id,
    ).first()

    if item is None:
        raise HTTPException(status_code=404, detail="Your group item was not found")

    dish = db.query(Dish).filter(Dish.id == dish_id).first()
    if dish is None or dish.restaurant_id != group.restaurant_id or not is_dish_safe(dish, current_user):
        raise HTTPException(
            status_code=403,
            detail="This dish is unavailable or violates your restrictions",
        )

    item.quantity = request.quantity
    db.commit()

    return {
        "message": "Group item quantity updated",
        "dish_id": dish_id,
        "quantity": item.quantity,
    }


@router.delete("/{group_id}/items/{dish_id}")
def remove_group_item(
    group_id: str,
    dish_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    group = _get_group(group_id, db)
    participant = _get_participant(group_id, current_user.id, db)

    item = db.query(GroupOrderItem).filter(
        GroupOrderItem.group_order_id == group.id,
        GroupOrderItem.participant_id == participant.id,
        GroupOrderItem.dish_id == dish_id,
    ).first()

    if item is None:
        raise HTTPException(status_code=404, detail="Your group item was not found")

    db.delete(item)
    db.commit()

    return {"message": "Group item removed", "dish_id": dish_id}


@router.post("/{group_id}/preview")
def preview_group_order(
    group_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    group = _get_group(group_id, db)

    if group.creator_user_id != current_user.id:
        raise HTTPException(
            status_code=403,
            detail="Only the group creator can preview checkout",
        )

    restaurant = db.query(Restaurant).filter(
        Restaurant.id == group.restaurant_id
    ).first()

    if (
        restaurant is None
        or not restaurant.is_open
        or _normalise(restaurant.city) != _normalise(group.city)
    ):
        raise HTTPException(
            status_code=400,
            detail="Group restaurant is closed or unavailable",
        )

    snapshot, total = _group_snapshot(group, db)

    confirmation_id = str(uuid4())
    confirmation = GroupOrderConfirmation(
        id=confirmation_id,
        group_order_id=group.id,
        owner_user_id=current_user.id,
        cart_snapshot=snapshot,
        total_amount=total,
        expires_at=datetime.utcnow() + timedelta(
            minutes=CONFIRMATION_TTL_MINUTES
        ),
    )

    db.add(confirmation)
    db.commit()

    return {
        "message": "Group order preview created. Review before confirming.",
        "group_id": group.id,
        "confirmation_id": confirmation_id,
        "expires_in_minutes": CONFIRMATION_TTL_MINUTES,
        "items": snapshot,
        "total_amount": total,
        "delivery_address": group.delivery_address,
        "requires_extra_confirmation": total > HIGH_VALUE_THRESHOLD,
    }


@router.post("/{group_id}/place")
def place_group_order(
    group_id: str,
    request: PlaceGroupOrderRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    group = _get_group(group_id, db)

    if group.creator_user_id != current_user.id:
        raise HTTPException(
            status_code=403,
            detail="Only the group creator can place this order",
        )

    confirmation = db.query(GroupOrderConfirmation).filter(
        GroupOrderConfirmation.id == request.confirmation_id,
        GroupOrderConfirmation.group_order_id == group.id,
        GroupOrderConfirmation.owner_user_id == current_user.id,
    ).first()

    if confirmation is None:
        raise HTTPException(
            status_code=404,
            detail="Invalid group order confirmation",
        )

    if confirmation.used_at is not None:
        raise HTTPException(
            status_code=409,
            detail="This confirmation has already been used",
        )

    if confirmation.expires_at <= datetime.utcnow():
        raise HTTPException(
            status_code=400,
            detail="Confirmation expired. Preview the group order again.",
        )

    if (
        confirmation.total_amount > HIGH_VALUE_THRESHOLD
        and not request.confirm_high_value
    ):
        raise HTTPException(
            status_code=400,
            detail="Order exceeds ?2,000. Additional confirmation is required.",
        )

    restaurant = db.query(Restaurant).filter(
        Restaurant.id == group.restaurant_id
    ).first()

    if (
        restaurant is None
        or not restaurant.is_open
        or _normalise(restaurant.city) != _normalise(group.city)
    ):
        raise HTTPException(
            status_code=400,
            detail="Group restaurant is closed or unavailable",
        )

    current_snapshot, current_total = _group_snapshot(group, db)

    if (
        current_snapshot != confirmation.cart_snapshot
        or current_total != confirmation.total_amount
    ):
        raise HTTPException(
            status_code=409,
            detail="Group selections changed after preview. Preview again.",
        )

    order = Order(
        user_id=current_user.id,
        status="PLACED",
        total_amount=current_total,
        delivery_address=group.delivery_address,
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
    group.status = "PLACED"

    db.commit()
    db.refresh(order)

    return {
        "message": "Group order placed successfully",
        "group_id": group.id,
        "order_id": order.id,
        "status": order.status,
        "total_amount": order.total_amount,
        "delivery_address": order.delivery_address,
        "confirmation_id": confirmation.id,
    }
