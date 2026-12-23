from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from .eval_routes import router as eval_router
from .config import get_cors_origins
from .database import get_db, create_database
from .models import User
from .auth import (
    hash_password,
    verify_password,
    create_access_token,
    get_current_user
)

app = FastAPI(
    title="Twiggy Genie API",
    description="AI-powered food ordering and commerce API",
    version="1.0.0"
)
app.include_router(eval_router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_cors_origins(),
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["Authorization", "Content-Type"]
)


class SignupRequest(BaseModel):
    name: str
    email: str
    password: str = Field(min_length=8)
    city: str
    address: str = ""
    diet: str
    allergens: list[str] = []
    budget: int = Field(default=500, ge=1)


class LoginRequest(BaseModel):
    email: str
    password: str





def validate_diet(diet: str):
    if diet not in {"veg", "nonveg", "jain", "eggetarian"}:
        raise HTTPException(
            status_code=422,
            detail="Diet must be veg, nonveg, jain or eggetarian"
        )


@app.on_event("startup")
def startup():
    create_database()


@app.get("/")
def home():
    return {
        "message": "Welcome to Twiggy Genie API",
        "status": "running"
    }


@app.post("/api/auth/signup")
def signup(data: SignupRequest, db: Session = Depends(get_db)):
    validate_diet(data.diet)

    email = data.email.strip().lower()

    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail="Email already registered")

    user = User(
        name=data.name.strip(),
        email=email,
        password_hash=hash_password(data.password),
        city=data.city.strip(),
        address=data.address,
        diet=data.diet,
        allergens=data.allergens,
        budget=data.budget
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
            "diet": user.diet,
            "allergens": user.allergens,
            "budget": user.budget
        }
    }


@app.post("/api/auth/login")
def login(data: LoginRequest, db: Session = Depends(get_db)):
    email = data.email.strip().lower()
    user = db.query(User).filter(User.email == email).first()

    if not user or not verify_password(data.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    return {
        "message": "Login successful",
        "token": create_access_token(user.id),
        "token_type": "bearer"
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
        "budget": user.budget
    }


class ProfileUpdateRequest(BaseModel):
    name: str | None = None
    city: str | None = None
    address: str | None = None
    diet: str | None = None
    allergens: list[str] | None = None
    budget: int | None = Field(default=None, ge=1)


@app.patch("/api/auth/me")
def update_my_profile(
    data: ProfileUpdateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    updates = data.model_dump(exclude_unset=True)

    if "name" in updates:
        if not updates["name"] or not updates["name"].strip():
            raise HTTPException(status_code=422, detail="Name cannot be empty")
        updates["name"] = updates["name"].strip()

    if "city" in updates:
        if not updates["city"] or not updates["city"].strip():
            raise HTTPException(status_code=422, detail="City cannot be empty")
        updates["city"] = updates["city"].strip()

    if "address" in updates:
        updates["address"] = updates["address"].strip()

    if "diet" in updates:
        validate_diet(updates["diet"])

    if "allergens" in updates:
        updates["allergens"] = list(dict.fromkeys(
            item.strip().lower()
            for item in updates["allergens"]
            if item.strip()
        ))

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
            "budget": user.budget
        }
    }





from .commerce import router as commerce_router
app.include_router(commerce_router)

from .agent_routes import router as agent_router
app.include_router(agent_router)
