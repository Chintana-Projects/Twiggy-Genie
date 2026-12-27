
import re
from collections.abc import Mapping
from typing import Any, Awaitable, Callable
from pydantic import BaseModel, ValidationError

from .guardrails import ActionPolicy, validate_backend_confirmation
from .mcp_client import (
    MCPAuthenticationError,
    MCPConnectionError,
    MCPClientError,
    MCPToolArgumentError,
    MCPToolExecutionError,
    RemoteMCPClient,
)
from .schemas import (
    AddToCartArguments,
    AgentAction,
    AgentIntent,
    CancelOrderArguments,
    EmptyArguments,
    GetMenuArguments,
    PlaceOrderArguments,
    PreviewOrderArguments,
    RemoveFromCartArguments,
    SearchRestaurantsArguments,
    TrackOrderArguments,
    UpdateCartItemArguments,
    ViewCartArguments,
)


ACTION_TO_TOOL = {
    AgentAction.SEARCH_RESTAURANTS: "search_restaurants",
    AgentAction.GET_MENU: "get_menu",
    AgentAction.ADD_TO_CART: "add_to_cart",
    AgentAction.VIEW_CART: "view_cart",
    AgentAction.PREVIEW_ORDER: "preview_order",
    AgentAction.PLACE_ORDER: "place_order",
    AgentAction.TRACK_ORDER: "track_order",
    AgentAction.CANCEL_ORDER: "cancel_order",
    AgentAction.UPDATE_CART_ITEM: "update_cart_item",
    AgentAction.REMOVE_FROM_CART: "remove_from_cart",
}

ARGUMENT_MODELS = {
    AgentAction.SEARCH_RESTAURANTS: SearchRestaurantsArguments,
    AgentAction.GET_MENU: GetMenuArguments,
    AgentAction.ADD_TO_CART: AddToCartArguments,
    AgentAction.VIEW_CART: ViewCartArguments,
    AgentAction.PREVIEW_ORDER: PreviewOrderArguments,
    AgentAction.PLACE_ORDER: PlaceOrderArguments,
    AgentAction.TRACK_ORDER: TrackOrderArguments,
    AgentAction.CANCEL_ORDER: CancelOrderArguments,
    AgentAction.ASK_QUESTION: EmptyArguments,
    AgentAction.UPDATE_CART_ITEM: UpdateCartItemArguments,
    AgentAction.REMOVE_FROM_CART: RemoveFromCartArguments,
}

_CREDENTIAL_TEXT = re.compile(
    r"(?i)(bearer\s+[A-Za-z0-9._~-]+|authorization\s*:|"
    r"(api[_-]?key|jwt|password|secret)\s*[:=]\s*\S+)"
)

_JWT_LIKE_TEXT = re.compile(
    r"\b[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b"
)

_CREDENTIAL_KEYS = {
    "authorization",
    "token",
    "access_token",
    "jwt",
    "api_key",
    "secret",
    "password",
}


def _safe_result(value: Any) -> Any:
    if isinstance(value, Mapping):
        safe = {}

        for key, item in value.items():
            key_text = str(key)

            if key_text.lower() in _CREDENTIAL_KEYS:
                continue

            safe[key_text] = _safe_result(item)

        return safe

    if isinstance(value, list):
        return [_safe_result(item) for item in value]

    if isinstance(value, tuple):
        return [_safe_result(item) for item in value]

    if isinstance(value, str):
        return _JWT_LIKE_TEXT.sub(
            "[REDACTED]",
            _CREDENTIAL_TEXT.sub("[REDACTED]", value),
        )

    return value


def _structured_result(
    success: bool,
    action: AgentAction,
    error: str | None = None,
    result: Any = None,
    tool_name: str | None = None,
) -> dict:
    response = {
        "success": success,
        "action": action.value,
        "tool_name": tool_name,
    }

    if success:
        response["result"] = _safe_result(result)
    else:
        response["error"] = (
            error
            or "The requested action could not be completed safely."
        )

    return response


def _argument_dict(intent: AgentIntent) -> dict:
    arguments = intent.tool_arguments

    if isinstance(arguments, BaseModel):
        return arguments.model_dump(mode="python")

    if isinstance(arguments, Mapping):
        return dict(arguments)

    return {}


def _extract_payload(tool_result: Mapping) -> Mapping:
    structured = tool_result.get("structured_content")

    if isinstance(structured, Mapping):
        return structured

    content = tool_result.get("content")

    if isinstance(content, list) and content:
        first = content[0]

        if isinstance(first, Mapping):
            return first

        if isinstance(first, str):
            return {"message": first}

    return tool_result


def _validate_intent_arguments(intent: AgentIntent) -> dict:
    argument_model = ARGUMENT_MODELS.get(intent.action)

    if argument_model is None:
        raise MCPToolArgumentError("Unsupported agent action")

    arguments = _argument_dict(intent)

    try:
        validated = argument_model.model_validate(arguments)
    except ValidationError as exc:
        raise MCPToolArgumentError("Invalid action arguments") from exc

    return validated.model_dump(mode="python")


async def execute_validated_action(
    intent: AgentIntent,
    jwt_token: str,
    authenticated_user_id: int,
    policy: ActionPolicy | None = None,
    explicit_preview_confirmation: bool = False,
    confirm_high_value: bool = False,
    mcp_client_factory: Callable[..., Any] = RemoteMCPClient,
    on_tool_event: Callable[[dict], Awaitable[None]] | None = None,
) -> dict:
    """
    Validate and execute an agent action through the authenticated MCP client.

    Order placement requires a backend-generated preview confirmation ID
    and explicit user approval. High-value confirmation is independently
    validated by the backend guardrail.

    """
    async def emit_tool_event(
        event_type: str,
        name: str,
        success: bool | None = None,
        error: str | None = None,
    ) -> None:
        if on_tool_event is None:
            return

        event = {
            "type": event_type,
            "tool_name": name,
            "success": success,
        }

        if error:
            event["error"] = error

        try:
            await on_tool_event(event)
        except Exception:
            # Streaming/observability must never interrupt commerce operations.
            pass

    if not isinstance(intent, AgentIntent):
        return _structured_result(
            False,
            AgentAction.ASK_QUESTION,
            "A validated agent intent is required.",
        )

    if (
        isinstance(authenticated_user_id, bool)
        or not isinstance(authenticated_user_id, int)
    ):
        return _structured_result(
            False,
            intent.action,
            "The authenticated user context is invalid.",
        )

    if policy is None:
        policy = ActionPolicy(authenticated_user_id)
    elif policy.authenticated_user_id != authenticated_user_id:
        return _structured_result(
            False,
            intent.action,
            "Authenticated user context does not match the action policy.",
        )

    if intent.action == AgentAction.ASK_QUESTION:
        return _structured_result(
            True,
            intent.action,
            result={
                "clarification_required": True,
                "clarification_question": intent.clarification_question,
                "response": intent.response,
            },
        )

    try:
        arguments = _validate_intent_arguments(intent)
    except MCPToolArgumentError as exc:
        return _structured_result(
            False,
            intent.action,
            str(exc),
        )

    tool_name = ACTION_TO_TOOL.get(intent.action)

    if tool_name is None:
        return _structured_result(
            False,
            intent.action,
            "Unsupported agent action.",
        )

    # PLACE ORDER: require preview ID and explicit approval.
    if intent.action == AgentAction.PLACE_ORDER:

        if not arguments.get("confirmation_id"):
            return _structured_result(
                False,
                intent.action,
                "A valid backend-generated confirmation ID is required.",
                tool_name=tool_name,
            )

        if not explicit_preview_confirmation:
            return _structured_result(
                False,
                intent.action,
                "Explicit confirmation of the order preview is required.",
                tool_name=tool_name,
            )

        captured_placement_result = {"value": None}

        async def mcp_call(
            name: str,
            tool_arguments: Mapping[str, Any],
        ) -> dict:
            await emit_tool_event("tool_start", name)

            try:
                tool_result = await mcp.call_tool(
                    name,
                    dict(tool_arguments),
                )

                is_error = bool(
                    isinstance(tool_result, Mapping)
                    and tool_result.get("is_error")
                )

                await emit_tool_event(
                    "tool_complete",
                    name,
                    success=not is_error,
                    error=(
                        "The MCP tool reported an error."
                        if is_error
                        else None
                    ),
                )

                if name == "place_order" and not is_error:
                    captured_placement_result["value"] = (
                        _extract_payload(tool_result)
                    )

                return tool_result

            except Exception:
                await emit_tool_event(
                    "tool_complete",
                    name,
                    success=False,
                    error="The MCP tool could not complete the request.",
                )
                raise

        try:
            async with mcp_client_factory(jwt_token) as mcp:
                confirmation = await validate_backend_confirmation(
                    policy=policy,
                    confirmation_id=arguments["confirmation_id"],
                    user_explicit_confirmation=explicit_preview_confirmation,
                    confirm_high_value=confirm_high_value,
                    mcp_call=mcp_call,
                    preview_confirmed_user_id=authenticated_user_id,
                )

        except MCPAuthenticationError:
            return _structured_result(
                False,
                intent.action,
                "Authentication failed.",
                tool_name=tool_name,
            )

        except MCPConnectionError:
            return _structured_result(
                False,
                intent.action,
                "The MCP server is unavailable.",
                tool_name=tool_name,
            )

        except MCPToolExecutionError:
            return _structured_result(
                False,
                intent.action,
                "The backend rejected or could not complete the order.",
                tool_name=tool_name,
            )

        except (MCPClientError, MCPToolArgumentError):
            return _structured_result(
                False,
                intent.action,
                "The order could not be safely validated.",
                tool_name=tool_name,
            )

        except Exception:
            return _structured_result(
                False,
                intent.action,
                "An unexpected error prevented safe order placement.",
                tool_name=tool_name,
            )

        if not confirmation.allowed:
            return _structured_result(
                False,
                intent.action,
                confirmation.reason,
                tool_name=tool_name,
            )

        return _structured_result(
            True,
            intent.action,
            result={
                "confirmation_state": confirmation.state.value,
                **(captured_placement_result["value"] or {}),
            },
            tool_name=tool_name,
        )

    # Validate all other actions against the policy.
    policy_decision = policy.evaluate_action(intent)

    if not policy_decision.allowed:
        return _structured_result(
            False,
            intent.action,
            policy_decision.reason,
            tool_name=tool_name,
        )

    try:
        async with mcp_client_factory(jwt_token) as mcp:
            await emit_tool_event("tool_start", tool_name)

            try:
                tool_result = await mcp.call_tool(
                    tool_name,
                    arguments,
                )

                is_error = bool(
                    isinstance(tool_result, Mapping)
                    and tool_result.get("is_error")
                )

                payload = _extract_payload(tool_result)
                needs_clarification = (
                    intent.action == AgentAction.CANCEL_ORDER
                    and payload.get("needs_clarification") is True
                )

                await emit_tool_event(
                    "tool_complete",
                    tool_name,
                    success=not is_error,
                    error=(
    "The MCP tool reported an error."
    if is_error
    else None
),
                )

            except Exception:
                await emit_tool_event(
                    "tool_complete",
                    tool_name,
                    success=False,
                    error="The MCP tool could not complete the request.",
                )
                raise

            # PREVIEW ORDER: validate backend response before recording it.
            if intent.action == AgentAction.PREVIEW_ORDER:
                payload = _extract_payload(tool_result)

                # Empty cart and expected checkout rejections are failures.
                if (
                    payload.get("success") is False
                    or payload.get("error")
                ):
                    return _structured_result(
                        False,
                        intent.action,
                        str(
                            payload.get(
                                "error",
                                "Your cart is empty. Add items before previewing your order.",
                            )
                        ),
                        tool_name=tool_name,
                    )

                confirmation_id = payload.get("confirmation_id")
                total_amount = payload.get("total_amount")

                # Only accept a preview containing a valid confirmation ID
                # and a valid integer total.
                if (
                    not isinstance(confirmation_id, str)
                    or not confirmation_id.strip()
                    or isinstance(total_amount, bool)
                    or not isinstance(total_amount, int)
                ):
                    return _structured_result(
                        False,
                        intent.action,
                        "The backend did not return a valid order preview. Please check your cart and try again.",
                        tool_name=tool_name,
                    )

                policy.record_preview(
                    confirmation_id=confirmation_id,
                    total_amount=total_amount,
                    confirmed_user_id=authenticated_user_id,
                )

            payload = _extract_payload(tool_result)

            if (
                intent.action == AgentAction.CANCEL_ORDER
                and payload.get("needs_clarification") is True
            ):
                message = payload.get("message") or (
                    "Which order would you like to cancel?"
                )
                return _structured_result(
                    True,
                    AgentAction.ASK_QUESTION,
                    result={
                        "clarification_required": True,
                        "clarification_question": message,
                        "response": message,
                        "order_ids": payload.get("order_ids", []),
                        "orders": payload.get("orders", []),
                        "clarification_type": payload.get("clarification_type"),
                    },
                    tool_name=tool_name,
                )

            return _structured_result(
                True,
                intent.action,
                result=payload,
                tool_name=tool_name,
            )

    except MCPAuthenticationError:
        return _structured_result(
            False,
            intent.action,
            "Authentication failed.",
            tool_name=tool_name,
        )

    except MCPConnectionError:
        return _structured_result(
            False,
            intent.action,
            "The MCP server is unavailable.",
            tool_name=tool_name,
        )

    except MCPToolExecutionError:
        return _structured_result(
            False,
            intent.action,
            "The MCP tool could not complete the request.",
            tool_name=tool_name,
        )

    except MCPToolArgumentError:
        return _structured_result(
            False,
            intent.action,
            "Invalid action arguments.",
            tool_name=tool_name,
        )

    except Exception:
        return _structured_result(
            False,
            intent.action,
            "An unexpected error prevented the action.",
            tool_name=tool_name,
        )
