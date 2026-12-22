import asyncio
import os
import sys
import tempfile

sys.path.insert(0, r"C:\Users\DEll\Downloads\1797832421911-twiggy_genie_v1\twiggy_genie_v1\twiggy-genie")

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from backend.app.models import Base, User
from backend.app.session_store import (
    InMemorySessionStore,
    SessionContentError,
    SessionExpiredError,
    SessionUnauthorizedError,
)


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
    for user_id in (101, 202):
        db.add(User(
            id=user_id,
            name=f"User {user_id}",
            email=f"user{user_id}@example.com",
            password_hash="not-used",
            city="Bengaluru",
            diet="veg",
            allergens=[],
            budget=500,
        ))
    db.commit()
    db.close()

    store1 = InMemorySessionStore(
        ttl_minutes=30,
        max_messages=4,
        session_factory=factory,
    )
    session = await store1.create_session(101)
    session_id = session["session_id"]

    await store1.add_user_message(session_id, 101, "Find vegetarian food")
    await store1.add_assistant_message(session_id, 101, "I found options")

    policy = await store1.create_policy(
        session_id,
        101,
        workflow_state="AWAITING_CONFIRMATION",
        pending_confirmation_id="backend-confirmation-1",
        confirmation_owner_user_id=101,
        preview_total=2500,
    )
    print("INITIAL_SESSION_POLICY", bool(session_id), policy["workflow_state"])

    store2 = InMemorySessionStore(
        ttl_minutes=30,
        max_messages=4,
        session_factory=factory,
    )
    reconstructed = await store2.get_session(session_id, 101)
    reconstructed_policy = await store2.get_policy(session_id, 101)
    history = await store2.get_history(session_id, 101)
    print(
        "SURVIVES_RECONSTRUCTION",
        reconstructed["session_id"] == session_id,
        reconstructed_policy["pending_confirmation_id"] == "backend-confirmation-1",
        [message["role"] for message in history],
    )

    try:
        await store2.get_session(session_id, 202)
        print("CROSS_USER_SESSION False")
    except SessionUnauthorizedError:
        print("CROSS_USER_SESSION True")

    try:
        await store2.get_policy(session_id, 202)
        print("CROSS_USER_POLICY False")
    except SessionUnauthorizedError:
        print("CROSS_USER_POLICY True")

    policy_results = await asyncio.gather(*[
        InMemorySessionStore(
            ttl_minutes=30,
            max_messages=4,
            session_factory=factory,
        ).create_policy(session_id, 101)
        for _ in range(8)
    ])
    print("CONCURRENT_POLICY_UNIQUE", len({item["session_id"] for item in policy_results}) == 1)

    concurrent_sessions = await asyncio.gather(*[
        InMemorySessionStore(
            ttl_minutes=30,
            max_messages=4,
            session_factory=factory,
        ).create_session(101)
        for _ in range(8)
    ])
    print("CONCURRENT_SESSIONS_UNIQUE", len({item["session_id"] for item in concurrent_sessions}) == 8)

    for index in range(6):
        await store2.add_user_message(session_id, 101, f"Message {index}")
    bounded_history = await store2.get_history(session_id, 101)
    print("HISTORY_LIMIT", len(bounded_history), bounded_history[-1]["content"])

    expired_store = InMemorySessionStore(
        ttl_minutes=1,
        max_messages=4,
        session_factory=factory,
    )
    expired = await expired_store.create_session(101)
    expired_id = expired["session_id"]
    db = factory()
    row = db.query(__import__("backend.app.models", fromlist=["AgentSession"]).AgentSession).filter_by(
        session_id=expired_id
    ).first()
    row.expires_at = row.expires_at.replace(year=row.expires_at.year - 1)
    db.commit()
    db.close()
    try:
        await expired_store.get_policy(expired_id, 101)
        print("EXPIRED_POLICY False")
    except SessionExpiredError:
        print("EXPIRED_POLICY True")

    cleared = await store2.clear_pending_preview(
        session_id,
        101,
        workflow_state="ORDER_PLACED",
    )
    cleared_again = await store2.get_policy(session_id, 101)
    print(
        "PREVIEW_INVALIDATED",
        cleared["pending_confirmation_id"] is None,
        cleared_again["pending_confirmation_id"] is None,
        cleared_again["workflow_state"] == "ORDER_PLACED",
    )

    try:
        await store2.add_user_message(
            session_id,
            101,
            "Bearer super-secret-token",
        )
        print("CREDENTIAL_REJECTED False")
    except SessionContentError:
        print("CREDENTIAL_REJECTED True")

    db = factory()
    persisted = db.execute(text(
        "SELECT content FROM agent_messages"
    )).fetchall()
    policies = db.execute(text(
        "SELECT pending_confirmation_id FROM agent_policies"
    )).fetchall()
    db.close()
    persisted_text = " ".join(str(row[0]) for row in persisted)
    policy_text = " ".join(str(row[0]) for row in policies if row[0])
    print(
        "NO_CREDENTIALS_PERSISTED",
        "Bearer" not in persisted_text
        and "super-secret-token" not in persisted_text
        and "Bearer" not in policy_text,
    )

    engine.dispose()
    os.unlink(path)


asyncio.run(main())
