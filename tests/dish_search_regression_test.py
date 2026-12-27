import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.app.intent_recognizer import _extract_deterministic_search_intent


def test_dish_search_intents():
    cases = [
        ("Show me pasta near me", "pasta"),
        ("Find sushi under ₹400", "sushi"),
        ("Pizza dikhao", "Pizza"),
        ("I am craving biryani", "biryani"),
        ("Find masala dosa nearby", "masala dosa"),
    ]

    for message, expected_dish in cases:
        intent = _extract_deterministic_search_intent(message)
        assert intent is not None, message
        assert intent.action.value == "SEARCH_RESTAURANTS"
        assert intent.tool_arguments.dish_name.lower() == expected_dish.lower()


def test_cuisine_is_not_mistaken_for_dish_name():
    intent = _extract_deterministic_search_intent(
        "Find restaurants in Bengaluru with Chinese food"
    )

    assert intent is not None
    assert intent.tool_arguments.cuisine == "Chinese"
    assert intent.tool_arguments.dish_name is None


def test_dish_search_preserves_price_and_spice_filters():
    intent = _extract_deterministic_search_intent(
        "Suggest spicy pasta under ₹300"
    )

    assert intent is not None
    assert intent.tool_arguments.dish_name == "pasta"
    assert intent.tool_arguments.max_dish_price == 300
    assert intent.tool_arguments.min_spice_level == 3


if __name__ == "__main__":
    test_dish_search_intents()
    test_cuisine_is_not_mistaken_for_dish_name()
    test_dish_search_preserves_price_and_spice_filters()
    print("Dish search regression tests passed.")

