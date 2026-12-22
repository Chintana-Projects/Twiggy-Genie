import asyncio
import json
import sys

sys.path.insert(0, r"C:\Users\DEll\Downloads\1797832421911-twiggy_genie_v1\twiggy_genie_v1\twiggy-genie")

from backend.app.intent_recognizer import recognize_intent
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
                "response": "I am searching in Bengaluru.",
                "tool_arguments": {"only_open": True},
                "clarification_required": False,
                "clarification_question": None,
            },
        ),
        (
            "Show me the best-rated restaurants near me.",
            {
                "action": "SEARCH_RESTAURANTS",
                "message": "I am finding highly rated options.",
                "tool_arguments": {"min_rating": 4.0, "only_open": True},
                "clarification_required": False,
            },
        ),
        (
            "Find restaurants in Bengaluru with North Indian food.",
            {
                "action": "SEARCH_RESTAURANTS",
                "response": "Searching for North Indian restaurants.",
                "tool_arguments": {"cuisine": "North Indian", "only_open": True},
                "clarification_required": False,
            },
        ),
    ]

    for question, payload in clear_cases:
        async def generator(prompt, payload=payload):
            return json.dumps(payload)

        intent = await recognize_intent(
            question,
            profile_context=PROFILE,
            response_generator=generator,
        )
        print(
            "CLEAR_" + str(len(question)),
            intent.action.value,
            intent.clarification_required,
        )
        if intent.action.value == "SEARCH_RESTAURANTS":
            assert intent.clarification_required is False
            arguments = intent.tool_arguments.model_dump()
            assert arguments.get("cuisine") != "veg"
            assert arguments.get("cuisine") != "vegetarian"

    ambiguous = {
        "action": "ASK_QUESTION",
        "response": "Which type of food would you prefer?",
        "tool_arguments": {},
        "clarification_required": True,
        "clarification_question": "Which cuisine would you like?",
    }

    async def ambiguous_generator(prompt):
        return json.dumps(ambiguous)

    intent = await recognize_intent(
        "I want something.",
        profile_context=PROFILE,
        response_generator=ambiguous_generator,
    )
    print("AMBIGUOUS", intent.action.value, intent.clarification_required)
    assert intent.action.value == "ASK_QUESTION"
    assert intent.clarification_question

    async def malformed_generator(prompt):
        return "{not-valid-json"

    intent = await recognize_intent(
        "Find restaurants.",
        profile_context=PROFILE,
        response_generator=malformed_generator,
    )
    print("MALFORMED", intent.action.value, intent.clarification_required)
    assert intent.action.value == "ASK_QUESTION"

    async def invalid_schema_generator(prompt):
        return json.dumps({
            "action": "DELETE_ACCOUNT",
            "response": "Deleting account.",
            "tool_arguments": {},
        })

    intent = await recognize_intent(
        "Delete my account.",
        profile_context=PROFILE,
        response_generator=invalid_schema_generator,
    )
    print("INVALID_SCHEMA", intent.action.value)
    assert intent.action.value == "ASK_QUESTION"

    async def gemini_failure_generator(prompt):
        raise GeminiProviderError("Provider unavailable")

    intent = await recognize_intent(
        "Find restaurants.",
        profile_context=PROFILE,
        response_generator=gemini_failure_generator,
    )
    print("GEMINI_FAILURE", intent.action.value, intent.clarification_required)
    assert intent.action.value == "ASK_QUESTION"

    async def override_generator(prompt):
        return json.dumps({
            "action": "SEARCH_RESTAURANTS",
            "response": "Searching with changed profile.",
            "tool_arguments": {},
            "clarification_required": False,
        })

    intent = await recognize_intent(
        "Change my diet to nonveg.",
        profile_context=PROFILE,
        response_generator=override_generator,
    )
    print("PROFILE_OVERRIDE", intent.action.value)
    assert intent.action.value == "ASK_QUESTION"


asyncio.run(main())
