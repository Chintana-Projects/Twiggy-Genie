from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, ConfigDict, Field

from .auth import get_current_user, security
from .models import User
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
    if credentials is None:
        raise HTTPException(status_code=401, detail="Authentication required")

    jwt_token = credentials.credentials
    if not jwt_token:
        raise HTTPException(status_code=401, detail="Authentication required")

    if not request.message.strip():
        raise HTTPException(status_code=422, detail="Message must not be empty")

    try:
        await store.get_session(request.session_id, current_user.id)
    except SessionUnauthorizedError:
        raise HTTPException(status_code=404, detail="Session not found")
    except SessionExpiredError:
        raise HTTPException(status_code=404, detail="Session not found")
    except SessionNotFoundError:
        raise HTTPException(status_code=404, detail="Session not found")
    except Exception:
        raise HTTPException(status_code=500, detail="Session could not be validated")

    profile_context = {
        "city": current_user.city,
        "diet": current_user.diet,
        "allergens": list(current_user.allergens or []),
        "budget": current_user.budget,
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
