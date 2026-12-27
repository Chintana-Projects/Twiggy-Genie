
from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
import httpx

from .eval_routes import router as eval_router
from .config import get_cors_origins
from .database import get_db, create_database
from .models import User
from . import group_models  # Register additive group-ordering tables
from .auth import (
    hash_password,
    verify_password,
    create_access_token,
    get_current_user,
)


app = FastAPI(
    title="Twiggy Genie API",
    description="AI-powered food ordering and commerce API",
    version="1.0.0",
)

app.include_router(eval_router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_cors_origins(),
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["Authorization", "Content-Type"],
)


class SignupRequest(BaseModel):
    name: str
    email: str
    password: str = Field(min_length=8)
    city: str
    address: str = ""
    diet: str
    allergens: list[str] = Field(default_factory=list)
    budget: int = Field(default=500, ge=1)


class LoginRequest(BaseModel):
    email: str
    password: str


def validate_diet(diet: str):
    if diet not in {"veg", "nonveg", "jain", "eggetarian"}:
        raise HTTPException(
            status_code=422,
            detail="Diet must be veg, nonveg, jain or eggetarian",
        )


async def geocode_address(address: str, city: str):
    if not address or not address.strip():
        return None

    query = f"{address.strip()}, {city.strip()}, India"

    try:
        async with httpx.AsyncClient(
            timeout=8.0,
            headers={
                "User-Agent": "TwiggyGenie/1.0 (food ordering application)"
            },
        ) as client:
            response = await client.get(
                "https://nominatim.openstreetmap.org/search",
                params={
                    "q": query,
                    "format": "jsonv2",
                    "limit": 1,
                },
            )
            response.raise_for_status()
            results = response.json()

        if not results:
            return None

        return float(results[0]["lat"]), float(results[0]["lon"])

    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return None


@app.on_event("startup")
def startup():
    create_database()


@app.get("/")
def home():
    return {
        "message": "Welcome to Twiggy Genie API",
        "status": "running",
    }


@app.post("/api/auth/signup")
async def signup(data: SignupRequest, db: Session = Depends(get_db)):
    validate_diet(data.diet)

    email = data.email.strip().lower()

    existing_user = db.query(User).filter(User.email == email).first()
    if existing_user:
        raise HTTPException(
            status_code=409,
            detail="Email already registered",
        )

    city = data.city.strip()
    address = data.address.strip()

    coordinates = await geocode_address(address, city)
    lat, lng = coordinates if coordinates else (None, None)

    user = User(
        name=data.name.strip(),
        email=email,
        password_hash=hash_password(data.password),
        city=city,
        address=address,
        lat=lat,
        lng=lng,
        diet=data.diet,
        allergens=data.allergens,
        budget=data.budget,
    )

    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id)

    return {
        "message": "Account created successfully",
        "token": token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "name": user.name,
            "email": user.email,
            "city": user.city,
            "address": user.address,
            "diet": user.diet,
            "allergens": user.allergens,
            "budget": user.budget,
        },
    }


@app.post("/api/auth/login")
def login(data: LoginRequest, db: Session = Depends(get_db)):
    email = data.email.strip().lower()
    user = db.query(User).filter(User.email == email).first()

    if not user or not verify_password(data.password, user.password_hash):
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password",
        )

    return {
        "message": "Login successful",
        "token": create_access_token(user.id),
        "token_type": "bearer",
    }


@app.get("/api/auth/me")
def my_profile(user: User = Depends(get_current_user)):
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "city": user.city,
        "address": user.address,
        "diet": user.diet,
        "allergens": user.allergens,
        "budget": user.budget,
    }


class ProfileUpdateRequest(BaseModel):
    name: str | None = None
    city: str | None = None
    address: str | None = None
    diet: str | None = None
    allergens: list[str] | None = None
    budget: int | None = Field(default=None, ge=1)


@app.patch("/api/auth/me")
async def update_my_profile(
    data: ProfileUpdateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    updates = data.model_dump(exclude_unset=True)

    if "name" in updates:
        if not updates["name"] or not updates["name"].strip():
            raise HTTPException(
                status_code=422,
                detail="Name cannot be empty",
            )
        updates["name"] = updates["name"].strip()

    if "city" in updates:
        if not updates["city"] or not updates["city"].strip():
            raise HTTPException(
                status_code=422,
                detail="City cannot be empty",
            )
        updates["city"] = updates["city"].strip()

    if "address" in updates:
        updates["address"] = (updates["address"] or "").strip()

    if "diet" in updates:
        validate_diet(updates["diet"])

    if "allergens" in updates:
        updates["allergens"] = list(dict.fromkeys(
            item.strip().lower()
            for item in updates["allergens"]
            if item.strip()
        ))

    location_changed = (
        ("city" in updates and updates["city"] != user.city)
        or (
            "address" in updates
            and updates["address"] != (user.address or "")
        )
    )

    effective_city = updates.get("city", user.city)
    effective_address = updates.get("address", user.address or "")
    location_needs_geocoding = (
    location_changed
    or (
        bool(effective_address)
        and (user.lat is None or user.lng is None)
    )
)
    if location_needs_geocoding:
        effective_city = updates.get("city", user.city)
        effective_address = updates.get("address", user.address or "")

        coordinates = await geocode_address(
            effective_address,
            effective_city,
        )

        if coordinates:
            user.lat, user.lng = coordinates
        else:
            # Do not retain coordinates for an outdated address.
            user.lat = None
            user.lng = None

    for field, value in updates.items():
        setattr(user, field, value)

    db.commit()
    db.refresh(user)

    return {
        "message": "Profile updated successfully",
        "profile": {
            "id": user.id,
            "name": user.name,
            "email": user.email,
            "city": user.city,
            "address": user.address,
            "diet": user.diet,
            "allergens": user.allergens,
            "budget": user.budget,
        },
    }


from .commerce import router as commerce_router
app.include_router(commerce_router)

from .agent_routes import router as agent_router
app.include_router(agent_router)
from .group_routes import router as group_router
app.include_router(group_router)

from .meal_suggestions import router as meal_suggestions_router
from .weather_suggestions import router as weather_suggestions_router
app.include_router(meal_suggestions_router)
app.include_router(weather_suggestions_router)
