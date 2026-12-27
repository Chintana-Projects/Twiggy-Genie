
import asyncio
import re
import json
from datetime import datetime, timedelta
from uuid import uuid4
from collections.abc import Awaitable, Callable, Mapping
from typing import Any

from .guardrails import ActionPolicy, ActionState
from .database import SessionLocal
from .models import CancellationConfirmation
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
    r"yes(?:\s*,?\s*(?:please\s*)?(?:"
    r"place(?:\s+(?:the|my))?\s+order|"
    r"place it|"
    r"confirm(?:\s+(?:my|the|this))?(?:\s+order)?|"
    r"proceed|"
    r"confirm\s+the\s+(?:additional|extra|high|2000|2,000)"
    r"(?:\s+[\w,]+)*\s+charge"
    r"))?"
    r"|yeah|yep|sure|"
    r"i\s+confirm(?:\s+(?:my|the|this))?(?:\s+order)?|"
    r"confirm(?:\s+(?:my|the|this))?(?:\s+order)?|"
    r"place(?:\s+(?:the|my))?\s+order|"
    r"place it|"
    r"go ahead(?:\s+and\s+place(?:\s+(?:the|my))?\s+order)?|"
    r"proceed(?:\s+with\s+the\s+order)?|"
    r"(?:confirm|approve|proceed|place)\s+the\s+"
    r"(?:additional|extra|high|2000|2,000)"
    r"(?:\s+[\w,]+)*\s+charge"
    r")\s*[.!]?\s*$"
)



_HIGH_VALUE_CONFIRMATION_PATTERN = re.compile(
    r"(?i)\b(?:confirm|proceed|place|approve)\b.{0,60}"
    r"\b(?:high|2000|2,000|extra|additional)\b"
)

_CART_VIEW_PATTERN = re.compile(
    r"(?i)\b(show|view|display|list|what(?:'s| is) in)\b"
    r".*\b(cart|basket)\b"
)

_CART_MODIFICATION_PATTERN = re.compile(
    r"(?i)\b(add|update|change|increase|decrease|remove|delete|"
    r"replace|swap|substitute|checkout|place|cancel)\b"
)

_CART_EDIT_PATTERN = re.compile(
    r"(?i)\b(remove|delete|take\s+out|change|update|set|"
    r"increase|decrease|reduce|make|replace|swap|substitute)\b"
)

_SUBSTITUTION_PATTERN = re.compile(
    r"(?i)\b(replace|swap|substitute|instead|"
    r"less\s+spicy|more\s+spicy|milder|spicier)\b"
)


def _is_cart_view_request(message: str) -> bool:
    return bool(
        _CART_VIEW_PATTERN.search(message)
        and not _CART_MODIFICATION_PATTERN.search(message)
    )


def _is_substitution_request(message: str) -> bool:
    """Identify requests to replace a cart dish with an alternative."""
    if not isinstance(message, str):
        return False

    return bool(_SUBSTITUTION_PATTERN.search(message))

def _is_cart_edit_request(message: str) -> bool:
    has_edit_verb = bool(_CART_EDIT_PATTERN.search(message))

    has_cart_reference = bool(
        re.search(
            r"(?i)\b(cart|basket|item|dish|quantity|portion|pieces?)\b",
            message,
        )
    )

    has_contextual_reference = bool(
        re.search(r"(?i)\b(that|this|it|same)\b", message)
    )

    has_spice_request = bool(
        re.search(
            r"(?i)\b(less\s+spicy|more\s+spicy|milder|spicier)\b",
            message,
        )
    )

    return bool(
        (has_edit_verb and (has_cart_reference or has_contextual_reference))
        or has_spice_request
    )


def _extract_explicit_menu_restaurant_id(
    message: str,
) -> str | None:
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
    before being included. Spice and dietary metadata are retained only when
    they have valid types and values.
    """

    if not isinstance(tool_result, Mapping):
        return None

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

    dishes = (
        result.get("dishes")
        or result.get("menu")
        or result.get("items")
    )

    if isinstance(dishes, Mapping):
        dishes = dishes.get("dishes") or dishes.get("items")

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

        dish_id = item.get("id") or item.get("dish_id")
        dish_name = item.get("name") or item.get("dish_name")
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

        spice_level = item.get("spice_level")

        if (
            isinstance(spice_level, bool)
            or not isinstance(spice_level, int)
            or not 0 <= spice_level <= 5
        ):
            spice_level = None

        veg_type = item.get("veg_type")

        if not isinstance(veg_type, str):
            veg_type = None

        jain_friendly = item.get("jain_friendly")

        if not isinstance(jain_friendly, bool):
            jain_friendly = None

        safe_dishes.append({
            "id": dish_id.strip().upper(),
            "name": dish_name.strip(),
            "price": price,
            "spice_level": spice_level,
            "veg_type": veg_type,
            "jain_friendly": jain_friendly,
        })

    if not safe_dishes:
        return None

    return {
        "restaurant_id": restaurant_id.strip().upper(),
        "restaurant_name": restaurant_name.strip(),
        "dishes": safe_dishes,
    }


def _latest_history_json(
    history: list,
    marker: str,
) -> dict | None:
    """Return the most recent valid JSON object following a history marker."""
    for entry in reversed(history):
        if not isinstance(entry, Mapping):
            continue

        if entry.get("role") != "assistant":
            continue

        content = entry.get("content")

        if not isinstance(content, str):
            continue

        marker_position = content.rfind(marker)

        if marker_position < 0:
            continue

        raw_json = content[
            marker_position + len(marker):
        ].strip()

        try:
            value = json.loads(raw_json)
        except (json.JSONDecodeError, TypeError):
            continue

        if isinstance(value, dict):
            return value

    return None


def _get_pending_substitution_context(
    history: list,
) -> dict | None:
    """Read the latest pending substitution, respecting cleared markers."""
    context = _latest_history_json(
        history,
        "Pending substitution context:",
    )

    if not isinstance(context, dict):
        return None

    if context.get("status") != "pending":
        return None

    return context

def _get_pending_cancellation_context(
    history: list,
    authenticated_user_id: int,
    session_id: str,
) -> dict | None:
    """Return a valid pending cancellation belonging to this user and session."""
    context = _latest_history_json(
        history,
        "Pending cancellation context:",
    )

    if not isinstance(context, dict) or context.get("status") != "pending":
        return None

    if (
        context.get("user_id") != authenticated_user_id
        or context.get("session_id") != session_id
    ):
        return None

    expires_at = context.get("expires_at")
    if not isinstance(expires_at, str):
        return None

    try:
        expiry = datetime.fromisoformat(expires_at)
    except ValueError:
        return None

    if expiry <= datetime.utcnow():
        return None

    return context


_CANCEL_YES_PATTERN = re.compile(
    r"(?i)^\s*(?:yes|yes please|yeah|yep|confirm|"
    r"confirm cancellation|cancel it|go ahead|proceed)\s*[.!]?\s*$"
)

_CANCEL_NO_PATTERN = re.compile(
    r"(?i)^\s*(?:no|no thanks|don't cancel|do not cancel|"
    r"keep it|stop|leave it)\s*[.!]?\s*$"
)


def _match_pending_cancellation_order(
    message: str,
    candidate_ids: list,
) -> int | None:
    """Match only an order ID or ordinal present in the saved candidate list."""
    valid_ids = [
        value for value in candidate_ids
        if isinstance(value, int) and not isinstance(value, bool) and value > 0
    ]

    if not valid_ids:
        return None

    text = message.strip().lower()
    numeric = re.fullmatch(r"#?\s*(\d+)\s*[.!]?", text)
    if numeric:
        selected = int(numeric.group(1))
        return selected if selected in valid_ids else None

    ordinal_map = {
        "first": 0, "1st": 0, "one": 0,
        "second": 1, "2nd": 1, "two": 1,
        "third": 2, "3rd": 2, "three": 2,
        "fourth": 3, "4th": 3, "four": 3,
        "fifth": 4, "5th": 4, "five": 4,
    }
    match = re.fullmatch(
        r"(?:the\s+)?(first|1st|one|second|2nd|two|third|3rd|three|"
        r"fourth|4th|four|fifth|5th|five)(?:\s+one)?\s*[.!]?",
        text,
    )
    if match:
        index = ordinal_map[match.group(1)]
        return valid_ids[index] if index < len(valid_ids) else None

    return None

def _get_latest_search_filters(
    history: list,
    restaurant_id: str,
) -> dict | None:
    """Get filters from the latest restaurant search if it contains this restaurant."""
    for entry in reversed(history):
        if not isinstance(entry, Mapping):
            continue

        if entry.get("role") != "assistant":
            continue

        content = entry.get("content")
        if not isinstance(content, str):
            continue

        marker = "Restaurant search filters:"
        marker_position = content.rfind(marker)

        if marker_position < 0:
            continue

        raw_json = content[
            marker_position + len(marker):
        ].strip()

        try:
            context = json.loads(raw_json)
        except (json.JSONDecodeError, TypeError):
            continue

        if not isinstance(context, dict):
            continue

        restaurant_ids = context.get("restaurant_ids")
        if not isinstance(restaurant_ids, list):
            return None

        if restaurant_id not in restaurant_ids:
            return None

        return {
            "max_dish_price": context.get("max_dish_price"),
            "min_spice_level": context.get("min_spice_level"),
            "dish_name": context.get("dish_name"),
        }

    return None

def _get_latest_menu_context(
    history: list,
    restaurant_id: str,
) -> dict | None:
    """Find the latest verified menu context for a restaurant."""
    for entry in reversed(history):
        if not isinstance(entry, Mapping):
            continue

        if entry.get("role") != "assistant":
            continue

        content = entry.get("content")

        if not isinstance(content, str):
            continue

        marker = "Restaurant menu context:"
        marker_position = content.rfind(marker)

        if marker_position < 0:
            continue

        raw_json = content[
            marker_position + len(marker):
        ].strip()

        try:
            menu_context = json.loads(raw_json)
        except (json.JSONDecodeError, TypeError):
            continue

        if not isinstance(menu_context, dict):
            continue

        if menu_context.get("restaurant_id") == restaurant_id:
            return menu_context

    return None

def _get_menu_context_for_dish(
    history: list,
    dish_id: str,
) -> dict | None:
    """Find the latest verified menu containing an exact dish ID."""
    if not isinstance(dish_id, str):
        return None

    for entry in reversed(history):
        if not isinstance(entry, Mapping):
            continue

        if entry.get("role") != "assistant":
            continue

        content = entry.get("content")

        if not isinstance(content, str):
            continue

        marker = "Restaurant menu context:"
        marker_position = content.rfind(marker)

        if marker_position < 0:
            continue

        raw_json = content[
            marker_position + len(marker):
        ].strip()

        try:
            menu_context = json.loads(raw_json)
        except (json.JSONDecodeError, TypeError):
            continue

        if not isinstance(menu_context, dict):
            continue

        dishes = menu_context.get("dishes")

        if not isinstance(dishes, list):
            continue

        if any(
            isinstance(dish, Mapping)
            and dish.get("id") == dish_id
            for dish in dishes
        ):
            return menu_context

    return None


def _match_substitution_choice(
    message: str,
    candidates: list,
) -> dict | None:
    """Match an explicit option number, ordinal, or exact candidate name."""
    if not isinstance(message, str) or not isinstance(candidates, list):
        return None

    cleaned = message.strip()

    if not cleaned:
        return None

    ordinal_map = {
        "first": 1,
        "1st": 1,
        "second": 2,
        "2nd": 2,
        "third": 3,
        "3rd": 3,
        "fourth": 4,
        "4th": 4,
        "fifth": 5,
        "5th": 5,
    }

    normalized = cleaned.casefold()

    normalized = re.sub(r"[.!?]+$", "", normalized).strip()

    if normalized in ordinal_map:
        index = ordinal_map[normalized] - 1
        if index < len(candidates):
            candidate = candidates[index]
            return candidate if isinstance(candidate, dict) else None

    number_match = re.fullmatch(
        r"(?i)(?:option\s*)?(\d+)(?:\s+please)?[.!]?",
        cleaned,
    )

    if number_match:
        index = int(number_match.group(1)) - 1

        if 0 <= index < len(candidates):
            candidate = candidates[index]
            return candidate if isinstance(candidate, dict) else None

    normalized_message = re.sub(
        r"\s+",
        " ",
        cleaned,
    ).casefold()

    matches = [
        candidate
        for candidate in candidates
        if isinstance(candidate, dict)
        and isinstance(candidate.get("name"), str)
        and re.sub(
            r"\s+",
            " ",
            candidate["name"],
        ).casefold() == normalized_message
    ]

    return matches[0] if len(matches) == 1 else None


def _extract_safe_cart_items(
    cart_result: Any,
) -> list[dict]:
    """Extract validated cart items without inventing dish identifiers."""
    if not isinstance(cart_result, Mapping):
        return []

    result = cart_result.get("result", cart_result)

    if not isinstance(result, Mapping):
        return []

    items = result.get("items")

    if not isinstance(items, list):
        return []

    safe_items = []

    for item in items:
        if not isinstance(item, Mapping):
            continue

        dish_id = item.get("dish_id") or item.get("id")
        dish_name = item.get("dish_name") or item.get("name")
        quantity = item.get("quantity")

        if (
            not isinstance(dish_id, str)
            or not re.fullmatch(r"D\d+", dish_id.strip(), re.IGNORECASE)
            or not isinstance(dish_name, str)
            or not dish_name.strip()
            or isinstance(quantity, bool)
            or not isinstance(quantity, int)
            or quantity < 1
        ):
            continue

        restaurant_id = item.get("restaurant_id")

        if (
            not isinstance(restaurant_id, str)
            or not re.fullmatch(
                r"R\d+",
                restaurant_id.strip(),
                re.IGNORECASE,
            )
        ):
            restaurant_id = None
        else:
            restaurant_id = restaurant_id.strip().upper()

        restaurant_name = item.get("restaurant_name")

        if not isinstance(restaurant_name, str):
            restaurant_name = None

        safe_items.append({
            "dish_id": dish_id.strip().upper(),
            "name": dish_name.strip(),
            "quantity": quantity,
            "restaurant_id": restaurant_id,
            "restaurant_name": restaurant_name,
        })

    return safe_items

def _get_substitution_direction(message: str) -> str | None:
    text = message.lower()

    if re.search(
        r"\b(less spicy|milder|mild|not so spicy|less hot)\b",
        text,
    ):
        return "less"

    if re.search(
        r"\b(more spicy|spicier|hotter)\b",
        text,
    ):
        return "more"

    return None


def _build_substitution_candidates(
    menu_context: Mapping[str, Any],
    original_dish_id: str,
    direction: str,
) -> list[dict]:
    dishes = menu_context.get("dishes", [])

    if not isinstance(dishes, list) or direction not in {"less", "more"}:
        return []

    original = next(
        (
            dish for dish in dishes
            if isinstance(dish, Mapping)
            and isinstance(dish.get("id"), str)
            and dish.get("id").upper() == original_dish_id.upper()
        ),
        None,
    )

    if not isinstance(original, Mapping):
        return []

    original_spice = original.get("spice_level")
    original_name = original.get("name")

    if (
        not isinstance(original_spice, int)
        or isinstance(original_spice, bool)
        or not 0 <= original_spice <= 5
        or not isinstance(original_name, str)
        or not original_name.strip()
    ):
        return []

    generic_words = {
        "large", "medium", "small", "regular",
        "half", "full", "special", "style",
        "dish", "with", "and", "the",
        "butter", "masala", "curry", "gravy",
    }

    def core_tokens(name: str) -> set[str]:
        return {
            token
            for token in re.findall(r"[a-z]+", name.lower())
            if len(token) > 2 and token not in generic_words
        }

    original_tokens = core_tokens(original_name)

    if not original_tokens:
        return []

    candidates = []
    seen_ids = set()
    seen_names = set()

    for dish in dishes:
        if not isinstance(dish, Mapping):
            continue

        dish_id = dish.get("id")
        name = dish.get("name")
        spice = dish.get("spice_level")

        if (
            not isinstance(dish_id, str)
            or not re.fullmatch(r"D\d+", dish_id.strip(), re.IGNORECASE)
            or dish_id.strip().upper() == original_dish_id.upper()
            or not isinstance(name, str)
            or not name.strip()
            or not isinstance(spice, int)
            or isinstance(spice, bool)
            or not 0 <= spice <= 5
        ):
            continue

        normalized_id = dish_id.strip().upper()
        normalized_name = " ".join(name.lower().split())

        if normalized_id in seen_ids or normalized_name in seen_names:
            continue

        candidate_tokens = core_tokens(name)

        # Require a meaningful ingredient/category match.
        if not original_tokens.intersection(candidate_tokens):
            continue

        matches = (
            spice < original_spice
            if direction == "less"
            else spice > original_spice
        )

        if not matches:
            continue

        seen_ids.add(normalized_id)
        seen_names.add(normalized_name)

        candidates.append({
            "id": normalized_id,
            "name": name.strip(),
            "price": dish.get("price"),
            "spice_level": spice,
        })

    return candidates[:5]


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
        if action == AgentAction.GET_MENU:
            history = await self.session_store.get_history(
                session_id,
                authenticated_user_id,
                limit=20,
            )

            restaurant_id = arguments.get("restaurant_id")

            if isinstance(restaurant_id, str) and restaurant_id:
                search_filters = _get_latest_search_filters(
                    history,
                    restaurant_id,
                )

                if search_filters is not None:
                    arguments = dict(arguments)

                    if search_filters.get("max_dish_price") is not None:
                        arguments["max_price"] = search_filters[
                            "max_dish_price"
                        ]

                    if search_filters.get("min_spice_level") is not None:
                        arguments["min_spice_level"] = search_filters[
                            "min_spice_level"
                        ]
                    if search_filters.get("dish_name") is not None:
                        arguments["dish_name"] = search_filters["dish_name"]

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
    
    async def _run_substitution_action(
        self,
        action: AgentAction,
        arguments: dict,
        jwt_token: str,
        authenticated_user_id: int,
        policy: ActionPolicy,
        on_tool_event=None,
    ) -> dict:
        intent = AgentIntent(
            action=action,
            response="Processing a verified cart substitution.",
            tool_arguments=arguments,
        )

        kwargs = {"policy": policy}

        if on_tool_event is not None:
            kwargs["on_tool_event"] = on_tool_event

        try:
            result = await self.action_executor(
                intent,
                jwt_token,
                authenticated_user_id,
                **kwargs,
            )

            if not isinstance(result, Mapping):
                return {
                    "success": False,
                    "error": "Invalid tool response.",
                }

            return result

        except Exception:
            return {
                "success": False,
                "error": "The substitution action could not be completed safely.",
            }

    
    async def _start_substitution(
        self,
        authenticated_user_id: int,
        jwt_token: str,
        session_id: str,
        current_message: str,
        history: list,
        policy: ActionPolicy,
        on_tool_event=None,
    ) -> dict:
        direction = _get_substitution_direction(current_message)

        if direction is None:
            return await self._finish(
                session_id=session_id,
                authenticated_user_id=authenticated_user_id,
                current_message=current_message,
                response=(
                    "Would you like a less spicy or a more spicy "
                    "replacement?"
                ),
                action=AgentAction.ASK_QUESTION,
                waiting_for_clarification=True,
            )

        cart_response = await self._run_substitution_action(
            AgentAction.VIEW_CART,
            {},
            jwt_token,
            authenticated_user_id,
            policy,
            on_tool_event,
        )

        if (
            not isinstance(cart_response, Mapping)
            or not cart_response.get("success")
        ):
            return await self._finish(
                session_id=session_id,
                authenticated_user_id=authenticated_user_id,
                current_message=current_message,
                response="I couldn't safely retrieve your cart.",
                action=AgentAction.ASK_QUESTION,
                success=False,
                error="Cart retrieval failed.",
                waiting_for_clarification=True,
            )

        cart_data = cart_response.get("result")

        safe_items = _extract_safe_cart_items(cart_data)

        if not safe_items:
            return await self._finish(
                session_id=session_id,
                authenticated_user_id=authenticated_user_id,
                current_message=current_message,
                response="Your cart has no items to substitute.",
                action=AgentAction.ASK_QUESTION,
                waiting_for_clarification=True,
            )

        # Resolve the target against the authenticated user's live cart.
        matches = []

        for item in safe_items:
            name = item["name"].lower()

            if name in current_message.lower():
                matches.append(item)

        if len(matches) == 1:
            original = matches[0]

        elif len(matches) > 1:
            return await self._finish(
                session_id=session_id,
                authenticated_user_id=authenticated_user_id,
                current_message=current_message,
                response=(
                    "More than one cart item matches that name. "
                    "Please specify the exact dish you want to replace."
                ),
                action=AgentAction.ASK_QUESTION,
                waiting_for_clarification=True,
            )

        elif len(safe_items) == 1 and re.search(
            r"(?i)\b(that|this|it|the item|the dish)\b",
            current_message,
        ):
            original = safe_items[0]

        

        else:
            return await self._finish(
                session_id=session_id,
                authenticated_user_id=authenticated_user_id,
                current_message=current_message,
                response=(
                    "I couldn't match that dish to your cart. "
                    "Please give me the exact name of the cart item "
                    "you want to replace."
                ),
                action=AgentAction.ASK_QUESTION,
                waiting_for_clarification=True,
            )

        dish_id = original["dish_id"]

        menu_context = _get_menu_context_for_dish(
            history,
            dish_id,
        )

        if menu_context is None:
            restaurant_id = original.get("restaurant_id")

            if not isinstance(restaurant_id, str):
                return await self._finish(
                    session_id=session_id,
                    authenticated_user_id=authenticated_user_id,
                    current_message=current_message,
                    response=(
                        "I can't verify which restaurant menu this "
                        "cart item belongs to. Please open that "
                        "restaurant's menu first."
                    ),
                    action=AgentAction.ASK_QUESTION,
                    waiting_for_clarification=True,
                )

            menu_response = await self._run_substitution_action(
                AgentAction.GET_MENU,
                {"restaurant_id": restaurant_id},
                jwt_token,
                authenticated_user_id,
                policy,
                on_tool_event,
            )

            if (
                not isinstance(menu_response, Mapping)
                or not menu_response.get("success")
            ):
                return await self._finish(
                    session_id=session_id,
                    authenticated_user_id=authenticated_user_id,
                    current_message=current_message,
                    response=(
                        "I couldn't verify the restaurant menu. "
                        "Nothing in your cart was changed."
                    ),
                    action=AgentAction.ASK_QUESTION,
                    success=False,
                    error="Menu verification failed.",
                    waiting_for_clarification=True,
                )

            menu_context = _extract_menu_context(
                menu_response.get("result")
            )

        if not isinstance(menu_context, Mapping):
            return await self._finish(
                session_id=session_id,
                authenticated_user_id=authenticated_user_id,
                current_message=current_message,
                response=(
                    "I couldn't verify the original dish in its "
                    "restaurant menu. Your cart is unchanged."
                ),
                action=AgentAction.ASK_QUESTION,
                success=False,
                error="Verified menu context unavailable.",
                waiting_for_clarification=True,
            )
        cart_restaurant_id = original.get("restaurant_id")
        menu_restaurant_id = menu_context.get("restaurant_id")

        if (
            isinstance(cart_restaurant_id, str)
            and (
                not isinstance(menu_restaurant_id, str)
                or cart_restaurant_id.upper() != menu_restaurant_id.upper()
            )
        ):
            return await self._finish(
                session_id=session_id,
                authenticated_user_id=authenticated_user_id,
                current_message=current_message,
                response=(
                    "I couldn't verify that the menu belongs to the "
                    "restaurant for this cart item. Your cart is unchanged."
                ),
                action=AgentAction.ASK_QUESTION,
                success=False,
                error="Cart and menu restaurant identity mismatch.",
                waiting_for_clarification=True,
            )

        candidates = _build_substitution_candidates(
            menu_context,
            dish_id,
            direction,
        )

        if not candidates:
            description = (
                "less spicy"
                if direction == "less"
                else "more spicy"
            )

            return await self._finish(
                session_id=session_id,
                authenticated_user_id=authenticated_user_id,
                current_message=current_message,
                response=(
                    f"I couldn't find a verified {description} "
                    "alternative in this restaurant's menu. "
                    "Your cart is unchanged."
                ),
                action=AgentAction.ASK_QUESTION,
                waiting_for_clarification=True,
            )

        pending = {
            "status": "pending",
            "old_dish_id": dish_id,
            "old_dish_name": original["name"],
            "quantity": original["quantity"],
            "restaurant_id": menu_context.get("restaurant_id"),
            "restaurant_name": menu_context.get("restaurant_name"),
            "direction": direction,
            "candidates": candidates,
        }

        description = (
            "less spicy"
            if direction == "less"
            else "more spicy"
        )

        lines = [
            f"Here are verified {description} alternatives "
            f"for **{original['name']}**:"
        ]

        for index, candidate in enumerate(candidates, start=1):
            lines.append(
                f"{index}. {candidate['name']} "
                f"(spice level {candidate['spice_level']}/5)"
            )

        lines.append(
            "Reply with the option number or exact dish name. "
            "Your cart has not been changed."
        )

        return await self._finish(
            session_id=session_id,
            authenticated_user_id=authenticated_user_id,
            current_message=current_message,
            response="\n".join(lines),
            action=AgentAction.ASK_QUESTION,
            waiting_for_clarification=True,
            history_context=(
                "Pending substitution context: "
                + json.dumps(
                    pending,
                    ensure_ascii=False,
                    separators=(",", ":"),
                )
            ),
        )
    
    async def _complete_substitution(
        self,
        authenticated_user_id: int,
        jwt_token: str,
        session_id: str,
        current_message: str,
        pending: dict,
        policy: ActionPolicy,
        on_tool_event=None,
    ) -> dict:
        old_id = pending.get("old_dish_id")
        restaurant_id = pending.get("restaurant_id")
        direction = pending.get("direction")
        quantity = pending.get("quantity")
        candidates = pending.get("candidates")

        if (
            not isinstance(old_id, str)
            or not re.fullmatch(r"D\d+", old_id, re.IGNORECASE)
            or not isinstance(restaurant_id, str)
            or not re.fullmatch(r"R\d+", restaurant_id, re.IGNORECASE)
            or direction not in {"less", "more"}
            or not isinstance(quantity, int)
            or isinstance(quantity, bool)
            or not 1 <= quantity <= 20
            or not isinstance(candidates, list)
        ):
            return await self._finish(
                session_id=session_id,
                authenticated_user_id=authenticated_user_id,
                current_message=current_message,
                response="The substitution request is no longer valid. Please start again.",
                action=AgentAction.ASK_QUESTION,
                success=False,
                error="Invalid pending substitution context.",
                waiting_for_clarification=True,
                history_context=(
                    "Pending substitution context: "
                    '{"status":"cleared"}'
                ),
            )

        selected = _match_substitution_choice(
            current_message,
            candidates,
        )

        if selected is None:
            return await self._finish(
                session_id=session_id,
                authenticated_user_id=authenticated_user_id,
                current_message=current_message,
                response=(
                    "Please choose one of the listed substitution "
                    "options by its number or exact dish name."
                ),
                action=AgentAction.ASK_QUESTION,
                waiting_for_clarification=True,
            )

        new_id = selected.get("id")

        if (
            not isinstance(new_id, str)
            or not re.fullmatch(r"D\d+", new_id, re.IGNORECASE)
            or new_id.upper() == old_id.upper()
        ):
            return await self._finish(
                session_id=session_id,
                authenticated_user_id=authenticated_user_id,
                current_message=current_message,
                response="That substitution option is invalid. Please choose another.",
                action=AgentAction.ASK_QUESTION,
                success=False,
                error="Invalid selected dish.",
                waiting_for_clarification=True,
            )

        # Re-read the live cart before any mutation.
        cart_response = await self._run_substitution_action(
            AgentAction.VIEW_CART,
            {},
            jwt_token,
            authenticated_user_id,
            policy,
            on_tool_event,
        )

        if (
            not isinstance(cart_response, Mapping)
            or not cart_response.get("success")
        ):
            return await self._finish(
                session_id=session_id,
                authenticated_user_id=authenticated_user_id,
                current_message=current_message,
                response="I couldn't verify your current cart. Nothing was changed.",
                action=AgentAction.ASK_QUESTION,
                success=False,
                error="Cart verification failed.",
                waiting_for_clarification=True,
            )

        live_items = _extract_safe_cart_items(
            cart_response.get("result")
        )

        original_items = [
            item for item in live_items
            if item["dish_id"].upper() == old_id.upper()
        ]

        if (
            len(original_items) != 1
            or original_items[0]["quantity"] != quantity
            or (
                original_items[0]["restaurant_id"] is not None
                and original_items[0]["restaurant_id"].upper()
                    != restaurant_id.upper()
            )
        ):
            return await self._finish(
                session_id=session_id,
                authenticated_user_id=authenticated_user_id,
                current_message=current_message,
                response=(
                    "Your original cart item has changed since the "
                    "substitution options were shown. Please check "
                    "your cart and start the substitution again."
                ),
                action=AgentAction.ASK_QUESTION,
                waiting_for_clarification=True,
                history_context=(
                    "Pending substitution context: "
                    '{"status":"cleared"}'
                ),
            )

        if any(
            item["dish_id"].upper() == new_id.upper()
            for item in live_items
        ):
            return await self._finish(
                session_id=session_id,
                authenticated_user_id=authenticated_user_id,
                current_message=current_message,
                response=(
                    "That replacement is already in your cart. "
                    "Please choose another option so I can avoid "
                    "changing its existing quantity."
                ),
                action=AgentAction.ASK_QUESTION,
                waiting_for_clarification=True,
            )

        # Re-fetch the menu and validate the chosen dish against it.
        menu_response = await self._run_substitution_action(
            AgentAction.GET_MENU,
            {"restaurant_id": restaurant_id},
            jwt_token,
            authenticated_user_id,
            policy,
            on_tool_event,
        )

        if (
            not isinstance(menu_response, Mapping)
            or not menu_response.get("success")
        ):
            return await self._finish(
                session_id=session_id,
                authenticated_user_id=authenticated_user_id,
                current_message=current_message,
                response="I couldn't re-verify the menu. Your cart is unchanged.",
                action=AgentAction.ASK_QUESTION,
                success=False,
                error="Fresh menu retrieval failed.",
                waiting_for_clarification=True,
            )

        fresh_menu = _extract_menu_context(
            menu_response.get("result")
        )

        if not isinstance(fresh_menu, Mapping):
            return await self._finish(
                session_id=session_id,
                authenticated_user_id=authenticated_user_id,
                current_message=current_message,
                response="I couldn't validate the replacement against the current menu. Your cart is unchanged.",
                action=AgentAction.ASK_QUESTION,
                success=False,
                error="Fresh menu context invalid.",
                waiting_for_clarification=True,
            )

        fresh_restaurant_id = fresh_menu.get("restaurant_id")

        if (
            not isinstance(fresh_restaurant_id, str)
            or fresh_restaurant_id.upper() != restaurant_id.upper()
        ):
            return await self._finish(
                session_id=session_id,
                authenticated_user_id=authenticated_user_id,
                current_message=current_message,
                response=(
                    "The restaurant menu identity could not be verified. "
                    "Your cart is unchanged. Please start the substitution again."
                ),
                action=AgentAction.ASK_QUESTION,
                success=False,
                error="Fresh menu restaurant identity mismatch.",
                waiting_for_clarification=True,
                history_context=(
                    "Pending substitution context: "
                    '{"status":"cleared"}'
                ),
            )

        fresh_dishes = fresh_menu.get("dishes", [])

        if not isinstance(fresh_dishes, list):
            fresh_dishes = []

        original_dish = next(
            (
                dish for dish in fresh_dishes
                if isinstance(dish, Mapping)
                and dish.get("id", "").upper() == old_id.upper()
            ),
            None,
        )

        replacement_dish = next(
            (
                dish for dish in fresh_dishes
                if isinstance(dish, Mapping)
                and dish.get("id", "").upper() == new_id.upper()
            ),
            None,
        )

        if (
            not isinstance(original_dish, Mapping)
            or not isinstance(replacement_dish, Mapping)
            or not isinstance(original_dish.get("spice_level"), int)
            or not isinstance(replacement_dish.get("spice_level"), int)
        ):
            return await self._finish(
                session_id=session_id,
                authenticated_user_id=authenticated_user_id,
                current_message=current_message,
                response="The selected dish is no longer verifiable in the current menu. Your cart is unchanged.",
                action=AgentAction.ASK_QUESTION,
                success=False,
                error="Selected dish missing from fresh menu.",
                waiting_for_clarification=True,
                history_context=(
                    "Pending substitution context: "
                    '{"status":"cleared"}'
                ),
            )

        old_spice = original_dish["spice_level"]
        new_spice = replacement_dish["spice_level"]

        correct_direction = (
            new_spice < old_spice
            if direction == "less"
            else new_spice > old_spice
        )

        if not correct_direction:
            return await self._finish(
                session_id=session_id,
                authenticated_user_id=authenticated_user_id,
                current_message=current_message,
                response="The selected dish no longer meets your spice preference. Your cart is unchanged.",
                action=AgentAction.ASK_QUESTION,
                success=False,
                error="Substitution spice validation failed.",
                waiting_for_clarification=True,
                history_context=(
                    "Pending substitution context: "
                    '{"status":"cleared"}'
                ),
            )

        # Add first, then remove the original. If removal fails,
        # attempt to roll back the newly added item.
        add_response = await self._run_substitution_action(
            AgentAction.ADD_TO_CART,
            {
                "dish_id": new_id,
                "quantity": quantity,
            },
            jwt_token,
            authenticated_user_id,
            policy,
            on_tool_event,
        )

        if (
            not isinstance(add_response, Mapping)
            or not add_response.get("success")
        ):
            return await self._finish(
                session_id=session_id,
                authenticated_user_id=authenticated_user_id,
                current_message=current_message,
                response="I couldn't add the replacement. Your original cart item was not removed.",
                action=AgentAction.ASK_QUESTION,
                success=False,
                error="Replacement add failed.",
                waiting_for_clarification=True,
            )
        verify_response = await self._run_substitution_action(
            AgentAction.VIEW_CART,
            {},
            jwt_token,
            authenticated_user_id,
            policy,
            on_tool_event,
        )

        verified_items = _extract_safe_cart_items(
            verify_response.get("result")
        ) if (
            isinstance(verify_response, Mapping)
            and verify_response.get("success")
        ) else []

        replacement_items = [
            item for item in verified_items
            if item["dish_id"].upper() == new_id.upper()
        ]

        if (
            len(replacement_items) != 1
            or replacement_items[0]["quantity"] != quantity
        ):
            return await self._finish(
                session_id=session_id,
                authenticated_user_id=authenticated_user_id,
                current_message=current_message,
                response=(
                    "The replacement could not be verified in your cart. "
                    "Your original item has not been removed. Please check your cart."
                ),
                action=AgentAction.ASK_QUESTION,
                success=False,
                error="Replacement cart verification failed.",
                waiting_for_clarification=True,
                history_context=(
                    "Pending substitution context: "
                    '{"status":"cleared"}'
                ),
            )
        final_cart_response = await self._run_substitution_action(
            AgentAction.VIEW_CART,
            {},
            jwt_token,
            authenticated_user_id,
            policy,
            on_tool_event,
        )

        final_items = _extract_safe_cart_items(
            final_cart_response.get("result")
        ) if (
            isinstance(final_cart_response, Mapping)
            and final_cart_response.get("success")
        ) else []

        final_originals = [
            item for item in final_items
            if item["dish_id"].upper() == old_id.upper()
        ]

        final_replacements = [
            item for item in final_items
            if item["dish_id"].upper() == new_id.upper()
        ]

        if (
            len(final_originals) != 1
            or final_originals[0]["quantity"] != quantity
            or len(final_replacements) != 1
            or final_replacements[0]["quantity"] != quantity
        ):
            return await self._finish(
                session_id=session_id,
                authenticated_user_id=authenticated_user_id,
                current_message=current_message,
                response=(
                    "Your cart changed during substitution. "
                    "I have not removed the original item. "
                    "Please check your cart."
                ),
                action=AgentAction.ASK_QUESTION,
                success=False,
                error="Final cart verification failed.",
                waiting_for_clarification=True,
                history_context=(
                    "Pending substitution context: "
                    '{"status":"cleared"}'
                ),
            )

        remove_response = await self._run_substitution_action(
            AgentAction.REMOVE_FROM_CART,
            {"dish_id": old_id},
            jwt_token,
            authenticated_user_id,
            policy,
            on_tool_event,
        )

        if (
            not isinstance(remove_response, Mapping)
            or not remove_response.get("success")
        ):
            rollback_response = await self._run_substitution_action(
                AgentAction.REMOVE_FROM_CART,
                {"dish_id": new_id},
                jwt_token,
                authenticated_user_id,
                policy,
                on_tool_event,
            )

            if (
                isinstance(rollback_response, Mapping)
                and rollback_response.get("success")
            ):
                message = (
                    "I couldn't remove the original item, so I rolled "
                    "back the replacement. Your original cart item "
                    "should remain unchanged."
                )
            else:
                message = (
                    "The original item could not be removed, and the "
                    "replacement rollback also failed. Please check "
                    "your cart before placing an order."
                )

            return await self._finish(
                session_id=session_id,
                authenticated_user_id=authenticated_user_id,
                current_message=current_message,
                response=message,
                action=AgentAction.ASK_QUESTION,
                success=False,
                error="Substitution removal or rollback failed.",
                waiting_for_clarification=True,
                history_context=(
                    "Pending substitution context: "
                    '{"status":"cleared"}'
                ),
            )

        return await self._finish(
            session_id=session_id,
            authenticated_user_id=authenticated_user_id,
            current_message=current_message,
            response=(
                f"Replaced {original_dish.get('name')} with "
                f"{replacement_dish.get('name')} "
                f"(quantity {quantity})."
            ),
            action=AgentAction.REMOVE_FROM_CART,
            tool_result=remove_response.get("result"),
            tool_name=remove_response.get("tool_name"),
            history_context=(
                "Pending substitution context: "
                '{"status":"cleared"}'
            ),
        )


    async def _track_cancellation_order(
        self,
        order_id: int,
        jwt_token: str,
        authenticated_user_id: int,
        policy: ActionPolicy,
        on_tool_event=None,
    ) -> dict | None:
        intent = AgentIntent(
            action=AgentAction.TRACK_ORDER,
            response="Verifying the selected order.",
            tool_arguments={"order_id": order_id},
        )
        kwargs = {"policy": policy}
        if on_tool_event is not None:
            kwargs["on_tool_event"] = on_tool_event

        result = await self.action_executor(
            intent,
            jwt_token,
            authenticated_user_id,
            **kwargs,
        )
        if not isinstance(result, Mapping) or not result.get("success"):
            return None

        payload = result.get("result")
        if not isinstance(payload, Mapping):
            return None
        if payload.get("order_id") != order_id:
            return None
        return dict(payload)

    def _create_cancellation_confirmation(
        self,
        authenticated_user_id: int,
        order_id: int,
        expected_status: str,
    ) -> str:
        confirmation_id = uuid4().hex
        db = SessionLocal()
        try:
            confirmation = CancellationConfirmation(
                id=confirmation_id,
                user_id=authenticated_user_id,
                order_id=order_id,
                expected_status=expected_status,
                expires_at=datetime.utcnow() + timedelta(minutes=5),
                used_at=None,
            )
            db.add(confirmation)
            db.commit()
            return confirmation_id
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()
    async def process_message(
        self,
        authenticated_user_id: int,
        jwt_token: str,
        session_id: str | None,
        current_message: str,
        profile_context: Mapping[str, Any] | None = None,
        action_policy: ActionPolicy | None = None,
        on_tool_event: Callable[[dict], Awaitable[None]] | None = None,
        on_llm_usage: Callable[[dict[str, int]], None] | None = None,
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

        pending_cancellation = _get_pending_cancellation_context(
            history,
            authenticated_user_id,
            session_id,
        )

        if pending_cancellation is not None:
            candidate_ids = pending_cancellation.get("candidate_order_ids", [])
            selected_order_id = pending_cancellation.get("selected_order_id")

            if _CANCEL_NO_PATTERN.fullmatch(current_message.strip()):
                return await self._finish(
                    session_id=session_id,
                    authenticated_user_id=authenticated_user_id,
                    current_message=current_message,
                    response="Okay. Your order has not been cancelled.",
                    action=AgentAction.ASK_QUESTION,
                    waiting_for_clarification=False,
                    history_context=(
                        "Pending cancellation context: "
                        '{"status":"cleared"}'
                    ),
                )

            if selected_order_id is None:
                selected_order_id = _match_pending_cancellation_order(
                    current_message,
                    candidate_ids if isinstance(candidate_ids, list) else [],
                )

                if selected_order_id is None:
                    return await self._finish(
                        session_id=session_id,
                        authenticated_user_id=authenticated_user_id,
                        current_message=current_message,
                        response=(
                            "Please select one of the listed order IDs "
                            "or reply with its position, such as first or second."
                        ),
                        action=AgentAction.ASK_QUESTION,
                        waiting_for_clarification=True,
                    )

                order_data = await self._track_cancellation_order(
                    selected_order_id,
                    jwt_token,
                    authenticated_user_id,
                    policy,
                    on_tool_event,
                )

                if (
                    not isinstance(order_data, Mapping)
                    or order_data.get("can_cancel") is not True
                    or not isinstance(order_data.get("status"), str)
                ):
                    return await self._finish(
                        session_id=session_id,
                        authenticated_user_id=authenticated_user_id,
                        current_message=current_message,
                        response=(
                            "That order is no longer eligible for cancellation. "
                            "Please start again to view your current cancellable orders."
                        ),
                        action=AgentAction.ASK_QUESTION,
                        waiting_for_clarification=True,
                        history_context=(
                            "Pending cancellation context: "
                            '{"status":"cleared"}'
                        ),
                    )

                selected_context = {
                    "status": "pending",
                    "user_id": authenticated_user_id,
                    "session_id": session_id,
                    "candidate_order_ids": candidate_ids,
                    "selected_order_id": selected_order_id,
                    "expected_status": order_data["status"],
                    "expires_at": (
                        datetime.utcnow() + timedelta(minutes=10)
                    ).isoformat(),
                }
                restaurant = order_data.get("restaurant_name")
                total = order_data.get("total_amount")
                response = (
                    f"Order #{selected_order_id}"
                    + (f" from {restaurant}" if isinstance(restaurant, str) else "")
                    + f" is currently {order_data['status']}."
                    + (
                        f" The total is ₹{total}."
                        if isinstance(total, (int, float))
                        and not isinstance(total, bool)
                        else ""
                    )
                    + " Do you want me to cancel this order? "
                    "Please reply yes or no."
                )

                return await self._finish(
                    session_id=session_id,
                    authenticated_user_id=authenticated_user_id,
                    current_message=current_message,
                    response=response,
                    action=AgentAction.ASK_QUESTION,
                    waiting_for_clarification=True,
                    history_context=(
                        "Pending cancellation context: "
                        + json.dumps(selected_context, ensure_ascii=False)
                    ),
                )

            if not _CANCEL_YES_PATTERN.fullmatch(current_message.strip()):
                return await self._finish(
                    session_id=session_id,
                    authenticated_user_id=authenticated_user_id,
                    current_message=current_message,
                    response=(
                        "I haven't cancelled anything. "
                        "Please reply yes to confirm cancellation, "
                        "or no to keep the order."
                    ),
                    action=AgentAction.ASK_QUESTION,
                    waiting_for_clarification=True,
                )

            if (
                not isinstance(candidate_ids, list)
                or selected_order_id not in candidate_ids
                or not isinstance(selected_order_id, int)
                or isinstance(selected_order_id, bool)
            ):
                return await self._finish(
                    session_id=session_id,
                    authenticated_user_id=authenticated_user_id,
                    current_message=current_message,
                    response="The cancellation selection is invalid. Please start again.",
                    action=AgentAction.ASK_QUESTION,
                    waiting_for_clarification=False,
                    history_context=(
                        "Pending cancellation context: "
                        '{"status":"cleared"}'
                    ),
                )

            expected_status = pending_cancellation.get("expected_status")

            order_data = await self._track_cancellation_order(
                selected_order_id,
                jwt_token,
                authenticated_user_id,
                policy,
                on_tool_event,
            )

            if (
                not isinstance(order_data, Mapping)
                or order_data.get("can_cancel") is not True
                or order_data.get("status") != expected_status
                or order_data.get("order_id") != selected_order_id
            ):
                return await self._finish(
                    session_id=session_id,
                    authenticated_user_id=authenticated_user_id,
                    current_message=current_message,
                    response=(
                        "The order's status has changed or it is no longer "
                        "eligible for cancellation. Nothing was cancelled. "
                        "Please start again to check its latest status."
                    ),
                    action=AgentAction.ASK_QUESTION,
                    waiting_for_clarification=False,
                    history_context=(
                        "Pending cancellation context: "
                        '{"status":"cleared"}'
                    ),
                )

            confirmation_id = self._create_cancellation_confirmation(
                authenticated_user_id,
                selected_order_id,
                expected_status,
            )

            cancel_intent = AgentIntent(
                action=AgentAction.CANCEL_ORDER,
                response="Processing your confirmed cancellation.",
                tool_arguments={
                    "order_id": selected_order_id,
                    "confirmation_id": confirmation_id,
                },
            )

            cancel_kwargs = {"policy": policy}
            if on_tool_event is not None:
                cancel_kwargs["on_tool_event"] = on_tool_event

            try:
                cancel_result = await self.action_executor(
                    cancel_intent,
                    jwt_token,
                    authenticated_user_id,
                    **cancel_kwargs,
                )
            except Exception:
                cancel_result = {
                    "success": False,
                    "error": "Cancellation could not be completed safely.",
                }

            if (
                not isinstance(cancel_result, Mapping)
                or cancel_result.get("success") is not True
            ):
                return await self._finish(
                    session_id=session_id,
                    authenticated_user_id=authenticated_user_id,
                    current_message=current_message,
                    response=(
                        "I couldn't complete the cancellation. "
                        "Please check the order status before trying again."
                    ),
                    action=AgentAction.ASK_QUESTION,
                    waiting_for_clarification=False,
                    success=False,
                    error="Order cancellation was not completed.",
                    history_context=(
                        "Pending cancellation context: "
                        '{"status":"cleared"}'
                    ),
                )

            cancelled_payload = cancel_result.get("result")
            if not isinstance(cancelled_payload, Mapping):
                cancelled_payload = {}

            if cancelled_payload.get("cancelled") is not True:
                return await self._finish(
                    session_id=session_id,
                    authenticated_user_id=authenticated_user_id,
                    current_message=current_message,
                    response=(
                        "The cancellation was not confirmed by the order "
                        "service. Please check the order status."
                    ),
                    action=AgentAction.ASK_QUESTION,
                    waiting_for_clarification=False,
                    success=False,
                    error="Cancellation result was not confirmed.",
                    history_context=(
                        "Pending cancellation context: "
                        '{"status":"cleared"}'
                    ),
                )

            await self.clear_action_policy(
                authenticated_user_id,
                session_id,
            )

            return await self._finish(
                session_id=session_id,
                authenticated_user_id=authenticated_user_id,
                current_message=current_message,
                response=(
                    f"Order #{selected_order_id} has been cancelled successfully."
                ),
                action=AgentAction.CANCEL_ORDER,
                tool_result=dict(cancelled_payload),
                tool_name=cancel_result.get("tool_name"),
                waiting_for_clarification=False,
                history_context=(
                    "Pending cancellation context: "
                    '{"status":"cleared"}'
                ),
            )
        # ORDER CONFIRMATION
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

        elif _get_pending_substitution_context(history) is not None:
            pending_substitution = _get_pending_substitution_context(
                history
            )

            return await self._complete_substitution(
                authenticated_user_id=authenticated_user_id,
                jwt_token=jwt_token,
                session_id=session_id,
                current_message=current_message,
                pending=pending_substitution,
                policy=policy,
                on_tool_event=on_tool_event,
            )

        elif _is_substitution_request(current_message):
            return await self._start_substitution(
                authenticated_user_id=authenticated_user_id,
                jwt_token=jwt_token,
                session_id=session_id,
                current_message=current_message,
                history=history,
                policy=policy,
                on_tool_event=on_tool_event,
            )

        elif _is_cart_view_request(current_message):
            intent = AgentIntent(
                action=AgentAction.VIEW_CART,
                response="Here is your current cart.",
                tool_arguments={},
            )


        

        elif _extract_explicit_menu_restaurant_id(current_message):
            from .intent_recognizer import (
                _extract_deterministic_menu_intent,
            )

            menu_intent = _extract_deterministic_menu_intent(
                current_message
            )

            if menu_intent is not None:
                intent = menu_intent
            else:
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
                            # Carry forward filters from the latest search for this restaurant.
            restaurant_id = _extract_explicit_menu_restaurant_id(
                current_message
            )

            if restaurant_id and intent.action == AgentAction.GET_MENU:
                search_filters = _get_latest_search_filters(
                    history,
                    restaurant_id,
                )

                if search_filters is not None:
                    menu_arguments = dict(intent.tool_arguments or {})
                    menu_arguments["restaurant_id"] = restaurant_id

                    if search_filters.get("max_dish_price") is not None:
                        menu_arguments["max_price"] = search_filters[
                            "max_dish_price"
                        ]

                    if search_filters.get("min_spice_level") is not None:
                        menu_arguments["min_spice_level"] = search_filters[
                            "min_spice_level"
                        ]
                    if search_filters.get("dish_name") is not None:
                        menu_arguments["dish_name"] = search_filters["dish_name"]

                    intent = intent.model_copy(
                        update={"tool_arguments": menu_arguments}
                    )

        else:
            try:
                cart_edit_request = _is_cart_edit_request(
                    current_message
                )

                recognition_history = list(history)

                if cart_edit_request:
                    cart_intent = AgentIntent(
                        action=AgentAction.VIEW_CART,
                        response="Checking your current cart.",
                        tool_arguments={},
                    )

                    cart_executor_kwargs = {
                        "policy": policy,
                    }

                    if on_tool_event is not None:
                        cart_executor_kwargs["on_tool_event"] = (
                            on_tool_event
                        )

                    cart_response = await self.action_executor(
                        cart_intent,
                        jwt_token,
                        authenticated_user_id,
                        **cart_executor_kwargs,
                    )

                    if (
                        not isinstance(cart_response, Mapping)
                        or not cart_response.get("success")
                    ):
                        intent = AgentIntent(
                            action=AgentAction.ASK_QUESTION,
                            response=(
                                "I couldn't safely retrieve your cart. "
                                "Please try again."
                            ),
                            tool_arguments={},
                            clarification_required=True,
                        )

                    else:
                        cart_data = cart_response.get("result", {})

                        cart_items = (
                            cart_data.get("items", [])
                            if isinstance(cart_data, Mapping)
                            else []
                        )

                        safe_cart_items = []

                        if isinstance(cart_items, list):
                            for item in cart_items:
                                if not isinstance(item, Mapping):
                                    continue

                                dish_id = item.get("dish_id")
                                dish_name = (
                                    item.get("dish_name")
                                    or item.get("name")
                                )
                                quantity = item.get("quantity")

                                if (
                                    isinstance(dish_id, str)
                                    and re.fullmatch(
                                        r"D\d+",
                                        dish_id,
                                        re.IGNORECASE,
                                    )
                                    and isinstance(dish_name, str)
                                    and isinstance(quantity, int)
                                    and not isinstance(quantity, bool)
                                    and quantity > 0
                                ):
                                    safe_cart_items.append({
                                        "dish_id": dish_id.strip().upper(),
                                        "name": dish_name.strip(),
                                        "quantity": quantity,
                                        "restaurant_name": (
                                            item.get("restaurant_name")
                                            if isinstance(
                                                item.get("restaurant_name"),
                                                str,
                                            )
                                            else None
                                        ),
                                    })

                        recognition_history.append({
                            "role": "assistant",
                            "content": (
                                "Trusted current cart context for this "
                                "authenticated user: "
                                + json.dumps(
                                    safe_cart_items,
                                    ensure_ascii=False,
                                )
                                + "\nUse these exact dish IDs for cart "
                                "updates and removals. Match the user's "
                                "dish name or item reference to this "
                                "cart only. If multiple items match, "
                                "ask one clarification question. "
                                "Never invent a dish ID. "
                                "For a substitution request, do not "
                                "remove or add anything yet. First "
                                "identify suitable alternatives from "
                                "the verified menu context and ask the "
                                "user to choose one."
                            ),
                        })

                        intent = await self.intent_recognizer(
                            current_message,
                            recent_history=recognition_history,
                            profile_context=(
                                dict(profile_context)
                                if profile_context
                                else None
                            ),
                            usage_callback=on_llm_usage,
                        )

                else:
                    intent = await self.intent_recognizer(
                        current_message,
                        recent_history=recognition_history,
                        profile_context=(
                            dict(profile_context)
                            if profile_context
                            else None
                        ),
                        usage_callback=on_llm_usage,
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
            executor_kwargs = {
                "policy": policy,
                "explicit_preview_confirmation": (
                    explicit_preview_confirmation
                ),
                "confirm_high_value": confirm_high_value,
            }

            if on_tool_event is not None:
                executor_kwargs["on_tool_event"] = on_tool_event

            executor_result = await self.action_executor(
                intent,
                jwt_token,
                authenticated_user_id,
                **executor_kwargs,
            )

        except Exception:
            executor_result = {
                "success": False,
                "action": intent.action.value,
                "tool_name": None,
                "error": (
                    "The requested action could not be completed safely."
                ),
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
        effective_action = intent.action
        cancellation_history_context = None

        if isinstance(executor_result, Mapping):
            success = bool(executor_result.get("success"))
            tool_name = executor_result.get("tool_name")
            tool_result = executor_result.get("result")
            error = executor_result.get("error")
            executor_action = executor_result.get("action")

            if (
                intent.action == AgentAction.CANCEL_ORDER
                and executor_action == AgentAction.ASK_QUESTION.value
                and isinstance(tool_result, Mapping)
                and tool_result.get("clarification_required") is True
            ):
                effective_action = AgentAction.ASK_QUESTION
                waiting_for_clarification = True
                response = (
                    tool_result.get("response")
                    or tool_result.get("clarification_question")
                    or "Which order would you like to cancel?"
                )
                candidate_ids = tool_result.get("order_ids", [])
                if (
                    isinstance(candidate_ids, list)
                    and candidate_ids
                    and all(
                        isinstance(order_id, int)
                        and not isinstance(order_id, bool)
                        and order_id > 0
                        for order_id in candidate_ids
                    )
                ):
                    cancellation_history_context = (
                        "Pending cancellation context: "
                        + json.dumps({
                            "status": "pending",
                            "user_id": authenticated_user_id,
                            "session_id": session_id,
                            "candidate_order_ids": candidate_ids,
                            "selected_order_id": None,
                            "expires_at": (
                                datetime.utcnow() + timedelta(minutes=10)
                            ).isoformat(),
                        }, ensure_ascii=False, separators=(",", ":"))
                    )
            else:
                response = (
                    intent.response
                    if success
                    else error or "The requested action could not be completed."
                )

        else:
            success = False
            tool_name = None
            tool_result = None
            error = (
                "The requested action could not be completed safely."
            )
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

        elif effective_action == AgentAction.CANCEL_ORDER and success:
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

        intent_arguments = (
            intent.tool_arguments.model_dump(mode="python")
            if hasattr(intent.tool_arguments, "model_dump")
            else dict(intent.tool_arguments)
            if isinstance(intent.tool_arguments, Mapping)
            else {}
        )

        return await self._finish(
            session_id=session_id,
            authenticated_user_id=authenticated_user_id,
            current_message=current_message,
            response=response,
            action=effective_action,
            tool_result=tool_result if success else None,
            tool_name=tool_name,
            waiting_for_clarification=waiting_for_clarification,
            waiting_for_confirmation=waiting_for_confirmation,
            success=success,
            error=error if not success else None,
            history_context=cancellation_history_context,
            search_filters=(
                {
                    key: intent_arguments.get(key)
                    for key in ("max_dish_price", "min_spice_level")
                    if intent_arguments.get(key) is not None
                }
                if intent.action == AgentAction.SEARCH_RESTAURANTS
                else None
            ),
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
        history_context: str | None = None,
        search_filters: dict | None = None,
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

                history_assistant_response = (
    response
    + "\nRestaurant search context: "
    + json.dumps(references, ensure_ascii=False)
)
                search_context = {
    "restaurant_ids": [item["id"] for item in references],
    "max_dish_price": (
        search_filters.get("max_dish_price")
        if isinstance(search_filters, dict)
        else None
    ),
    "min_spice_level": (
        search_filters.get("min_spice_level")
        if isinstance(search_filters, dict)
        else None
    ),
    "dish_name": (
        search_filters.get("dish_name")
        if isinstance(search_filters, dict)
        else None
    ),
}
                history_assistant_response += (
    "\nRestaurant search filters: "
    + json.dumps(search_context, ensure_ascii=False, separators=(",", ":"))
)


        # Preserve the safe, filtered menu context.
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

        # Preserve private workflow context in session history.
        if isinstance(history_context, str) and history_context.strip():
            history_assistant_response += (
                "\n" + history_context.strip()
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
            safe_assistant = (
                "I could not complete the request safely."
            )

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














