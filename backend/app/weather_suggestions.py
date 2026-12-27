
import os
import time
import logging

import httpx
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session, joinedload

from .auth import get_current_user
from .commerce import is_dish_safe, _normalise
from .database import get_db
from .models import Restaurant, User


router = APIRouter(prefix="/api/suggestions", tags=["Weather Suggestions"])

WEATHER_URL = "https://api.open-meteo.com/v1/forecast"
WEATHERAPI_URL = "https://api.weatherapi.com/v1/current.json"

logger = logging.getLogger(__name__)

WEATHER_CACHE_TTL = 600
WEATHER_CACHE = {}


def normalize_weatherapi(data: dict) -> dict:
    current = data["current"]
    condition_code = int(current["condition"]["code"])

    thunderstorm_codes = {1087, 1273, 1276, 1279, 1282}

    rainy_codes = {
        1063, 1069, 1072, 1150, 1153, 1168, 1171,
        1180, 1183, 1186, 1189, 1192, 1195, 1198,
        1201, 1240, 1243, 1246, 1249, 1252, 1261, 1264,
    }

    cloudy_codes = {
        1003, 1006, 1009, 1030, 1135, 1147,
        1066, 1114, 1117, 1210, 1213, 1216, 1219,
        1222, 1225, 1237, 1255, 1258,
    }

    if condition_code in thunderstorm_codes:
        weather_code = 95
    elif condition_code in rainy_codes:
        weather_code = 61
    elif condition_code in cloudy_codes:
        weather_code = 3
    else:
        weather_code = 0

    return {
        "current": {
            "temperature_2m": current["temp_c"],
            "apparent_temperature": current["feelslike_c"],
            "relative_humidity_2m": current["humidity"],
            "precipitation": current["precip_mm"],
            "weather_code": weather_code,
            "time": current.get("last_updated"),
        }
    }


def classify_weather(
    code: int,
    temperature: float,
    precipitation: float,
) -> dict:

    if code in {95, 96, 99}:
        return {
            "key": "thunderstorm",
            "label": "Thunderstorm",
            "message": "Stay cozy indoors with something warm and comforting.",
        }

    if (
        code in {51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82}
        or precipitation > 0.5
    ):
        return {
            "key": "rainy",
            "label": "Rainy",
            "message": "Rainy weather calls for delicious hot comfort food.",
        }

    if temperature >= 32:
        return {
            "key": "hot",
            "label": "Hot",
            "message": "Beat the heat with refreshing and lighter food.",
        }

    if temperature <= 18:
        return {
            "key": "cold",
            "label": "Cold",
            "message": "Warm up with something hearty and comforting.",
        }

    if code in {2, 3, 45, 48}:
        return {
            "key": "cloudy",
            "label": "Cloudy",
            "message": "A cloudy day is perfect for some comfort food.",
        }

    return {
        "key": "pleasant",
        "label": "Pleasant",
        "message": "Enjoy the weather with these tasty picks.",
    }


WEATHER_KEYWORDS = {
    "rainy": {
        "pakora", "pakoda", "samosa", "bhaji", "bajji", "chai",
        "tea", "coffee", "soup", "vada", "puff", "maggi",
        "noodles", "cutlet",
    },
    "thunderstorm": {
        "soup", "khichdi", "biryani", "dal", "rice", "chai",
        "tea", "coffee", "paratha", "paneer", "noodles",
    },
    "cold": {
        "soup", "paratha", "biryani", "dal", "paneer", "curry",
        "khichdi", "noodles", "pulao", "tea", "coffee",
    },
    "hot": {
        "juice", "lassi", "salad", "curd", "raita", "lemon",
        "smoothie", "buttermilk", "fruit", "ice cream",
        "chaas", "coconut water",
    },
    "cloudy": {
        "biryani", "pav bhaji", "pasta", "pizza", "soup",
        "sandwich", "noodles", "paratha", "vada", "chaat",
    },
    "pleasant": {
        "dosa", "idli", "rice", "thali", "sandwich",
        "pasta", "pizza", "salad", "paneer",
    },
}


@router.get("/weather")
async def get_weather_suggestions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # Prefer saved coordinates; otherwise use city coordinates.
    city_coordinates = {
        "bengaluru": (12.9716, 77.5946),
        "mumbai": (19.0760, 72.8777),
        "delhi": (28.6139, 77.2090),
        "new delhi": (28.6139, 77.2090),
        "hyderabad": (17.3850, 78.4867),
        "chennai": (13.0827, 80.2707),
        "pune": (18.5204, 73.8567),
    }

    coordinates = (
        (current_user.lat, current_user.lng)
        if current_user.lat is not None and current_user.lng is not None
        else city_coordinates.get(_normalise(current_user.city))
    )

    if coordinates is None:
        raise HTTPException(
            status_code=400,
            detail="Weather recommendations are not available for your city yet.",
        )

    weather_lat, weather_lng = coordinates

    cache_key = (round(weather_lat, 3), round(weather_lng, 3))
    cached = WEATHER_CACHE.get(cache_key)

    # Use fresh cached weather when available.
    if cached and time.time() - cached["timestamp"] < WEATHER_CACHE_TTL:
        weather_data = cached["data"]

    else:
        weather_data = None

        # Primary provider: Open-Meteo.
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(
                    WEATHER_URL,
                    params={
                        "latitude": weather_lat,
                        "longitude": weather_lng,
                        "current": (
                            "temperature_2m,relative_humidity_2m,"
                            "apparent_temperature,precipitation,weather_code"
                        ),
                        "timezone": "auto",
                    },
                )

                response.raise_for_status()
                weather_data = response.json()

            logger.info("Weather successfully fetched from Open-Meteo.")

        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("Open-Meteo failed: %s", exc)

        # Fallback provider: WeatherAPI.
        if weather_data is None:
            api_key = os.getenv("WEATHERAPI_KEY")

            if api_key:
                try:
                    async with httpx.AsyncClient(timeout=10.0) as client:
                        response = await client.get(
                            WEATHERAPI_URL,
                            params={
                                "key": api_key,
                                "q": f"{weather_lat},{weather_lng}",
                                "aqi": "no",
                            },
                        )

                        response.raise_for_status()
                        weather_data = normalize_weatherapi(response.json())

                    logger.info("Weather successfully fetched from WeatherAPI.")

                except (
                    httpx.HTTPError,
                    ValueError,
                    KeyError,
                    TypeError,
                ) as exc:
                    logger.exception("WeatherAPI fallback failed: %s", exc)

            else:
                logger.error("WEATHERAPI_KEY is not configured.")

        # If both providers fail, use stale cache if available.
        if weather_data is None:
            if cached:
                logger.warning("Using stale cached weather.")
                weather_data = cached["data"]
            else:
                raise HTTPException(
                    status_code=503,
                    detail=(
                        "Live weather information is temporarily unavailable. "
                        "Please try again later."
                    ),
                )

        # Cache successful provider response.
        WEATHER_CACHE[cache_key] = {
            "timestamp": time.time(),
            "data": weather_data,
        }

    current = weather_data.get("current", {})

    try:
        temperature = float(current["temperature_2m"])
        feels_like = float(current["apparent_temperature"])
        humidity = int(current["relative_humidity_2m"])
        precipitation = float(current["precipitation"])
        weather_code = int(current["weather_code"])

    except (KeyError, TypeError, ValueError):
        raise HTTPException(
            status_code=503,
            detail="Weather provider returned incomplete weather information.",
        )

    weather = classify_weather(
        weather_code,
        temperature,
        precipitation,
    )

    # Existing restaurant and dish recommendation logic.
    restaurants = (
        db.query(Restaurant)
        .options(joinedload(Restaurant.dishes))
        .filter(Restaurant.is_open.is_(True))
        .all()
    )

    city_key = _normalise(current_user.city)
    keywords = WEATHER_KEYWORDS[weather["key"]]
    recommendations = []

    for restaurant in restaurants:
        if _normalise(restaurant.city) != city_key:
            continue

        for dish in restaurant.dishes:
            if not is_dish_safe(dish, current_user):
                continue

            if (
                current_user.budget is not None
                and dish.price > current_user.budget
            ):
                continue

            dish_text = _normalise(dish.name)
            cuisine_text = _normalise(restaurant.cuisine)
            searchable_text = f"{dish_text} {cuisine_text}"

            relevance = (
                5 if any(
                    keyword in searchable_text
                    for keyword in keywords
                )
                else 0
            )

            rating = float(dish.rating or 0)
            prep_minutes = int(dish.prep_minutes or 30)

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
                "_score": rating * 2 + relevance - prep_minutes * 0.03,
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
        "city": current_user.city,
        "weather": {
            **weather,
            "temperature_c": temperature,
            "feels_like_c": feels_like,
            "humidity_percent": humidity,
            "precipitation_mm": precipitation,
            "weather_code": weather_code,
            "observed_at": current.get("time"),
        },
        "recommendation_count": min(len(recommendations), 8),
        "recommendations": recommendations[:8],
    }
