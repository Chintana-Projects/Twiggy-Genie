import asyncio
import os
import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Literal

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from .database import SessionLocal, create_database
from .models import AgentMessage, AgentPolicy, AgentSession


SessionRole = Literal["user", "assistant"]


class SessionStoreError(RuntimeError):
    pass


class SessionNotFoundError(SessionStoreError):
    pass


class SessionExpiredError(SessionStoreError):
    pass


class SessionUnauthorizedError(SessionStoreError):
    pass


class SessionContentError(SessionStoreError):
    pass


def get_session_ttl_minutes() -> int:
    raw = (os.getenv("AGENT_SESSION_TTL_MINUTES") or "1440").strip()
    try:
        ttl = int(raw)
    except ValueError as exc:
        raise ValueError("AGENT_SESSION_TTL_MINUTES must be a positive integer") from exc
    if ttl < 1:
        raise ValueError("AGENT_SESSION_TTL_MINUTES must be a positive integer")
    return ttl


def get_max_session_messages() -> int:
    raw = (os.getenv("AGENT_SESSION_MAX_MESSAGES") or "100").strip()
    try:
        maximum = int(raw)
    except ValueError as exc:
        raise ValueError("AGENT_SESSION_MAX_MESSAGES must be a positive integer") from exc
    if maximum < 1:
        raise ValueError("AGENT_SESSION_MAX_MESSAGES must be a positive integer")
    return maximum


@dataclass(frozen=True)
class ConversationMessage:
    role: SessionRole
    content: str
    timestamp: datetime

    def to_dict(self) -> dict:
        return {
            "role": self.role,
            "content": self.content,
            "timestamp": self.timestamp.isoformat(),
        }


_CREDENTIAL_PATTERNS = (
    re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~-]+"),
    re.compile(r"(?i)\bauthorization\s*:\s*[^\s]+"),
    re.compile(r"(?i)\b(api[_-]?key|jwt|password|secret)\s*[:=]\s*\S+"),
)


def _validate_message_content(content: str) -> str:
    if not isinstance(content, str):
        raise SessionContentError("Message content must be a string")
    content = content.strip()
    if not content:
        raise SessionContentError("Message content must not be empty")
    if len(content) > 10000:
        raise SessionContentError("Message content is too long")
    if any(pattern.search(content) for pattern in _CREDENTIAL_PATTERNS):
        raise SessionContentError("Credentials must not be stored in conversation messages")
    return content


def _validate_user_id(authenticated_user_id: int) -> None:
    if isinstance(authenticated_user_id, bool) or not isinstance(authenticated_user_id, int):
        raise ValueError("Authenticated user ID must be an integer")
    if authenticated_user_id < 1:
        raise ValueError("Authenticated user ID must be positive")


class SQLiteSessionStore:
    def __init__(
        self,
        ttl_minutes: int | None = None,
        max_messages: int | None = None,
        session_factory=None,
    ):
        self._ttl_minutes = ttl_minutes if ttl_minutes is not None else get_session_ttl_minutes()
        self._max_messages = max_messages if max_messages is not None else get_max_session_messages()
        if self._ttl_minutes < 1:
            raise ValueError("Session TTL must be positive")
        if self._max_messages < 1:
            raise ValueError("Maximum session messages must be positive")
        self._session_factory = session_factory or SessionLocal
        bind = getattr(self._session_factory, "kw", {}).get("bind")
        if bind is not None:
            create_database(bind)
        else:
            create_database()
        self._lock = asyncio.Lock()

    def _now(self) -> datetime:
        return datetime.now(timezone.utc).replace(tzinfo=None)

    def _session_dict(self, session: AgentSession) -> dict:
        return {
            "session_id": session.session_id,
            "authenticated_user_id": session.owner_user_id,
            "created_at": session.created_at.isoformat(),
            "updated_at": session.updated_at.isoformat(),
            "expires_at": session.expires_at.isoformat(),
            "message_count": 0,
        }

    def _owned_session(self, db, session_id: str, authenticated_user_id: int):
        session = db.query(AgentSession).filter(
            AgentSession.session_id == session_id,
            AgentSession.owner_user_id == authenticated_user_id,
        ).first()
        if session is None:
            if db.query(AgentSession).filter(
                AgentSession.session_id == session_id
            ).first():
                raise SessionUnauthorizedError("Session is not accessible to this user")
            raise SessionNotFoundError("Session not found")
        now = self._now()
        if session.expires_at <= now:
            db.query(AgentMessage).filter(
                AgentMessage.session_id == session_id,
                AgentMessage.owner_user_id == authenticated_user_id,
            ).delete(synchronize_session=False)
            db.query(AgentPolicy).filter(
                AgentPolicy.session_id == session_id,
                AgentPolicy.owner_user_id == authenticated_user_id,
            ).delete(synchronize_session=False)
            db.delete(session)
            db.commit()
            raise SessionExpiredError("Session has expired")
        return session

    async def purge_expired(self) -> int:
        async with self._lock:
            db = self._session_factory()
            try:
                now = self._now()
                sessions = db.query(AgentSession).filter(
                    AgentSession.expires_at <= now
                ).all()
                count = len(sessions)
                for session in sessions:
                    db.query(AgentMessage).filter(
                        AgentMessage.session_id == session.session_id,
                        AgentMessage.owner_user_id == session.owner_user_id,
                    ).delete(synchronize_session=False)
                    db.query(AgentPolicy).filter(
                        AgentPolicy.session_id == session.session_id,
                        AgentPolicy.owner_user_id == session.owner_user_id,
                    ).delete(synchronize_session=False)
                    db.delete(session)
                db.commit()
                return count
            finally:
                db.close()

    async def create_session(self, authenticated_user_id: int) -> dict:
        _validate_user_id(authenticated_user_id)
        async with self._lock:
            db = self._session_factory()
            try:
                now = self._now()
                session_id = str(uuid.uuid4())
                session = AgentSession(
                    session_id=session_id,
                    owner_user_id=authenticated_user_id,
                    created_at=now,
                    updated_at=now,
                    expires_at=now + timedelta(minutes=self._ttl_minutes),
                )
                db.add(session)
                db.commit()
                db.refresh(session)
                return self._session_dict(session)
            except IntegrityError as exc:
                db.rollback()
                raise SessionStoreError("Could not create session") from exc
            finally:
                db.close()

    async def get_session(self, session_id: str, authenticated_user_id: int) -> dict:
        _validate_user_id(authenticated_user_id)
        async with self._lock:
            db = self._session_factory()
            try:
                session = self._owned_session(db, session_id, authenticated_user_id)
                message_count = db.query(func.count(AgentMessage.id)).filter(
                    AgentMessage.session_id == session_id,
                    AgentMessage.owner_user_id == authenticated_user_id,
                ).scalar()
                result = self._session_dict(session)
                result["message_count"] = int(message_count or 0)
                return result
            finally:
                db.close()

    async def add_user_message(
        self,
        session_id: str,
        authenticated_user_id: int,
        content: str,
    ) -> dict:
        return await self._add_message(session_id, authenticated_user_id, "user", content)

    async def add_assistant_message(
        self,
        session_id: str,
        authenticated_user_id: int,
        content: str,
    ) -> dict:
        return await self._add_message(session_id, authenticated_user_id, "assistant", content)

    async def _add_message(
        self,
        session_id: str,
        authenticated_user_id: int,
        role: SessionRole,
        content: str,
    ) -> dict:
        safe_content = _validate_message_content(content)
        async with self._lock:
            db = self._session_factory()
            try:
                session = self._owned_session(db, session_id, authenticated_user_id)
                next_index = db.query(func.coalesce(func.max(AgentMessage.message_index), -1)).filter(
                    AgentMessage.session_id == session_id,
                    AgentMessage.owner_user_id == authenticated_user_id,
                ).scalar()
                now = self._now()
                message = AgentMessage(
                    session_id=session_id,
                    owner_user_id=authenticated_user_id,
                    message_index=int(next_index) + 1,
                    role=role,
                    content=safe_content,
                    timestamp=now,
                )
                db.add(message)
                session.updated_at = now
                session.expires_at = now + timedelta(minutes=self._ttl_minutes)
                db.flush()

                excess = db.query(func.count(AgentMessage.id)).filter(
                    AgentMessage.session_id == session_id,
                    AgentMessage.owner_user_id == authenticated_user_id,
                ).scalar()
                if int(excess or 0) > self._max_messages:
                    remove_count = int(excess or 0) - self._max_messages
                    old_messages = db.query(AgentMessage).filter(
                        AgentMessage.session_id == session_id,
                        AgentMessage.owner_user_id == authenticated_user_id,
                    ).order_by(AgentMessage.message_index.asc()).limit(remove_count).all()
                    for old_message in old_messages:
                        db.delete(old_message)

                db.commit()
                db.refresh(message)
                return ConversationMessage(
                    role=role,
                    content=safe_content,
                    timestamp=now,
                ).to_dict()
            except IntegrityError as exc:
                db.rollback()
                raise SessionStoreError("Could not persist conversation message") from exc
            finally:
                db.close()

    async def get_history(
        self,
        session_id: str,
        authenticated_user_id: int,
        limit: int | None = None,
    ) -> list[dict]:
        if limit is not None:
            if isinstance(limit, bool) or not isinstance(limit, int):
                raise ValueError("History limit must be an integer")
            if limit < 1:
                raise ValueError("History limit must be positive")

        async with self._lock:
            db = self._session_factory()
            try:
                self._owned_session(db, session_id, authenticated_user_id)
                query = db.query(AgentMessage).filter(
                    AgentMessage.session_id == session_id,
                    AgentMessage.owner_user_id == authenticated_user_id,
                ).order_by(AgentMessage.message_index.asc())
                if limit is not None:
                    count = query.count()
                    if count > limit:
                        query = query.offset(count - limit)
                    else:
                        query = query
                messages = query.all()
                return [
                    ConversationMessage(
                        role=message.role,
                        content=message.content,
                        timestamp=message.timestamp,
                    ).to_dict()
                    for message in messages
                ]
            finally:
                db.close()

    async def delete_session(
        self,
        session_id: str,
        authenticated_user_id: int,
    ) -> bool:
        async with self._lock:
            db = self._session_factory()
            try:
                session = self._owned_session(db, session_id, authenticated_user_id)
                db.query(AgentMessage).filter(
                    AgentMessage.session_id == session_id,
                    AgentMessage.owner_user_id == authenticated_user_id,
                ).delete(synchronize_session=False)
                db.query(AgentPolicy).filter(
                    AgentPolicy.session_id == session_id,
                    AgentPolicy.owner_user_id == authenticated_user_id,
                ).delete(synchronize_session=False)
                db.delete(session)
                db.commit()
                return True
            finally:
                db.close()

    async def get_policy(
        self,
        session_id: str,
        authenticated_user_id: int,
    ) -> dict | None:
        async with self._lock:
            db = self._session_factory()
            try:
                self._owned_session(db, session_id, authenticated_user_id)
                policy = db.query(AgentPolicy).filter(
                    AgentPolicy.session_id == session_id,
                    AgentPolicy.owner_user_id == authenticated_user_id,
                ).first()
                return self._policy_dict(policy) if policy else None
            finally:
                db.close()

    async def create_policy(
        self,
        session_id: str,
        authenticated_user_id: int,
        workflow_state: str = "IDLE",
        pending_confirmation_id: str | None = None,
        confirmation_owner_user_id: int | None = None,
        preview_total: int | None = None,
    ) -> dict:
        _validate_user_id(authenticated_user_id)
        async with self._lock:
            db = self._session_factory()
            try:
                self._owned_session(db, session_id, authenticated_user_id)
                existing = db.query(AgentPolicy).filter(
                    AgentPolicy.session_id == session_id,
                    AgentPolicy.owner_user_id == authenticated_user_id,
                ).first()
                if existing:
                    return self._policy_dict(existing)

                policy = AgentPolicy(
                    session_id=session_id,
                    owner_user_id=authenticated_user_id,
                    workflow_state=workflow_state,
                    pending_confirmation_id=pending_confirmation_id,
                    confirmation_owner_user_id=confirmation_owner_user_id,
                    preview_total=preview_total,
                    updated_at=self._now(),
                )
                db.add(policy)
                db.commit()
                db.refresh(policy)
                return self._policy_dict(policy)
            except IntegrityError:
                db.rollback()
                policy = db.query(AgentPolicy).filter(
                    AgentPolicy.session_id == session_id,
                    AgentPolicy.owner_user_id == authenticated_user_id,
                ).first()
                if policy:
                    return self._policy_dict(policy)
                raise SessionStoreError("Could not create policy")
            finally:
                db.close()

    async def update_policy(
        self,
        session_id: str,
        authenticated_user_id: int,
        workflow_state: str,
        pending_confirmation_id: str | None = None,
        confirmation_owner_user_id: int | None = None,
        preview_total: int | None = None,
    ) -> dict:
        async with self._lock:
            db = self._session_factory()
            try:
                self._owned_session(db, session_id, authenticated_user_id)
                policy = db.query(AgentPolicy).filter(
                    AgentPolicy.session_id == session_id,
                    AgentPolicy.owner_user_id == authenticated_user_id,
                ).first()
                if policy is None:
                    policy = AgentPolicy(
                        session_id=session_id,
                        owner_user_id=authenticated_user_id,
                        workflow_state=workflow_state,
                        pending_confirmation_id=pending_confirmation_id,
                        confirmation_owner_user_id=confirmation_owner_user_id,
                        preview_total=preview_total,
                        updated_at=self._now(),
                    )
                    db.add(policy)
                else:
                    policy.workflow_state = workflow_state
                    policy.pending_confirmation_id = pending_confirmation_id
                    policy.confirmation_owner_user_id = confirmation_owner_user_id
                    policy.preview_total = preview_total
                    policy.updated_at = self._now()
                db.commit()
                db.refresh(policy)
                return self._policy_dict(policy)
            finally:
                db.close()

    async def clear_pending_preview(
        self,
        session_id: str,
        authenticated_user_id: int,
        workflow_state: str = "IDLE",
    ) -> dict:
        return await self.update_policy(
            session_id=session_id,
            authenticated_user_id=authenticated_user_id,
            workflow_state=workflow_state,
            pending_confirmation_id=None,
            confirmation_owner_user_id=None,
            preview_total=None,
        )

    invalidate_pending_preview = clear_pending_preview

    @staticmethod
    def _policy_dict(policy: AgentPolicy) -> dict:
        return {
            "session_id": policy.session_id,
            "owner_user_id": policy.owner_user_id,
            "workflow_state": policy.workflow_state,
            "pending_confirmation_id": policy.pending_confirmation_id,
            "confirmation_owner_user_id": policy.confirmation_owner_user_id,
            "preview_total": policy.preview_total,
            "updated_at": policy.updated_at.isoformat(),
        }


InMemorySessionStore = SQLiteSessionStore
