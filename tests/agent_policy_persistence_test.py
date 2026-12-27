import asyncio
import os
import sys
import tempfile

sys.path.insert(0, r"C:\Users\DEll\Downloads\1797832421911-twiggy_genie_v1\twiggy_genie_v1\twiggy-genie")

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.agent import AgentOrchestrator
from backend.app.models import Base, User
from backend.app.session_store import InMemorySessionStore
from backend.app.schemas import AgentIntent


async def main():
    handle, path = tempfile.mkstemp(suffix=".db")
    os.close(handle)
    os.unlink(path)
    engine = create_engine(
        f"sqlite:///{path}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    db = factory()
    db.add(User(
        id=101,
        name="User 101",
        email="user101@example.com",
        password_hash="not-used",
        city="Bengaluru",
        diet="veg",
        allergens=[],
        budget=500,
    ))
    db.add(User(
        id=202,
        name="User 202",
        email="user202@example.com",
        password_hash="not-used",
        city="Mumbai",
        diet="veg",
        allergens=[],
        budget=500,
    ))
    db.commit()
    db.close()

    store1 = InMemorySessionStore(
        ttl_minutes=30,
        max_messages=100,
        session_factory=factory,
    )

    preview_intent = AgentIntent.model_validate({
        "action": "PREVIEW_ORDER",
        "response": "Preview ready.",
        "tool_arguments": {},
    })

    async def preview_recognizer(message, recent_history=None, profile_context=None, usage_callback=None):
        if "yes" in message.lower():
            return AgentIntent.model_validate({
                "action": "PLACE_ORDER",
                "response": "Placing.",
                "tool_arguments": {
                    "confirmation_id": "backend-confirmation-1",
                    "confirm_high_value": False,
                },
            })
        return preview_intent

    async def preview_executor(intent, jwt, user_id, policy=None,
                               explicit_preview_confirmation=False,
                               confirm_high_value=False):
        if intent.action.value == "PREVIEW_ORDER":
            policy.record_preview("backend-confirmation-1", 1500, user_id)
            return {
                "success": True,
                "action": "PREVIEW_ORDER",
                "tool_name": "preview_order",
                "result": {
                    "confirmation_id": "backend-confirmation-1",
                    "total_amount": 1500,
                },
            }
        return {
            "success": bool(explicit_preview_confirmation),
            "action": "PLACE_ORDER",
            "tool_name": "place_order",
            "result": {"order_id": 50} if explicit_preview_confirmation else None,
            "error": None if explicit_preview_confirmation else "Confirmation required",
        }

    orchestrator1 = AgentOrchestrator(store1, preview_recognizer, preview_executor)
    session = await store1.create_session(101)
    preview = await orchestrator1.process_message(
        101,
        "jwt-not-returned",
        session["session_id"],
        "Preview my order",
        {"diet": "veg", "allergens": [], "city": "Bengaluru"},
    )
    print("PREVIEW_RECORDED", preview["waiting_for_confirmation"], preview["success"])

    reconstructed_store = InMemorySessionStore(
        ttl_minutes=30,
        max_messages=100,
        session_factory=factory,
    )
    orchestrator2 = AgentOrchestrator(
        reconstructed_store,
        preview_recognizer,
        preview_executor,
    )
    confirmed = await orchestrator2.process_message(
        101,
        "jwt-not-returned",
        session["session_id"],
        "yes",
        {"diet": "veg", "allergens": [], "city": "Bengaluru"},
    )
    print("RECONSTRUCTED_YES", confirmed["success"])

    concurrent_store1 = InMemorySessionStore(
        ttl_minutes=30,
        max_messages=100,
        session_factory=factory,
    )
    concurrent_store2 = InMemorySessionStore(
        ttl_minutes=30,
        max_messages=100,
        session_factory=factory,
    )
    concurrent_agent1 = AgentOrchestrator(concurrent_store1)
    concurrent_agent2 = AgentOrchestrator(concurrent_store2)
    concurrent_policy1 = await concurrent_agent1.get_action_policy(101, session["session_id"])
    concurrent_policy2 = await concurrent_agent2.get_action_policy(101, session["session_id"])
    from backend.app.guardrails import ActionState
    concurrent_policy1.state = ActionState.SEARCHING
    await concurrent_agent1._persist_action_policy(101, session["session_id"], concurrent_policy1)
    await concurrent_agent2._persist_action_policy(101, session["session_id"], concurrent_policy2)
    concurrent_latest = await reconstructed_store.get_policy(session["session_id"], 101)
    print("CONCURRENT_STALE_UPDATE_REJECTED", concurrent_latest["workflow_state"] == "SEARCHING")

    second_store = InMemorySessionStore(
        ttl_minutes=30,
        max_messages=100,
        session_factory=factory,
    )
    orchestrator3 = AgentOrchestrator(second_store, preview_recognizer, preview_executor)
    cross_session = await orchestrator3.process_message(
        101,
        "jwt-not-returned",
        (await second_store.create_session(101))["session_id"],
        "yes",
    )
    print("DIFFERENT_SESSION_REJECTED", not cross_session["success"])

    cross_user = await orchestrator3.process_message(
        202,
        "jwt-not-returned",
        session["session_id"],
        "yes",
    )
    print("DIFFERENT_USER_REJECTED", not cross_user["success"])

    policy = await store1.get_policy(session["session_id"], 101)
    print("PLACEMENT_CLEAR_POLICY", policy["pending_confirmation_id"] is None)

    high_store = InMemorySessionStore(
        ttl_minutes=30,
        max_messages=100,
        session_factory=factory,
    )
    await high_store.update_policy(
        session["session_id"],
        101,
        workflow_state="AWAITING_CONFIRMATION",
        pending_confirmation_id="backend-high-preview",
        confirmation_owner_user_id=101,
        preview_total=2500,
    )

    async def high_recognizer(message, recent_history=None, profile_context=None, usage_callback=None):
        return AgentIntent.model_validate({
            "action": "PLACE_ORDER",
            "response": "Placing.",
            "tool_arguments": {
                "confirmation_id": "backend-high-preview",
                "confirm_high_value": "additional" in message.lower(),
            },
        })

    async def high_executor(intent, jwt, user_id, policy=None,
                            explicit_preview_confirmation=False,
                            confirm_high_value=False):
        return {
            "success": bool(explicit_preview_confirmation and confirm_high_value),
            "action": "PLACE_ORDER",
            "tool_name": "place_order",
            "result": {"order_id": 51} if explicit_preview_confirmation and confirm_high_value else None,
            "error": None if confirm_high_value else "Additional confirmation required",
        }

    high_agent = AgentOrchestrator(high_store, high_recognizer, high_executor)
    high_without = await high_agent.process_message(
        101,
        "jwt-not-returned",
        session["session_id"],
        "yes",
    )
    print("HIGH_WITHOUT_EXTRA", not high_without["success"])

    high_with = await high_agent.process_message(
        101,
        "jwt-not-returned",
        session["session_id"],
        "yes, confirm the additional 2000 charge",
    )
    print("HIGH_WITH_EXTRA", high_with["success"])

    engine.dispose()
    os.unlink(path)


asyncio.run(main())
