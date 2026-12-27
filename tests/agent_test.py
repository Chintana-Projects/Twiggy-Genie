import asyncio
import sys

sys.path.insert(0, r"C:\Users\DEll\Downloads\1797832421911-twiggy_genie_v1\twiggy_genie_v1\twiggy-genie")

from backend.app.agent import AgentOrchestrator
from backend.app.guardrails import ActionPolicy
from backend.app.schemas import AgentIntent
from backend.app.session_store import InMemorySessionStore, SessionUnauthorizedError


async def main():
    store = InMemorySessionStore(ttl_minutes=30, max_messages=100)

    search_intent = AgentIntent.model_validate({
        "action": "SEARCH_RESTAURANTS",
        "response": "Searching for restaurants.",
        "tool_arguments": {"only_open": True},
    })

    async def search_recognizer(message, recent_history=None, profile_context=None, usage_callback=None):
        return search_intent

    calls = []

    async def search_executor(intent, jwt, user_id, policy=None,
                              explicit_preview_confirmation=False,
                              confirm_high_value=False):
        calls.append((intent.action.value, jwt, user_id))
        return {
            "success": True,
            "action": intent.action.value,
            "tool_name": "search_restaurants",
            "result": {"restaurants": [{"id": "R001", "city": "Bengaluru"}]},
        }

    agent = AgentOrchestrator(store, search_recognizer, search_executor)
    session = await store.create_session(101)
    search = await agent.process_message(
        101,
        "jwt-not-returned",
        session["session_id"],
        "Find vegetarian restaurants",
        {"diet": "veg", "allergens": [], "city": "Bengaluru"},
    )
    print("SEARCH_FLOW", search["success"], search["action"], search["tool_name"])
    print("SEARCH_MCP_ONLY", calls[-1][0] == "SEARCH_RESTAURANTS")

    menu_intent = AgentIntent.model_validate({
        "action": "GET_MENU",
        "response": "Showing the menu.",
        "tool_arguments": {"restaurant_id": "R001"},
    })

    async def menu_recognizer(message, recent_history=None, profile_context=None, usage_callback=None):
        return menu_intent

    async def menu_executor(intent, jwt, user_id, policy=None,
                            explicit_preview_confirmation=False,
                            confirm_high_value=False):
        return {
            "success": True,
            "action": "GET_MENU",
            "tool_name": "get_menu",
            "result": {"restaurant_id": "R001", "menu": []},
        }

    agent.intent_recognizer = menu_recognizer
    agent.action_executor = menu_executor
    menu = await agent.process_message(
        101,
        "jwt-not-returned",
        session["session_id"],
        "Show R001 menu",
    )
    print("MENU_FLOW", menu["success"], menu["tool_name"])

    add_intent = AgentIntent.model_validate({
        "action": "ADD_TO_CART",
        "response": "Added to cart.",
        "tool_arguments": {"dish_id": "D0001", "quantity": 2},
    })

    async def add_recognizer(message, recent_history=None, profile_context=None, usage_callback=None):
        return add_intent

    async def add_executor(intent, jwt, user_id, policy=None,
                           explicit_preview_confirmation=False,
                           confirm_high_value=False):
        return {
            "success": True,
            "action": "ADD_TO_CART",
            "tool_name": "add_to_cart",
            "result": {"quantity": 2},
        }

    agent.intent_recognizer = add_recognizer
    agent.action_executor = add_executor
    cart = await agent.process_message(
        101,
        "jwt-not-returned",
        session["session_id"],
        "Add two",
    )
    print("ADD_CART_ONLY", cart["success"], cart["action"])

    clarification_intent = AgentIntent.model_validate({
        "action": "ASK_QUESTION",
        "response": "Which cuisine?",
        "tool_arguments": {},
        "clarification_required": True,
        "clarification_question": "Which cuisine do you prefer?",
    })

    async def clarification_recognizer(message, recent_history=None, profile_context=None, usage_callback=None):
        return clarification_intent

    async def forbidden_executor(*args, **kwargs):
        raise AssertionError("MCP executor must not run for ASK_QUESTION")

    agent.intent_recognizer = clarification_recognizer
    agent.action_executor = forbidden_executor
    clarification = await agent.process_message(
        101,
        "jwt-not-returned",
        session["session_id"],
        "I want something",
    )
    print("CLARIFICATION_LOCAL", clarification["waiting_for_clarification"], clarification["tool_name"] is None)

    preview_intent = AgentIntent.model_validate({
        "action": "PREVIEW_ORDER",
        "response": "Preview is ready.",
        "tool_arguments": {},
    })

    async def preview_recognizer(message, recent_history=None, profile_context=None, usage_callback=None):
        return preview_intent

    async def preview_executor(intent, jwt, user_id, policy=None,
                               explicit_preview_confirmation=False,
                               confirm_high_value=False):
        policy.record_preview("backend-preview-1", 1500, user_id)
        return {
            "success": True,
            "action": "PREVIEW_ORDER",
            "tool_name": "preview_order",
            "result": {"confirmation_id": "backend-preview-1", "total_amount": 1500},
        }

    agent.intent_recognizer = preview_recognizer
    agent.action_executor = preview_executor
    preview = await agent.process_message(
        101,
        "jwt-not-returned",
        session["session_id"],
        "Preview my order",
    )
    print("PREVIEW_WAITING", preview["waiting_for_confirmation"], preview["success"])

    place_intent = AgentIntent.model_validate({
        "action": "PLACE_ORDER",
        "response": "Placing.",
        "tool_arguments": {"confirmation_id": "backend-preview-1", "confirm_high_value": False},
    })

    async def yes_recognizer(message, recent_history=None, profile_context=None, usage_callback=None):
        return place_intent

    async def confirmed_executor(intent, jwt, user_id, policy=None,
                                 explicit_preview_confirmation=False,
                                 confirm_high_value=False):
        return {
            "success": bool(explicit_preview_confirmation),
            "action": "PLACE_ORDER",
            "tool_name": "place_order",
            "result": {"order_id": 50, "status": "PLACED"} if explicit_preview_confirmation else None,
            "error": None if explicit_preview_confirmation else "Explicit confirmation required",
        }

    agent.intent_recognizer = yes_recognizer
    agent.action_executor = confirmed_executor
    confirmed = await agent.process_message(
        101,
        "jwt-not-returned",
        session["session_id"],
        "Yes, place it",
    )
    print("YES_CONFIRMATION", confirmed["success"], confirmed["action"])

    policy = await agent.get_action_policy(101, session["session_id"])
    policy.reset()
    no_preview = await agent.process_message(
        101,
        "jwt-not-returned",
        session["session_id"],
        "Yes",
    )
    print("YES_WITHOUT_PREVIEW", not no_preview["success"])

    async def stale_executor(
        intent,
        jwt,
        user_id,
        policy=None,
        explicit_preview_confirmation=False,
        confirm_high_value=False,
    ):
        return {
            "success": False,
            "action": "PLACE_ORDER",
            "tool_name": "place_order",
            "result": None,
            "error": "Stale or unauthorized confirmation",
        }

    stale_session = await store.create_session(101)
    stale_policy = ActionPolicy(202)
    stale_policy.record_preview("backend-preview-old", 500, 202)

    agent.action_executor = stale_executor
    stale = await agent.process_message(
        101,
        "jwt-not-returned",
        stale_session["session_id"],
        "Yes",
        action_policy=stale_policy,
    )
    print("STALE_PREVIEW", not stale["success"])
    high_policy = ActionPolicy(101)
    high_policy.record_preview("backend-preview-high", 2500, 101)

    async def high_executor(intent, jwt, user_id, policy=None,
                            explicit_preview_confirmation=False,
                            confirm_high_value=False):

        allowed = confirm_high_value
        return {
            "success": allowed,
            "action": "PLACE_ORDER",
            "tool_name": "place_order",
            "result": {"order_id": 51} if allowed else None,
            "error": None if allowed else "Additional confirmation required",
        }

    agent.action_executor = high_executor
    high_intent = AgentIntent.model_validate({
        "action": "PLACE_ORDER",
        "response": "Placing.",
        "tool_arguments": {"confirmation_id": "backend-preview-high", "confirm_high_value": True},
    })

    async def high_recognizer(message, recent_history=None, profile_context=None, usage_callback=None):
        return high_intent

    agent.intent_recognizer = high_recognizer
    high_without_extra = await agent.process_message(
        101,
        "jwt-not-returned",
        session["session_id"],
        "Yes",
        action_policy=high_policy,
    )
    print("HIGH_WITHOUT_EXTRA", not high_without_extra["success"])

    high_with_extra = await agent.process_message(
        101,
        "jwt-not-returned",
        session["session_id"],
        "Yes, confirm the additional 2000 charge",
        action_policy=high_policy,
    )
    print("HIGH_WITH_EXTRA", high_with_extra["success"])

    session2 = await store.create_session(202)
    try:
        await store.get_history(session["session_id"], 202)
        print("CROSS_USER_REJECTED False")
    except SessionUnauthorizedError:
        print("CROSS_USER_REJECTED True")
    policy1 = await agent.get_action_policy(101, session["session_id"])
    policy2 = await agent.get_action_policy(202, session2["session_id"])
    print("POLICY_ISOLATED", policy1 is not policy2)

    async def gemini_failure(message, recent_history=None, profile_context=None):
        raise RuntimeError("secret Gemini detail")

    agent.intent_recognizer = gemini_failure
    gemini_error = await agent.process_message(
        101,
        "jwt-not-returned",
        session["session_id"],
        "Find food",
    )
    print("GEMINI_FAILURE_SAFE", not gemini_error["success"])

    async def mcp_failure_recognizer(message, recent_history=None, profile_context=None, usage_callback=None):
        return search_intent

    async def mcp_failure_executor(intent, jwt, user_id, policy=None,
                                   explicit_preview_confirmation=False,
                                   confirm_high_value=False):
        return {
            "success": False,
            "action": "SEARCH_RESTAURANTS",
            "tool_name": "search_restaurants",
            "error": "The MCP server is unavailable.",
        }

    agent.intent_recognizer = mcp_failure_recognizer
    agent.action_executor = mcp_failure_executor
    mcp_error = await agent.process_message(
        101,
        "jwt-not-returned",
        session["session_id"],
        "Find food",
    )
    print("MCP_FAILURE_SAFE", not mcp_error["success"], mcp_error["tool_name"] == "search_restaurants")
    serialized = str(gemini_error)
    print("NO_CREDENTIALS", "jwt-not-returned" not in serialized and "secret Gemini detail" not in serialized)

    history = await store.get_history(session["session_id"], 101)
    print("HISTORY_UPDATED", len(history) >= 2)


asyncio.run(main())
