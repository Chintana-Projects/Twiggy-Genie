import asyncio
import json
import sys

sys.path.insert(0, r"C:\Users\DEll\Downloads\1797832421911-twiggy_genie_v1\twiggy_genie_v1\twiggy-genie")

from backend.app.intent_recognizer import recognize_intent


PROFILE = {
    "diet": "veg",
    "allergens": [],
    "city": "Bengaluru",
    "budget": 500,
}

TADKA_HISTORY = [
    {
        "role": "assistant",
        "content": (
            "Found restaurants.\n"
            "Restaurant search context: "
            + json.dumps([
                {"id": "R073", "name": "Tadka Cafe 73"},
                {"id": "R074", "name": "Tadka Cafe 74"},
            ])
        ),
    }
]


async def main():
    async def exact_generator(prompt):
        return json.dumps({
            "action": "GET_MENU",
            "response": "Showing the menu.",
            "tool_arguments": {"restaurant_id": "Tadka Cafe 73"},
            "clarification_required": False,
        })

    intent = await recognize_intent(
        "Show me the menu of Tadka Cafe 73.",
        recent_history=TADKA_HISTORY,
        profile_context=PROFILE,
        response_generator=exact_generator,
    )
    print("EXACT_NAME", intent.action.value)
    print("EXACT_ID", intent.tool_arguments.model_dump()["restaurant_id"])
    assert intent.action.value == "GET_MENU"
    assert intent.tool_arguments.model_dump()["restaurant_id"] == "R073"

    async def ambiguous_generator(prompt):
        return json.dumps({
            "action": "GET_MENU",
            "response": "Which Tadka Cafe do you mean?",
            "tool_arguments": {"restaurant_id": "Tadka Cafe"},
            "clarification_required": False,
        })

    intent = await recognize_intent(
        "Show me the Tadka Cafe menu.",
        recent_history=TADKA_HISTORY,
        profile_context=PROFILE,
        response_generator=ambiguous_generator,
    )
    print("AMBIGUOUS_NAME", intent.action.value)
    assert intent.action.value == "ASK_QUESTION"
    assert intent.clarification_required

    async def unknown_generator(prompt):
        return json.dumps({
            "action": "GET_MENU",
            "response": "Looking up the menu.",
            "tool_arguments": {"restaurant_id": "Unknown Cafe"},
            "clarification_required": False,
        })

    intent = await recognize_intent(
        "Show me the menu of Unknown Cafe.",
        recent_history=TADKA_HISTORY,
        profile_context=PROFILE,
        response_generator=unknown_generator,
    )
    print("UNKNOWN_NAME", intent.action.value)
    assert intent.action.value == "ASK_QUESTION"
    sweet_history = [
        {
            "role": "assistant",
            "content": (
                "Found restaurants.\n"
                "Restaurant search context: "
                + json.dumps([
                    {"id": "R085", "name": "Sweet Corner 85"},
                    {"id": "R086", "name": "Urban Point 115"},
                ])
            ),
        }
    ]

    async def search_generator(prompt):
        return json.dumps({
            "action": "SEARCH_RESTAURANTS",
            "response": "Searching restaurants.",
            "tool_arguments": {},
            "clarification_required": False,
        })

    intent = await recognize_intent(
        "Show dishes from Sweet Corner 85.",
        recent_history=sweet_history,
        profile_context=PROFILE,
        response_generator=search_generator,
    )
    print("NAMED_FOLLOWUP", intent.action.value)
    print("NAMED_FOLLOWUP_ID", intent.tool_arguments.model_dump().get("restaurant_id"))
    assert intent.action.value == "GET_MENU"
    assert intent.tool_arguments.model_dump()["restaurant_id"] == "R085"

asyncio.run(main())
