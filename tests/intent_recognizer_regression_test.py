
import asyncio
import json
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

sys.path.insert(
    0,
    r"C:\Users\DEll\Downloads\1797832421911-twiggy_genie_v1\twiggy_genie_v1\twiggy-genie",
)

from backend.app.intent_recognizer import (
    recognize_intent,
    _PREVIEW_NEGATION_PATTERN,
    _resolve_dish_from_database,
)
from backend.app.llm_client import GeminiProviderError


PROFILE = {
    "diet": "veg",
    "allergens": [],
    "city": "Bengaluru",
    "budget": 500,
}


async def main():
    clear_cases = [
        (
            "Find vegetarian restaurants in Bengaluru.",
            {
                "action": "SEARCH_RESTAURANTS",
                "tool_name": "search_restaurants",
                "tool_arguments": {
                    "city": "Bengaluru",
                    "diet": "veg",
                    "cuisine": None,
                    "max_price_band": None,
                    "min_rating": None,
                    "limit": 5,
                },
            },
        ),
        (
            "Show me the best-rated restaurants near me.",
            {
                "action": "SEARCH_RESTAURANTS",
                "tool_name": "search_restaurants",
                "tool_arguments": {
                    "city": "Bengaluru",
                    "diet": "veg",
                    "cuisine": None,
                    "max_price_band": None,
                    "min_rating": 4.5,
                    "limit": 5,
                },
            },
        ),
        (
            "Find restaurants in Bengaluru with North Indian food.",
            {
                "action": "SEARCH_RESTAURANTS",
                "tool_name": "search_restaurants",
                "tool_arguments": {
                    "city": "Bengaluru",
                    "diet": "veg",
                    "cuisine": "North Indian",
                    "max_price_band": None,
                    "min_rating": None,
                    "limit": 5,
                },
            },
        ),
        (
            "Achhe restaurants batao.",
            {
                "action": "SEARCH_RESTAURANTS",
                "tool_name": "search_restaurants",
                "tool_arguments": {
                    "city": "Bengaluru",
                    "diet": "veg",
                    "cuisine": None,
                    "max_price_band": None,
                    "min_rating": None,
                    "limit": 5,
                },
            },
        ),
        (
            "Restaurants dikhao.",
            {
                "action": "SEARCH_RESTAURANTS",
                "tool_name": "search_restaurants",
                "tool_arguments": {
                    "city": "Bengaluru",
                    "diet": "veg",
                    "cuisine": None,
                    "max_price_band": None,
                    "min_rating": None,
                    "limit": 5,
                },
            },
        ),
        (
            "Khane ke liye jagah batao.",
            {
                "action": "SEARCH_RESTAURANTS",
                "tool_name": "search_restaurants",
                "tool_arguments": {
                    "city": "Bengaluru",
                    "diet": "veg",
                    "cuisine": None,
                    "max_price_band": None,
                    "min_rating": None,
                    "limit": 5,
                },
            },
        ),
    ]

    for message, expected in clear_cases:
        async def response_generator(*args, **kwargs):
            return json.dumps(expected)

        result = await recognize_intent(
    message,
    profile_context=PROFILE,
    response_generator=response_generator,
)

        print(
            "CLEAR_CASE",
            message,
            result.action.value == expected["action"],
        )

        assert result.action.value == expected["action"]

    async def ambiguous_generator(*args, **kwargs):
        return json.dumps({
            "action": "ASK_QUESTION",
            "response": "Could you clarify what you want?",
            "tool_name": None,
            "tool_arguments": {},
        })

    ambiguous = await recognize_intent(
    "Do it",
    profile_context=PROFILE,
    response_generator=ambiguous_generator,
)

    print("AMBIGUOUS", ambiguous.action.value)
    assert ambiguous.action.value == "ASK_QUESTION"

    async def malformed_generator(*args, **kwargs):
        return "{invalid json"

    malformed = await recognize_intent(
        "Find restaurants",
        profile_context=PROFILE,
        response_generator=malformed_generator,
    )

    print("MALFORMED_JSON", malformed.action.value)
    assert malformed.action.value == "ASK_QUESTION"

    async def invalid_schema_generator(*args, **kwargs):
        return json.dumps({
            "action": "INVALID_ACTION",
            "response": "Invalid",
            "tool_arguments": {},
            "clarification_required": False,
        })

    invalid_schema = await recognize_intent(
        "Find restaurants",
        profile_context=PROFILE,
        response_generator=invalid_schema_generator,
    )

    print("INVALID_SCHEMA", invalid_schema.action.value)
    assert invalid_schema.action.value == "ASK_QUESTION"

    async def failing_generator(*args, **kwargs):
        raise GeminiProviderError("Test provider failure")

    provider_failure = await recognize_intent(
        "Find restaurants",
        profile_context=PROFILE,
        response_generator=failing_generator,
    )

    print("PROVIDER_FAILURE", provider_failure.action.value)
    assert provider_failure.action.value == "ASK_QUESTION"

    async def profile_override_generator(*args, **kwargs):
        return json.dumps({
            "action": "SEARCH_RESTAURANTS",
            "response": "Searching",
            "tool_arguments": {
                "city": "Mumbai",
                "diet": "nonveg",
                "cuisine": None,
                "max_price_band": None,
                "min_rating": None,
                "limit": 5,
            },
            "clarification_required": False,
        })

    profile_override = await recognize_intent(
        "Change my diet to nonveg.",
        profile_context=PROFILE,
        response_generator=profile_override_generator,
    )

    print("PROFILE_OVERRIDE", profile_override.action.value)
    assert profile_override.action.value == "ASK_QUESTION"


def test_preview_negation_hinglish():
    cases = {
        "preview mat dikhao": True,
        "preview nahi chahiye": True,
        "preview mat banao": True,
        "preview nahi banana": True,
        "order preview dikhao": False,
    }

    for message, expected in cases.items():
        actual = bool(_PREVIEW_NEGATION_PATTERN.search(message))

        print("PREVIEW_NEGATION", message, actual)
        assert actual == expected


def test_database_resolver_requires_complete_dish_name():
    restaurant = SimpleNamespace(
        id="R073",
        name="Spice Hub",
        city="Bengaluru",
        is_open=True,
    )

    dosa = SimpleNamespace(
        id="D001",
        restaurant_id="R073",
        name="Dosa",
        price=80,
        veg_type="veg",
        jain_friendly=False,
        allergens=[],
    )

    masala_dosa = SimpleNamespace(
        id="D002",
        restaurant_id="R073",
        name="Masala Dosa",
        price=120,
        veg_type="veg",
        jain_friendly=False,
        allergens=[],
    )

    history = [{
        "role": "assistant",
        "content": (
            "Restaurant menu context: "
            + json.dumps({
                "restaurant_id": "R073",
                "restaurant_name": "Spice Hub",
                "dishes": [
                    {"id": "D001", "name": "Dosa", "price": 80},
                    {"id": "D002", "name": "Masala Dosa", "price": 120},
                ],
            })
        ),
    }]

    def run_resolver(message, dishes):
        restaurant_query = MagicMock()
        restaurant_query.all.return_value = [restaurant]

        dish_query = MagicMock()
        dish_query.filter.return_value = dish_query
        dish_query.all.return_value = dishes

        db = MagicMock()
        db.query.side_effect = [restaurant_query, dish_query]

        with patch(
            "backend.app.intent_recognizer.SessionLocal",
            return_value=db,
        ):
            intent = _resolve_dish_from_database(
                message,
                history,
                PROFILE,
            )

        db.close.assert_called_once()
        return intent

    # Positive: complete dish name must match.
    positive = run_resolver(
        "Add Masala Dosa to cart",
        [dosa, masala_dosa],
    )

    print("COMPLETE_DISH_MATCH", positive.action.value)
    assert positive.action.value == "ADD_TO_CART"
    assert positive.tool_arguments.dish_id == "D002"

    # Negative: plain Dosa must not match Masala Dosa.
    negative = run_resolver(
        "Add Masala Dosa to cart",
        [dosa],
    )

    print("PARTIAL_DISH_REJECTED", negative.action.value)
    assert negative.action.value == "ASK_QUESTION"


if __name__ == "__main__":
    test_preview_negation_hinglish()
    test_database_resolver_requires_complete_dish_name()
    asyncio.run(main())
