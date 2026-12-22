import asyncio
import sys

sys.path.insert(0, r"C:\Users\DEll\Downloads\1797832421911-twiggy_genie_v1\twiggy_genie_v1\twiggy-genie")

from fastapi import FastAPI
from fastapi.testclient import TestClient
from fastapi.security import HTTPAuthorizationCredentials

from backend.app.agent_routes import (
    router,
    get_agent_orchestrator,
    get_session_store,
)
from backend.app.auth import get_current_user
from backend.app.models import User
from backend.app.session_store import InMemorySessionStore


class MockAgent:
    def __init__(self):
        self.calls = []

    async def process_message(
        self,
        authenticated_user_id,
        jwt_token,
        session_id,
        current_message,
        profile_context,
    ):
        self.calls.append({
            "authenticated_user_id": authenticated_user_id,
            "jwt_token": jwt_token,
            "session_id": session_id,
            "current_message": current_message,
            "profile_context": dict(profile_context),
        })
        return {
            "success": True,
            "response": "Found safe options.",
            "action": "SEARCH_RESTAURANTS",
            "tool_name": "search_restaurants",
            "tool_result": {"restaurants": []},
            "waiting_for_clarification": False,
            "waiting_for_confirmation": False,
            "error": None,
        }


store = InMemorySessionStore(ttl_minutes=30, max_messages=100)
mock_agent = MockAgent()
app = FastAPI()
app.include_router(router)

user1 = User(
    id=101,
    name="User One",
    email="one@example.com",
    password_hash="not-used",
    city="Bengaluru",
    diet="veg",
    allergens=["peanut"],
    budget=500,
)
user2 = User(
    id=202,
    name="User Two",
    email="two@example.com",
    password_hash="not-used",
    city="Mumbai",
    diet="nonveg",
    allergens=[],
    budget=800,
)

active_user = {"value": user1}


def override_current_user():
    return active_user["value"]


app.dependency_overrides[get_current_user] = override_current_user
app.dependency_overrides[get_session_store] = lambda: store
app.dependency_overrides[get_agent_orchestrator] = lambda: mock_agent

client = TestClient(app)


async def setup_sessions():
    return await store.create_session(101), await store.create_session(202)


session1, session2 = asyncio.run(setup_sessions())

unauth_app = FastAPI()
unauth_app.include_router(router)
unauth_app.dependency_overrides[get_session_store] = lambda: store
unauth_app.dependency_overrides[get_agent_orchestrator] = lambda: mock_agent
unauth_client = TestClient(unauth_app)

print("UNAUTH_SESSION", unauth_client.post("/api/agent/sessions").status_code)
print("UNAUTH_CHAT", unauth_client.post("/api/agent/chat", json={
    "session_id": session1["session_id"],
    "message": "Find food",
}).status_code)
print("INVALID_JWT", unauth_client.post(
    "/api/agent/sessions",
    headers={"Authorization": "Bearer invalid-token"},
).status_code)

headers1 = {"Authorization": "Bearer test-jwt-one"}
headers2 = {"Authorization": "Bearer test-jwt-two"}

created = client.post("/api/agent/sessions", headers=headers1)
print("SESSION_CREATED", created.status_code == 200, bool(created.json().get("session_id")))

chat = client.post(
    "/api/agent/chat",
    headers=headers1,
    json={"session_id": session1["session_id"], "message": "Find vegetarian food"},
)
print("CHAT_SUCCESS", chat.status_code == 200)
print("JWT_FORWARD_ONLY", mock_agent.calls[-1]["jwt_token"] == "test-jwt-one")
print("JWT_NOT_RESPONSE", "test-jwt-one" not in chat.text)

empty = client.post(
    "/api/agent/chat",
    headers=headers1,
    json={"session_id": session1["session_id"], "message": "   "},
)
print("EMPTY_REJECTED", empty.status_code == 422)

missing = client.post(
    "/api/agent/chat",
    headers=headers1,
    json={"session_id": "missing-session", "message": "Find food"},
)
print("MISSING_SESSION", missing.status_code == 404)

active_user["value"] = user2
cross = client.post(
    "/api/agent/chat",
    headers=headers2,
    json={"session_id": session1["session_id"], "message": "Find food"},
)
print("CROSS_USER_REJECTED", cross.status_code == 404)

active_user["value"] = user1
trusted_profile = client.post(
    "/api/agent/chat",
    headers=headers1,
    json={
        "session_id": session1["session_id"],
        "message": "Find food",
        "user_id": 202,
        "diet": "nonveg",
        "allergens": [],
        "city": "Mumbai",
    },
)
print("OVERRIDE_FIELDS_REJECTED", trusted_profile.status_code == 422)

successful_profile = client.post(
    "/api/agent/chat",
    headers=headers1,
    json={"session_id": session1["session_id"], "message": "Find food"},
)
call = mock_agent.calls[-1]
print(
    "TRUSTED_PROFILE",
    call["profile_context"]["diet"] == "veg",
    call["profile_context"]["allergens"] == ["peanut"],
    call["profile_context"]["city"] == "Bengaluru",
)

bad_body = client.post(
    "/api/agent/chat",
    headers=headers1,
    json={"session_id": session1["session_id"]},
)
print("MISSING_MESSAGE", bad_body.status_code == 422)

class ErrorAgent:
    async def process_message(self, **kwargs):
        raise RuntimeError("secret internal error")

app.dependency_overrides[get_agent_orchestrator] = lambda: ErrorAgent()
safe_error = client.post(
    "/api/agent/chat",
    headers=headers1,
    json={"session_id": session1["session_id"], "message": "Find food"},
)
print("SAFE_AGENT_ERROR", safe_error.status_code == 502, "secret" not in safe_error.text)
