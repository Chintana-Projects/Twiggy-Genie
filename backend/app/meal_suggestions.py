from datetime import datetime
from datetime import timezone, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session, joinedload

from .auth import get_current_user
from .commerce import is_dish_safe, _normalise
from .database import get_db
from .models import Dish, Restaurant, User


router = APIRouter(prefix="/api/suggestions", tags=["Meal Suggestions"])

TIMEZONE = timezone(timedelta(hours=5, minutes=30))


def get_meal_period(hour: int) -> dict:
    if 5 <= hour < 11:
        return {
            "key": "breakfast",
            "label": "Breakfast",
            "greeting": "Good morning!",
            "message": "Start your day with something delicious.",
        }
    if 11 <= hour < 16:
        return {
            "key": "lunch",
            "label": "Lunch",
            "greeting": "It's lunchtime!",
            "message": "Here are some satisfying lunch options.",
        }
    if 16 <= hour < 19:
        return {
            "key": "evening",
            "label": "Evening Snacks",
            "greeting": "Evening cravings?",
            "message": "Enjoy a little something for your evening.",
        }
    return {
        "key": "dinner",
        "label": "Dinner",
        "greeting": "Dinner time!",
        "message": "Find something delicious to end your day.",
    }


@router.get("/time-of-day")
def get_time_of_day_suggestions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    now = datetime.now(TIMEZONE)
    period = get_meal_period(now.hour)

    restaurants = (
        db.query(Restaurant)
        .options(joinedload(Restaurant.dishes))
        .filter(
            Restaurant.is_open.is_(True),
        )
        .all()
    )

    city_key = _normalise(current_user.city)
    recommendations = []

    meal_keywords = {
        "breakfast": {
            "idli", "dosa", "poha", "upma", "pongal", "paratha",
            "puri", "vada", "omelette", "toast", "uttapam", "appam",
            "chilla", "dhokla", "pessarattu", "pancake", "sandwich",
        },
        "lunch": {
            "thali", "meals", "rice", "biryani", "pulao", "curry",
            "dal", "roti", "chapati", "naan", "chole", "bhature",
            "paneer", "vada", "sambar", "khichdi", "pav", "bhaji",
            "rajma", "kofta", "paratha", "fried rice", "noodles",
        },
        "evening": {
            "samosa", "pakora", "bajji", "bhaji", "chaat", "sandwich",
            "fries", "roll", "puff", "cutlet", "momos", "bhel",
            "pani puri", "vada", "burger", "pizza", "tea", "coffee",
        },
        "dinner": {
            "biryani", "roti", "curry", "paneer", "dal", "rice",
            "naan", "chapati", "thali", "meals", "pulao", "noodles",
            "pasta", "pizza", "burger", "khichdi", "paratha",
        },
    }
    dessert_keywords = {
        "rasmalai", "gulab jamun", "custard", "ice cream",
        "cake", "brownie", "jalebi", "halwa", "kheer",
        "dessert", "sweet",
    }

    for restaurant in restaurants:
        if _normalise(restaurant.city) != city_key:
            continue

        for dish in restaurant.dishes:
            if not is_dish_safe(dish, current_user):
                continue

            if current_user.budget is not None and dish.price > current_user.budget:
                continue

            rating = float(dish.rating or 0)
            prep_minutes = int(dish.prep_minutes or 30)

            dish_name_key = _normalise(dish.name)
            cuisine_key = _normalise(restaurant.cuisine)
            searchable_text = f"{dish_name_key} {cuisine_key}"

            meal_relevance = (
                5 if any(
                    keyword in searchable_text
                    for keyword in meal_keywords[period["key"]]
                ) else 0
            )

            is_dessert = any(
                keyword in dish_name_key
                for keyword in dessert_keywords
            )
            if is_dessert and period["key"] != "evening":
                meal_relevance -= 8

            recommendations.append({
                "dish_id": dish.id,
                "dish_name": dish.name,
                "restaurant_id": restaurant.id,
                "restaurant_name": restaurant.name,
                "cuisine": restaurant.cuisine,
                "price": dish.price,
                "rating": rating,
                "prep_minutes": prep_minutes,
                "veg_type": dish.veg_type,
                "jain_friendly": bool(dish.jain_friendly),
                "meal_period": period["key"],
                "_score": (rating * 2) - (prep_minutes * 0.03) + meal_relevance,
            })

    recommendations.sort(
        key=lambda item: (
            -item["_score"],
            item["price"],
            item["dish_name"].casefold(),
        )
    )

    for item in recommendations:
        item.pop("_score", None)

    return {
        "success": True,
        "meal_period": period["key"],
        "meal_label": period["label"],
        "greeting": period["greeting"],
        "message": period["message"],
        "city": current_user.city,
        "local_time": now.isoformat(),
        "recommendation_count": min(len(recommendations), 8),
        "recommendations": recommendations[:8],
    }
