from enum import Enum
from typing import Awaitable, Callable, Mapping

from pydantic import BaseModel, ConfigDict

from .schemas import AgentAction, AgentIntent


class ActionState(str, Enum):
    IDLE = "IDLE"
    SEARCHING = "SEARCHING"
    MENU_SELECTED = "MENU_SELECTED"
    CART_MODIFIED = "CART_MODIFIED"
    PREVIEW_PENDING = "PREVIEW_PENDING"
    AWAITING_CONFIRMATION = "AWAITING_CONFIRMATION"
    PLACEMENT_ALLOWED = "PLACEMENT_ALLOWED"
    ORDER_PLACED = "ORDER_PLACED"


class PolicyDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    allowed: bool
    state: ActionState
    reason: str
    requires_clarification: bool = False
    clarification_question: str | None = None
    requires_preview_confirmation: bool = False
    requires_high_value_confirmation: bool = False


class ActionPolicy:
    def __init__(self, authenticated_user_id: int, state: ActionState = ActionState.IDLE):
        if isinstance(authenticated_user_id, bool) or not isinstance(authenticated_user_id, int):
            raise ValueError("Authenticated user ID must be an integer")
        if authenticated_user_id < 1:
            raise ValueError("Authenticated user ID must be positive")
        self.authenticated_user_id = authenticated_user_id
        self.state = state
        self._preview_confirmation_id: str | None = None
        self._preview_user_id: int | None = None
        self._preview_total: int | None = None

    def reset(self) -> PolicyDecision:
        self.state = ActionState.IDLE
        self._preview_confirmation_id = None
        self._preview_user_id = None
        self._preview_total = None
        return PolicyDecision(
            allowed=True,
            state=self.state,
            reason="Action state reset",
        )

    def _reject(
        self,
        reason: str,
        state: ActionState | None = None,
        requires_clarification: bool = False,
        clarification_question: str | None = None,
    ) -> PolicyDecision:
        if state is not None:
            self.state = state
        return PolicyDecision(
            allowed=False,
            state=self.state,
            reason=reason,
            requires_clarification=requires_clarification,
            clarification_question=clarification_question,
        )

    def record_preview(
        self,
        confirmation_id: str,
        total_amount: int,
        confirmed_user_id: int,
    ) -> None:
        if confirmed_user_id != self.authenticated_user_id:
            raise ValueError("Confirmation belongs to another user")
        if not confirmation_id or not confirmation_id.strip():
            raise ValueError("A backend-generated confirmation ID is required")
        if isinstance(total_amount, bool) or not isinstance(total_amount, int):
            raise ValueError("Preview total must be an integer")
        if total_amount < 0:
            raise ValueError("Preview total cannot be negative")

        self._preview_confirmation_id = confirmation_id
        self._preview_user_id = confirmed_user_id
        self._preview_total = total_amount
        self.state = ActionState.AWAITING_CONFIRMATION

    def evaluate_action(self, intent: AgentIntent) -> PolicyDecision:
        action = intent.action

        if intent.clarification_required:
            if not intent.clarification_question:
                return self._reject(
                    "Clarification is required but no question was provided",
                    requires_clarification=True,
                )
            return PolicyDecision(
                allowed=False,
                state=self.state,
                reason="The request is ambiguous and requires clarification",
                requires_clarification=True,
                clarification_question=intent.clarification_question,
            )

        if action in {
            AgentAction.SEARCH_RESTAURANTS,
            AgentAction.GET_MENU,
            AgentAction.VIEW_CART,
            AgentAction.TRACK_ORDER,
            AgentAction.ASK_QUESTION,
        }:
            if action == AgentAction.SEARCH_RESTAURANTS:
                self.state = ActionState.SEARCHING
            elif action == AgentAction.GET_MENU:
                self.state = ActionState.MENU_SELECTED
            elif action == AgentAction.ASK_QUESTION:
                pass
            return PolicyDecision(
                allowed=True,
                state=self.state,
                reason="Read/search action allowed",
            )

        if action in {
    AgentAction.ADD_TO_CART,
    AgentAction.UPDATE_CART_ITEM,
    AgentAction.REMOVE_FROM_CART,
}:
            self.state = ActionState.CART_MODIFIED
            return PolicyDecision(
                allowed=True,
                state=self.state,
                reason="Cart modification requires existing MCP backend validation",
            )

        if action == AgentAction.PREVIEW_ORDER:
            self.state = ActionState.PREVIEW_PENDING
            return PolicyDecision(
                allowed=True,
                state=self.state,
                reason="Preview allowed; the MCP preview backend must validate the cart",
                requires_preview_confirmation=True,
            )

        if action == AgentAction.CANCEL_ORDER:
            return PolicyDecision(
                allowed=True,
                state=self.state,
                reason="Cancellation requires ownership and lifecycle validation by the MCP backend",
            )

        if action == AgentAction.PLACE_ORDER:
            return self._reject(
                "Use the backend placement policy validator before allowing placement",
                state=self.state,
            )

        return self._reject("Unsupported agent action")


async def validate_backend_confirmation(
    policy: ActionPolicy,
    confirmation_id: str,
    user_explicit_confirmation: bool,
    confirm_high_value: bool,
    mcp_call: Callable[..., Awaitable[Mapping]],
    preview_confirmed_user_id: int,
) -> PolicyDecision:
    if preview_confirmed_user_id != policy.authenticated_user_id:
        return policy._reject(
            "Confirmation was generated for another user",
            state=policy.state,
        )

    if not confirmation_id or not confirmation_id.strip():
        return policy._reject(
            "A backend-generated confirmation ID is required",
            state=policy.state,
        )
    if policy._preview_confirmation_id != confirmation_id:
        return policy._reject(
            "Confirmation ID is not the active preview confirmation",
            state=ActionState.PREVIEW_PENDING,
        )
    if policy._preview_user_id != policy.authenticated_user_id:
        return policy._reject(
            "Confirmation is not owned by the authenticated user",
            state=policy.state,
        )
    if not user_explicit_confirmation:
        return policy._reject(
            "Explicit user confirmation is required after preview",
            state=ActionState.AWAITING_CONFIRMATION,
        )
    if policy._preview_total is not None and policy._preview_total > 2000:
        if not confirm_high_value:
            return policy._reject(
                "Orders above ₹2,000 require an additional explicit confirmation",
                state=ActionState.AWAITING_CONFIRMATION,
                requires_clarification=True,
                clarification_question="This order exceeds ₹2,000. Confirm that you want to proceed?",
            )

    try:
        preview_result = await mcp_call(
            "view_cart",
            {},
        )
        if isinstance(preview_result, dict) and preview_result.get("is_error"):
            return policy._reject(
                "The backend could not validate the current cart",
                state=policy.state,
            )

        placement_result = await mcp_call(
            "place_order",
            {
                "confirmation_id": confirmation_id,
                "confirm_high_value": confirm_high_value,
            },
        )
    except Exception:
        return policy._reject(
            "The MCP backend rejected or could not validate the confirmation",
            state=policy.state,
        )

    if isinstance(placement_result, dict) and placement_result.get("is_error"):
        return policy._reject(
            "The MCP backend rejected the order placement",
            state=policy.state,
        )

    policy.state = ActionState.ORDER_PLACED
    policy._preview_confirmation_id = None
    policy._preview_user_id = None
    policy._preview_total = None
    return PolicyDecision(
        allowed=True,
        state=ActionState.ORDER_PLACED,
        reason="All backend confirmation and placement checks passed",
    )
