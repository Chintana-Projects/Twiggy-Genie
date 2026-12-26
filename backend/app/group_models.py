from datetime import datetime

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    JSON,
    String,
    UniqueConstraint,
)

from .models import Base


class GroupOrder(Base):
    __tablename__ = "group_orders"

    id = Column(String, primary_key=True)
    invite_token = Column(String(64), unique=True, nullable=False, index=True)
    creator_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    restaurant_id = Column(String, ForeignKey("restaurants.id"), nullable=False)
    city = Column(String, nullable=False)
    delivery_address = Column(String, nullable=False)
    status = Column(String, nullable=False, default="OPEN")
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    expires_at = Column(DateTime, nullable=False)


class GroupOrderParticipant(Base):
    __tablename__ = "group_order_participants"
    __table_args__ = (
        UniqueConstraint("group_order_id", "user_id"),
    )

    id = Column(Integer, primary_key=True)
    group_order_id = Column(
        String, ForeignKey("group_orders.id"), nullable=False, index=True
    )
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    joined_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class GroupOrderItem(Base):
    __tablename__ = "group_order_items"
    __table_args__ = (
        UniqueConstraint("participant_id", "dish_id"),
    )

    id = Column(Integer, primary_key=True)
    group_order_id = Column(
        String, ForeignKey("group_orders.id"), nullable=False, index=True
    )
    participant_id = Column(
        Integer, ForeignKey("group_order_participants.id"), nullable=False
    )
    dish_id = Column(String, ForeignKey("dishes.id"), nullable=False)
    quantity = Column(Integer, nullable=False, default=1)


class GroupOrderConfirmation(Base):
    __tablename__ = "group_order_confirmations"

    id = Column(String, primary_key=True)
    group_order_id = Column(
        String, ForeignKey("group_orders.id"), nullable=False
    )
    owner_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    cart_snapshot = Column(JSON, nullable=False)
    total_amount = Column(Integer, nullable=False)
    expires_at = Column(DateTime, nullable=False)
    used_at = Column(DateTime, nullable=True)
