
from uuid import uuid4
import secrets

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy.orm import Session

from .auth import create_access_token, hash_password
from .database import get_db
from .models import User


router = APIRouter(prefix="/api/eval", tags=["Evaluation"])


class EvalTokenRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str = Field(default="Twiggy Evaluation User", min_length=1, max_length=100)
    city: str = Field(default="Bengaluru", min_length=1, max_length=100)
    address: str = Field(default="", max_length=500)
    diet: str = Field(default="veg", min_length=1, max_length=30)
    allergens: list[str] = Field(default_factory=list)
    budget: int = Field(default=500, ge=0)
    lat: float | None = None
    lng: float | None = None

    @model_validator(mode="before")
    @classmethod
    def accept_nested_profile(cls, value):
        if isinstance(value, dict) and isinstance(value.get("profile"), dict):
            return value["profile"]
        return value


@router.post("/token")
def create_eval_token(
    request: EvalTokenRequest,
    db: Session = Depends(get_db),
):
    # A new synthetic email guarantees a fresh user on every evaluation call.
    eval_email = f"eval-{uuid4().hex}@twiggy-genie.local"

    user = User(
        name=request.name,
        email=eval_email,
        password_hash=hash_password(secrets.token_urlsafe(32)),
        city=request.city,
        address=request.address,
        diet=request.diet,
        allergens=request.allergens,
        budget=request.budget,
        lat=request.lat,
        lng=request.lng,
    )

    try:
        db.add(user)
        db.commit()
        db.refresh(user)

        token = create_access_token(user.id)

        return {"token": token}

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to create evaluation user",
        )
