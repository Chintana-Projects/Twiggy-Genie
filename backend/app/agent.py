
import asyncio
import re
import json
from collections.abc import Awaitable, Callable, Mapping
from typing import Any

from .guardrails import ActionPolicy, ActionState
from .intent_recognizer import recognize_intent
from .schemas import AgentAction, AgentIntent
from .session_store import (
    InMemorySessionStore,
    SessionStoreError,
)
from .tool_executor import execute_validated_action


_CREDENTIAL_PATTERN = re.compile(
    r"(?i)(bearer\s+[A-Za-z0-9._~-]+|authorization\s*:|"
    r"(api[_-]?key|jwt|password|secret)\s*[:=]\s*\S+)"
)
_JWT_LIKE_PATTERN = re.compile(
    r"\b[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b"
)

_POSITIVE_CONFIRMATION_PATTERN = re.compile(
    r"(?i)^\s*(?:"
    r"yes(?:\s*,\s*(?:please\s*)?(?:place the order|confirm the additional ₹[\d,]+ charge))?"
    r"|confirm(?:ed)?"
    r"|proceed"
    r"|go ahead"
    r"|sure"
    r")\s*[.!]?\s*$"
)

_HIGH_VALUE_CONFIRMATION_PATTERN = re.compile(
    r"(?i)\b(confirm|proceed|place|approve)\b.{0,40}"
    r"\b(high|2000|2,000|extra|additional)\b"
)
_CART_VIEW_PATTERN = re.compile(
    r"(?i)\b(show|view|display|list|what(?:'s| is) in)\b"
    r".*\b(cart|basket)\b"
)

_CART_MODIFICATION_PATTERN = re.compile(
    r"(?i)\b(add|update|change|increase|decrease|remove|delete|checkout|place|cancel)\b"
)


def _is_cart_view_request(message: str) -> bool:
    return bool(
        _CART_VIEW_PATTERN.search(message)
        and not _CART_MODIFICATION_PATTERN.search(message)
    )
def _extract_explicit_menu_restaurant_id(message: str) -> str | None:
    has_menu_request = re.search(
        r"(?i)\b(menu|dishes|available dishes|food options|get_menu)\b",
        message,
    )

    restaurant_id = re.search(r"(?i)\bR\d+\b", message)

    if has_menu_request and restaurant_id:
        return restaurant_id.group(0).upper()

    return None

def _safe_text(value: str) -> str:
    if not isinstance(value, str):
        return str(value)

    return _JWT_LIKE_PATTERN.sub(
        "[REDACTED]",
        _CREDENTIAL_PATTERN.sub("[REDACTED]", value),
    )


def _extract_menu_context(tool_result: Any) -> dict | None:
    """
    Build conversation context from a successful, filtered GET_MENU result.

    Only dishes returned by the menu tool are stored. Dish IDs are validated
    before being included, and no database lookup or ID generation occurs here.
    """

    if not isinstance(tool_result, Mapping):
        return None

    # Some tool responses wrap the actual result.
    result = tool_result.get("result", tool_result)

    if not isinstance(result, Mapping):
        result = tool_result

    restaurant = result.get("restaurant")

    if not isinstance(restaurant, Mapping):
        restaurant = {}

    restaurant_id = (
        result.get("restaurant_id")
        or result.get("id")
        or restaurant.get("id")
    )

    restaurant_name = (
        result.get("restaurant_name")
        or result.get("name")
        or restaurant.get("name")
    )

    # Support common menu response field names.
    dishes = (
        result.get("dishes")
        or result.get("menu")
        or result.get("items")
    )

    # Some APIs nest the menu inside a restaurant/menu object.
    if isinstance(dishes, Mapping):
        dishes = (
            dishes.get("dishes")
            or dishes.get("items")
        )

    if not isinstance(dishes, list):
        return None

    if not isinstance(restaurant_id, str):
        return None

    if not re.fullmatch(
        r"R\d+",
        restaurant_id.strip(),
        flags=re.IGNORECASE,
    ):
        return None

    if not isinstance(restaurant_name, str) or not restaurant_name.strip():
        restaurant_name = restaurant_id

    safe_dishes = []

    for item in dishes:
        if not isinstance(item, Mapping):
            continue

        dish_id = (
            item.get("id")
            or item.get("dish_id")
        )

        dish_name = (
            item.get("name")
            or item.get("dish_name")
        )

        price = item.get("price")

        if (
            not isinstance(dish_id, str)
            or not re.fullmatch(
                r"D\d+",
                dish_id.strip(),
                flags=re.IGNORECASE,
            )
            or not isinstance(dish_name, str)
            or not dish_name.strip()
            or isinstance(price, bool)
            or not isinstance(price, (int, float))
            or price < 0
        ):
            continue

        safe_dishes.append({
            "id": dish_id.strip().upper(),
            "name": dish_name.strip(),
            "price": price,
        })

    if not safe_dishes:
        return None

    return {
        "restaurant_id": restaurant_id.strip().upper(),
        "restaurant_name": restaurant_name.strip(),
        "dishes": safe_dishes,
    }


class AgentOrchestrator:
    def __init__(
        self,
        session_store: InMemorySessionStore | None = None,
        intent_recognizer: Callable[..., Awaitable[AgentIntent]] = recognize_intent,
        action_executor: Callable[..., Awaitable[dict]] = execute_validated_action,
    ):
        self.session_store = session_store or InMemorySessionStore()
        self.intent_recognizer = intent_recognizer
        self.action_executor = action_executor
        self._policy_locks: dict[tuple[int, str], asyncio.Lock] = {}
        self._policy_locks_guard = asyncio.Lock()
        self._policy_versions: dict[tuple[int, str], str | None] = {}

    def _policy_key(
        self,
        authenticated_user_id: int,
        session_id: str,
    ) -> tuple[int, str]:
        return authenticated_user_id, session_id

    async def _get_policy_lock(
        self,
        authenticated_user_id: int,
        session_id: str,
    ) -> asyncio.Lock:
        key = self._policy_key(authenticated_user_id, session_id)

        async with self._policy_locks_guard:
            lock = self._policy_locks.get(key)

            if lock is None:
                lock = asyncio.Lock()
                self._policy_locks[key] = lock

        return lock

    async def get_action_policy(
        self,
        authenticated_user_id: int,
        session_id: str,
    ) -> ActionPolicy:
        lock = await self._get_policy_lock(
            authenticated_user_id,
            session_id,
        )

        async with lock:
            persisted = await self.session_store.get_policy(
                session_id,
                authenticated_user_id,
            )

            if persisted is None:
                await self.session_store.create_policy(
                    session_id,
                    authenticated_user_id,
                    workflow_state=ActionState.IDLE.value,
                )

                persisted = await self.session_store.get_policy(
                    session_id,
                    authenticated_user_id,
                )

            self._policy_versions[
                self._policy_key(authenticated_user_id, session_id)
            ] = persisted.get("updated_at") if persisted else None

            try:
                state = ActionState(persisted["workflow_state"])
            except (KeyError, ValueError):
                state = ActionState.IDLE

            policy = ActionPolicy(authenticated_user_id, state=state)

            confirmation_id = persisted.get("pending_confirmation_id")
            confirmation_owner = persisted.get(
                "confirmation_owner_user_id"
            )
            preview_total = persisted.get("preview_total")

            if (
                state in {
                    ActionState.PREVIEW_PENDING,
                    ActionState.AWAITING_CONFIRMATION,
                }
                and confirmation_id
                and confirmation_owner == authenticated_user_id
                and isinstance(preview_total, int)
            ):
                policy._preview_confirmation_id = confirmation_id
                policy._preview_user_id = confirmation_owner
                policy._preview_total = preview_total

            return policy

    async def clear_action_policy(
        self,
        authenticated_user_id: int,
        session_id: str,
    ) -> None:
        lock = await self._get_policy_lock(
            authenticated_user_id,
            session_id,
        )

        async with lock:
            key = self._policy_key(
                authenticated_user_id,
                session_id,
            )

            latest = await self.session_store.get_policy(
                session_id,
                authenticated_user_id,
            )

            expected = self._policy_versions.get(key)

            if (
                latest
                and expected
                and latest.get("updated_at") != expected
            ):
                return

            await self.session_store.clear_pending_preview(
                session_id,
                authenticated_user_id,
                workflow_state=ActionState.IDLE.value,
            )

            persisted = await self.session_store.get_policy(
                session_id,
                authenticated_user_id,
            )

            if persisted:
                self._policy_versions[key] = persisted.get("updated_at")

    async def _persist_action_policy(
        self,
        authenticated_user_id: int,
        session_id: str,
        policy: ActionPolicy,
    ) -> dict:
        lock = await self._get_policy_lock(
            authenticated_user_id,
            session_id,
        )

        async with lock:
            key = self._policy_key(
                authenticated_user_id,
                session_id,
            )

            latest = await self.session_store.get_policy(
                session_id,
                authenticated_user_id,
            )

            expected = self._policy_versions.get(key)

            if (
                latest
                and expected
                and latest.get("updated_at") != expected
            ):
                return latest

            updated = await self.session_store.update_policy(
                session_id=session_id,
                authenticated_user_id=authenticated_user_id,
                workflow_state=policy.state.value,
                pending_confirmation_id=policy._preview_confirmation_id,
                confirmation_owner_user_id=(
                    policy._preview_user_id
                    if policy._preview_confirmation_id
                    else None
                ),
                preview_total=policy._preview_total,
            )

            self._policy_versions[key] = updated.get("updated_at")

            return updated

    @staticmethod
    def _structured_result(
        response: str,
        action: AgentAction,
        tool_result: dict | None = None,
        waiting_for_clarification: bool = False,
        waiting_for_confirmation: bool = False,
        success: bool = True,
        error: str | None = None,
        tool_name: str | None = None,
    ) -> dict:
        return {
            "success": success,
            "response": _safe_text(response),
            "action": action.value,
            "tool_name": tool_name,
            "tool_result": tool_result,
            "waiting_for_clarification": waiting_for_clarification,
            "waiting_for_confirmation": waiting_for_confirmation,
            "error": _safe_text(error) if error else None,
        }

    async def process_structured_action(
        self,
        authenticated_user_id: int,
        jwt_token: str,
        session_id: str,
        action: AgentAction,
        arguments: Mapping[str, Any],
    ) -> dict:
        # Only expose the two actions required by restaurant and dish buttons.
        if action not in {
            AgentAction.GET_MENU,
            AgentAction.ADD_TO_CART,
        }:
            return self._structured_result(
                "This structured action is not supported.",
                AgentAction.ASK_QUESTION,
                success=False,
                error="Unsupported structured action.",
            )

        if (
            isinstance(authenticated_user_id, bool)
            or not isinstance(authenticated_user_id, int)
            or authenticated_user_id < 1
        ):
            return self._structured_result(
                "The authenticated user context is invalid.",
                AgentAction.ASK_QUESTION,
                success=False,
                error="Authenticated user context is invalid.",
            )

        if not isinstance(jwt_token, str) or not jwt_token.strip():
            return self._structured_result(
                "Authentication is required.",
                AgentAction.ASK_QUESTION,
                success=False,
                error="Authentication is required.",
            )

        try:
            await self.session_store.get_session(
                session_id,
                authenticated_user_id,
            )
        except SessionStoreError:
            return self._structured_result(
                "The conversation session is unavailable.",
                action,
                success=False,
                error="Conversation session is unavailable.",
            )
        except Exception:
            return self._structured_result(
                "The conversation session could not be accessed safely.",
                action,
                success=False,
                error="The conversation session could not be accessed safely.",
            )

        try:
            intent = AgentIntent(
                action=action,
                response=(
                    "Here is the restaurant menu."
                    if action == AgentAction.GET_MENU
                    else "The dish was added to your cart."
                ),
                tool_arguments=dict(arguments),
            )
        except Exception:
            return self._structured_result(
                "The requested action contains invalid arguments.",
                action,
                success=False,
                error="Invalid structured action arguments.",
            )

        policy = await self.get_action_policy(
            authenticated_user_id,
            session_id,
        )

        try:
            executor_result = await self.action_executor(
                intent,
                jwt_token,
                authenticated_user_id,
                policy=policy,
            )
        except Exception:
            executor_result = {
                "success": False,
                "tool_name": None,
                "error": "The requested action could not be completed safely.",
            }

        success = (
            isinstance(executor_result, Mapping)
            and bool(executor_result.get("success"))
        )

        tool_name = (
            executor_result.get("tool_name")
            if isinstance(executor_result, Mapping)
            else None
        )

        tool_result = (
            executor_result.get("result")
            if isinstance(executor_result, Mapping)
            else None
        )

        error = (
            executor_result.get("error")
            if isinstance(executor_result, Mapping)
            else "The requested action could not be completed safely."
        )

        await self._persist_action_policy(
            authenticated_user_id,
            session_id,
            policy,
        )

        return await self._finish(
            session_id=session_id,
            authenticated_user_id=authenticated_user_id,
            current_message=f"Structured action: {action.value}",
            response=(
                intent.response
                if success
                else error or "The requested action could not be completed."
            ),
            action=action,
            tool_result=tool_result if success else None,
            tool_name=tool_name,
            success=success,
            error=error if not success else None,
        )

    async def process_message(
        self,
        authenticated_user_id: int,
        jwt_token: str,
        session_id: str | None,
        current_message: str,
        profile_context: Mapping[str, Any] | None = None,
        action_policy: ActionPolicy | None = None,
    ) -> dict:
        if (
            isinstance(authenticated_user_id, bool)
            or not isinstance(authenticated_user_id, int)
        ):
            return self._structured_result(
                "The authenticated user context is invalid.",
                AgentAction.ASK_QUESTION,
                success=False,
                error="Authenticated user context is invalid.",
                waiting_for_clarification=True,
            )

        if authenticated_user_id < 1:
            return self._structured_result(
                "The authenticated user context is invalid.",
                AgentAction.ASK_QUESTION,
                success=False,
                error="Authenticated user context is invalid.",
                waiting_for_clarification=True,
            )

        if not isinstance(jwt_token, str) or not jwt_token.strip():
            return self._structured_result(
                "Authentication is required.",
                AgentAction.ASK_QUESTION,
                success=False,
                error="Authentication is required.",
            )

        if not isinstance(current_message, str) or not current_message.strip():
            return self._structured_result(
                "What would you like to do?",
                AgentAction.ASK_QUESTION,
                success=True,
                waiting_for_clarification=True,
            )

        try:
            if session_id is None:
                session = await self.session_store.create_session(
                    authenticated_user_id
                )
                session_id = session["session_id"]
            else:
                await self.session_store.get_session(
                    session_id,
                    authenticated_user_id,
                )

            history = await self.session_store.get_history(
                session_id,
                authenticated_user_id,
                limit=20,
            )

        except SessionStoreError:
            return self._structured_result(
                "The conversation session is unavailable.",
                AgentAction.ASK_QUESTION,
                success=False,
                error="Conversation session is unavailable.",
            )
        except Exception:
            return self._structured_result(
                "The conversation session could not be accessed safely.",
                AgentAction.ASK_QUESTION,
                success=False,
                error="The conversation session could not be accessed safely.",
            )

        policy = await self.get_action_policy(
            authenticated_user_id,
            session_id,
        )

        if action_policy is not None:
            if action_policy.authenticated_user_id != authenticated_user_id:
                return self._structured_result(
                    "The conversation policy is not valid for this user.",
                    AgentAction.ASK_QUESTION,
                    success=False,
                    error="Conversation policy is not valid for this user.",
                )

            persisted = await self.session_store.get_policy(
                session_id,
                authenticated_user_id,
            )

            if (
                persisted is None
                or persisted["workflow_state"] == ActionState.IDLE.value
            ):
                policy = action_policy

                await self._persist_action_policy(
                    authenticated_user_id,
                    session_id,
                    policy,
                )

        if policy.authenticated_user_id != authenticated_user_id:
            return self._structured_result(
                "The conversation policy is not valid for this user.",
                AgentAction.ASK_QUESTION,
                success=False,
                error="Conversation policy is not valid for this user.",
            )

        # ---------------------------------------------------------
        # ORDER CONFIRMATION
        # ---------------------------------------------------------

        pending_confirmation_id = policy._preview_confirmation_id

        has_owned_pending_preview = (
            policy.state in {
                ActionState.PREVIEW_PENDING,
                ActionState.AWAITING_CONFIRMATION,
            }
            and isinstance(pending_confirmation_id, str)
            and bool(pending_confirmation_id.strip())
            and policy._preview_user_id == policy.authenticated_user_id
        )

        explicit_confirmation = bool(
            _POSITIVE_CONFIRMATION_PATTERN.search(current_message)
        )

        confirm_high_value = False

        if has_owned_pending_preview and explicit_confirmation:
            confirm_high_value = bool(
        _HIGH_VALUE_CONFIRMATION_PATTERN.search(current_message)
    )
            intent = AgentIntent(
        action=AgentAction.PLACE_ORDER,
        response=(
            "Your confirmation has been received. "
            "I'm validating your order."
        ),
        tool_arguments={
            "confirmation_id": pending_confirmation_id,
            "confirm_high_value": confirm_high_value,
        },
    )
        elif _is_cart_view_request(current_message):
            intent = AgentIntent(
        action=AgentAction.VIEW_CART,
        response="Here is your current cart.",
        tool_arguments={},
    )
        elif _extract_explicit_menu_restaurant_id(current_message):
            restaurant_id = _extract_explicit_menu_restaurant_id(
        current_message
    )
            intent = AgentIntent(
        action=AgentAction.GET_MENU,
        response="Here is the available menu.",
        tool_arguments={
            "restaurant_id": restaurant_id,
        },
    )
        else:
            try:
                intent = await self.intent_recognizer(
            current_message,
            recent_history=history,
            profile_context=(
                dict(profile_context)
                if profile_context
                else None
            ),
        )
        
            except Exception:
                intent = None

        if not isinstance(intent, AgentIntent):
            await self._add_history_safely(
                session_store=self.session_store,
                session_id=session_id,
                authenticated_user_id=authenticated_user_id,
                user_message=current_message,
                assistant_response=(
                    "I could not safely determine the requested action."
                ),
            )

            return self._structured_result(
                "I could not safely determine the requested action.",
                AgentAction.ASK_QUESTION,
                success=False,
                error="Intent recognition failed safely.",
                waiting_for_clarification=True,
            )

        explicit_preview_confirmation = False

        if intent.action == AgentAction.PLACE_ORDER:
            is_pending_preview = policy.state in {
                ActionState.PREVIEW_PENDING,
                ActionState.AWAITING_CONFIRMATION,
            }

            positive_confirmation = bool(
                _POSITIVE_CONFIRMATION_PATTERN.search(current_message)
            )

            if not is_pending_preview:
                await self._persist_action_policy(
                    authenticated_user_id,
                    session_id,
                    policy,
                )

                return await self._finish(
                    session_id=session_id,
                    authenticated_user_id=authenticated_user_id,
                    current_message=current_message,
                    response="There is no pending preview to confirm.",
                    action=AgentAction.PLACE_ORDER,
                    success=False,
                    error="There is no pending preview to confirm.",
                    waiting_for_confirmation=False,
                )

            explicit_preview_confirmation = positive_confirmation

            confirm_high_value = bool(
                _HIGH_VALUE_CONFIRMATION_PATTERN.search(current_message)
            )

        try:
            executor_result = await self.action_executor(
                intent,
                jwt_token,
                authenticated_user_id,
                policy=policy,
                explicit_preview_confirmation=explicit_preview_confirmation,
                confirm_high_value=confirm_high_value,
            )

        except Exception:
            executor_result = {
                "success": False,
                "action": intent.action.value,
                "tool_name": None,
                "error": "The requested action could not be completed safely.",
            }

        waiting_for_confirmation = (
            intent.action == AgentAction.PREVIEW_ORDER
            and policy.state in {
                ActionState.PREVIEW_PENDING,
                ActionState.AWAITING_CONFIRMATION,
            }
        )

        waiting_for_clarification = (
            intent.action == AgentAction.ASK_QUESTION
            or intent.clarification_required
        )

        if isinstance(executor_result, Mapping):
            success = bool(executor_result.get("success"))
            tool_name = executor_result.get("tool_name")
            tool_result = executor_result.get("result")
            error = executor_result.get("error")

            response = (
                intent.response
                if success
                else error or "The requested action could not be completed."
            )

        else:
            success = False
            tool_name = None
            tool_result = None
            error = "The requested action could not be completed safely."
            response = error

        if intent.action == AgentAction.PLACE_ORDER:
            waiting_for_confirmation = (
                not success
                and policy.state in {
                    ActionState.AWAITING_CONFIRMATION,
                    ActionState.PREVIEW_PENDING,
                }
            )

        if intent.action == AgentAction.PLACE_ORDER:
            if success:
                await self.clear_action_policy(
                    authenticated_user_id,
                    session_id,
                )

            elif (
                explicit_preview_confirmation
                and not (
                    policy._preview_total is not None
                    and policy._preview_total > 2000
                    and not confirm_high_value
                )
            ):
                await self.clear_action_policy(
                    authenticated_user_id,
                    session_id,
                )

            else:
                await self._persist_action_policy(
                    authenticated_user_id,
                    session_id,
                    policy,
                )

        elif intent.action == AgentAction.CANCEL_ORDER and success:
            await self.clear_action_policy(
                authenticated_user_id,
                session_id,
            )

        else:
            await self._persist_action_policy(
                authenticated_user_id,
                session_id,
                policy,
            )

        return await self._finish(
            session_id=session_id,
            authenticated_user_id=authenticated_user_id,
            current_message=current_message,
            response=response,
            action=intent.action,
            tool_result=tool_result if success else None,
            tool_name=tool_name,
            waiting_for_clarification=waiting_for_clarification,
            waiting_for_confirmation=waiting_for_confirmation,
            success=success,
            error=error if not success else None,
        )

    async def _finish(
        self,
        session_id: str,
        authenticated_user_id: int,
        current_message: str,
        response: str,
        action: AgentAction,
        tool_result: dict | None = None,
        tool_name: str | None = None,
        waiting_for_clarification: bool = False,
        waiting_for_confirmation: bool = False,
        success: bool = True,
        error: str | None = None,
    ) -> dict:
        history_assistant_response = response

        # Preserve restaurant search context.
        if (
            success
            and action == AgentAction.SEARCH_RESTAURANTS
            and isinstance(tool_result, dict)
        ):
            restaurant_items = tool_result.get("restaurants")

            if isinstance(restaurant_items, list):
                references = [
                    {
                        "id": item.get("id"),
                        "name": item.get("name"),
                    }
                    for item in restaurant_items
                    if isinstance(item, dict)
                    and isinstance(item.get("id"), str)
                    and isinstance(item.get("name"), str)
                ]

                if references:
                    history_assistant_response = (
                        response
                        + "\nRestaurant search context: "
                        + json.dumps(
                            references,
                            ensure_ascii=False,
                        )
                    )

        # NEW: Preserve the safe, filtered menu context.
        # The intent recognizer uses this to resolve dish names to real IDs.
        if (
            success
            and action == AgentAction.GET_MENU
            and isinstance(tool_result, Mapping)
        ):
            menu_context = _extract_menu_context(tool_result)

            if menu_context:
                history_assistant_response = (
                    history_assistant_response
                    + "\nRestaurant menu context: "
                    + json.dumps(
                        menu_context,
                        ensure_ascii=False,
                        separators=(",", ":"),
                    )
                )

        await self._add_history_safely(
            session_store=self.session_store,
            session_id=session_id,
            authenticated_user_id=authenticated_user_id,
            user_message=current_message,
            assistant_response=history_assistant_response,
        )

        return self._structured_result(
            response=response,
            action=action,
            tool_result=tool_result,
            waiting_for_clarification=waiting_for_clarification,
            waiting_for_confirmation=waiting_for_confirmation,
            success=success,
            error=error,
            tool_name=tool_name,
        )

    @staticmethod
    async def _add_history_safely(
        session_store: InMemorySessionStore,
        session_id: str,
        authenticated_user_id: int,
        user_message: str,
        assistant_response: str,
    ) -> None:
        safe_user = _safe_text(user_message).strip()
        safe_assistant = _safe_text(assistant_response).strip()

        if not safe_user:
            safe_user = "A request was submitted."

        if not safe_assistant:
            safe_assistant = "I could not complete the request safely."

        try:
            await session_store.add_user_message(
                session_id,
                authenticated_user_id,
                safe_user,
            )

            await session_store.add_assistant_message(
                session_id,
                authenticated_user_id,
                safe_assistant,
            )

        except SessionStoreError:
            return
