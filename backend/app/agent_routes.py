
import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import selectinload

from .auth import get_current_user, security
from .database import SessionLocal
from .models import Order, User
from .schemas import AgentAction
from .session_store import (
    InMemorySessionStore,
    SessionExpiredError,
    SessionNotFoundError,
    SessionUnauthorizedError,
)
from .agent import AgentOrchestrator


router = APIRouter(prefix="/api/agent", tags=["Twiggy Agent"])

_session_store = InMemorySessionStore()
_agent_orchestrator = AgentOrchestrator(session_store=_session_store)


def _get_recent_order_preferences(user_id: int) -> list[str]:
    """Return distinct dish names from this user's five most recent non-cancelled orders."""
    db = SessionLocal()
    try:
        orders = (
            db.query(Order)
            .options(selectinload(Order.items))
            .filter(
                Order.user_id == user_id,
                Order.status != "CANCELLED",
            )
            .order_by(Order.created_at.desc())
            .limit(5)
            .all()
        )

        preferences = []
        seen = set()

        for order in orders:
            for item in order.items:
                name = (item.dish_name or "").strip()
                key = name.casefold()

                if name and key not in seen:
                    seen.add(key)
                    preferences.append(name[:80])

                if len(preferences) >= 8:
                    return preferences

        return preferences
    finally:
        db.close()


def get_session_store() -> InMemorySessionStore:
    return _session_store


def get_agent_orchestrator(
    store: InMemorySessionStore = Depends(get_session_store),
) -> AgentOrchestrator:
    if _agent_orchestrator.session_store is not store:
        _agent_orchestrator.session_store = store
    return _agent_orchestrator


class AgentChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: str = Field(min_length=1, max_length=200)
    message: str = Field(min_length=1, max_length=10000)


@router.post("/sessions")
async def create_agent_session(
    current_user: User = Depends(get_current_user),
    store: InMemorySessionStore = Depends(get_session_store),
):
    session = await store.create_session(current_user.id)
    return {
        "success": True,
        "session_id": session["session_id"],
        "message": "Agent session created",
    }


@router.post("/chat")
async def chat_with_agent(
    request: AgentChatRequest,
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
    current_user: User = Depends(get_current_user),
    store: InMemorySessionStore = Depends(get_session_store),
    agent: AgentOrchestrator = Depends(get_agent_orchestrator),
):
    if credentials is None or not credentials.credentials:
        raise HTTPException(status_code=401, detail="Authentication required")

    jwt_token = credentials.credentials

    if not request.message.strip():
        raise HTTPException(status_code=422, detail="Message must not be empty")

    try:
        await store.get_session(request.session_id, current_user.id)
    except (
        SessionUnauthorizedError,
        SessionExpiredError,
        SessionNotFoundError,
    ):
        raise HTTPException(status_code=404, detail="Session not found")
    except Exception:
        raise HTTPException(
            status_code=500,
            detail="Session could not be validated",
        )

    profile_context = {
        "city": current_user.city,
        "diet": current_user.diet,
        "allergens": list(current_user.allergens or []),
        "budget": current_user.budget,
        "past_order_preferences": _get_recent_order_preferences(current_user.id),
    }

    try:
        result = await agent.process_message(
            authenticated_user_id=current_user.id,
            jwt_token=jwt_token,
            session_id=request.session_id,
            current_message=request.message.strip(),
            profile_context=profile_context,
        )
    except Exception:
        raise HTTPException(
            status_code=502,
            detail="Agent request could not be completed safely",
        )

    return result


@router.post("/chat/stream")
async def chat_with_agent_stream(
    request: AgentChatRequest,
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
    current_user: User = Depends(get_current_user),
    store: InMemorySessionStore = Depends(get_session_store),
    agent: AgentOrchestrator = Depends(get_agent_orchestrator),
):
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=401,
            detail="Authentication required",
        )

    jwt_token = credentials.credentials

    if not request.message.strip():
        raise HTTPException(
            status_code=422,
            detail="Message must not be empty",
        )

    try:
        await store.get_session(request.session_id, current_user.id)
    except (
        SessionUnauthorizedError,
        SessionExpiredError,
        SessionNotFoundError,
    ):
        raise HTTPException(status_code=404, detail="Session not found")
    except Exception:
        raise HTTPException(
            status_code=500,
            detail="Session could not be validated",
        )

    profile_context = {
        "city": current_user.city,
        "diet": current_user.diet,
        "allergens": list(current_user.allergens or []),
        "budget": current_user.budget,
        "past_order_preferences": _get_recent_order_preferences(current_user.id),
    }

    event_queue: asyncio.Queue = asyncio.Queue()
    llm_usage = {
    "prompt_tokens": 0,
    "completion_tokens": 0,
    "total_tokens": 0,
}
    def on_llm_usage(usage: dict[str, int]):
        for key in llm_usage:
            llm_usage[key] += usage.get(key, 0)
    async def on_tool_event(event: dict):
        await event_queue.put(("tool", event))

    async def run_agent():
        try:
            result = await agent.process_message(
                authenticated_user_id=current_user.id,
                jwt_token=jwt_token,
                session_id=request.session_id,
                current_message=request.message.strip(),
                profile_context=profile_context,
                on_tool_event=on_tool_event,
                on_llm_usage=on_llm_usage,
            )
            await event_queue.put(("usage", llm_usage))

            await event_queue.put(("final", result))

        except Exception:
            await event_queue.put((
                "error",
                {
                    "message": "Agent request could not be completed safely."
                },
            ))

        finally:
            await event_queue.put(None)

    async def event_stream():
        task = asyncio.create_task(run_agent())

        try:
            while True:
                item = await event_queue.get()

                if item is None:
                    break

                event_name, payload = item

                yield (
                    f"event: {event_name}\n"
                    f"data: {json.dumps(payload, ensure_ascii=False, default=str)}\n\n"
                )

        finally:
            if not task.done():
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


class StructuredActionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: str = Field(min_length=1, max_length=200)
    action: AgentAction
    arguments: dict


@router.post("/action")
async def execute_structured_action(
    payload: StructuredActionRequest,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    current_user: User = Depends(get_current_user),
    orchestrator: AgentOrchestrator = Depends(get_agent_orchestrator),
):
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=401,
            detail="Authentication required",
        )

    if payload.action not in {
        AgentAction.GET_MENU,
        AgentAction.ADD_TO_CART,
    }:
        raise HTTPException(
            status_code=400,
            detail="Unsupported structured action",
        )

    return await orchestrator.process_structured_action(
        authenticated_user_id=current_user.id,
        jwt_token=credentials.credentials,
        session_id=payload.session_id,
        action=payload.action,
        arguments=payload.arguments,
    )
