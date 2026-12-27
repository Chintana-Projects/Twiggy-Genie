import asyncio
from backend.app.agent import AgentOrchestrator
from backend.app.schemas import AgentIntent
from backend.app.session_store import InMemorySessionStore


async def run_test():
    store = InMemorySessionStore(ttl_minutes=30, max_messages=100)
    calls = []
    cancelled_orders = []
    agent = None

    cancel_intent = AgentIntent.model_validate({
        "action": "CANCEL_ORDER",
        "response": "Checking cancellable orders.",
        "tool_arguments": {},
    })

    async def recognizer(message, **kwargs):
        return cancel_intent

    async def executor(intent, jwt, user_id, **kwargs):
        action = intent.action.value
        args = intent.tool_arguments
        args = args.model_dump() if hasattr(args, "model_dump") else dict(args)

        calls.append((action, args.copy()))

        if action == "CANCEL_ORDER" and not args.get("confirmation_id"):
            return {
                "success": True,
                "action": "ASK_QUESTION",
                "tool_name": "cancel_order",
                "result": {
                    "clarification_required": True,
                    "clarification_type": "select_order",
                    "order_ids": [501, 502],
                    "orders": [
                        {"order_id": 501, "status": "PLACED"},
                        {"order_id": 502, "status": "ACCEPTED"},
                    ],
                    "response": "Choose order #501 or order #502.",
                },
            }

        if action == "TRACK_ORDER":
            order_id = args["order_id"]
            return {
                "success": True,
                "action": "TRACK_ORDER",
                "tool_name": "track_order",
                "result": {
                    "order_id": order_id,
                    "status": "PLACED",
                    "can_cancel": True,
                    "restaurant_name": "Test Restaurant",
                    "total_amount": 250,
                },
            }

        if action == "CANCEL_ORDER" and args.get("confirmation_id"):
            order_id = args["order_id"]
            cancelled_orders.append(order_id)
            return {
                "success": True,
                "action": "CANCEL_ORDER",
                "tool_name": "cancel_order",
                "result": {
                    "order_id": order_id,
                    "cancelled": True,
                    "status": "CANCELLED",
                },
            }

        raise AssertionError(f"Unexpected executor action: {action}")

    agent = AgentOrchestrator(store, recognizer, executor)
    agent._create_cancellation_confirmation = (
        lambda user_id, order_id, status: "mock-confirmation-token"
    )

    session = await store.create_session(101)
    sid = session["session_id"]

    listed = await agent.process_message(
        101, "mock-jwt", sid, "Cancel my order"
    )
    assert listed["waiting_for_clarification"] is True
    assert "501" in listed["response"] and "502" in listed["response"]

    print("HISTORY_AFTER_LIST:", await store.get_history(sid, 101, limit=20))

    selected = await agent.process_message(
        101, "mock-jwt", sid, "first"
    )
    assert selected["waiting_for_clarification"] is True
    print("SELECTION_RESPONSE:", selected)
    assert "Do you want me to cancel this order?" in selected["response"]
    assert not cancelled_orders

    confirmed = await agent.process_message(
        101, "mock-jwt", sid, "yes"
    )
    assert confirmed["success"] is True
    assert confirmed["action"] == "CANCEL_ORDER"
    assert cancelled_orders == [501]
    print("CANCEL_SELECT_CONFIRM PASS")

    store2 = InMemorySessionStore(ttl_minutes=30, max_messages=100)
    no_calls = []
    no_agent = AgentOrchestrator(store2, recognizer, executor)
    no_agent._create_cancellation_confirmation = (
        lambda user_id, order_id, status: "mock-confirmation-token"
    )

    session2 = await store2.create_session(102)
    sid2 = session2["session_id"]

    await no_agent.process_message(
        102, "mock-jwt", sid2, "Cancel my order"
    )
    await no_agent.process_message(
        102, "mock-jwt", sid2, "first"
    )
    before_no = len(cancelled_orders)

    declined = await no_agent.process_message(
        102, "mock-jwt", sid2, "no"
    )
    assert declined["waiting_for_clarification"] is False
    assert len(cancelled_orders) == before_no
    print("CANCEL_NO_LEAVES_ORDER_UNTOUCHED PASS")


if __name__ == "__main__":
    asyncio.run(run_test())


