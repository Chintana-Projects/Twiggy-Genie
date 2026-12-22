from enum import Enum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator


class AgentAction(str, Enum):
    ASK_QUESTION = "ASK_QUESTION"
    SEARCH_RESTAURANTS = "SEARCH_RESTAURANTS"
    GET_MENU = "GET_MENU"
    ADD_TO_CART = "ADD_TO_CART"
    VIEW_CART = "VIEW_CART"
    PREVIEW_ORDER = "PREVIEW_ORDER"
    PLACE_ORDER = "PLACE_ORDER"
    TRACK_ORDER = "TRACK_ORDER"
    CANCEL_ORDER = "CANCEL_ORDER"


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class EmptyArguments(StrictModel):
    pass


class SearchRestaurantsArguments(StrictModel):
    cuisine: Annotated[str | None, Field(max_length=100)] = None
    min_rating: Annotated[float | None, Field(ge=0, le=5)] = None
    max_price_band: Annotated[int | None, Field(ge=1, le=4)] = None
    max_eta_minutes: Annotated[int | None, Field(ge=1, le=1440)] = None
    only_open: bool = True


class GetMenuArguments(StrictModel):
    restaurant_id: Annotated[str, Field(min_length=1, max_length=100)]
    min_price: Annotated[int | None, Field(ge=0, le=100000)] = None
    max_price: Annotated[int | None, Field(ge=0, le=100000)] = None

    @model_validator(mode="after")
    def validate_price_range(self):
        if (
            self.min_price is not None
            and self.max_price is not None
            and self.min_price > self.max_price
        ):
            raise ValueError("min_price cannot exceed max_price")
        return self


class AddToCartArguments(StrictModel):
    dish_id: Annotated[str, Field(min_length=1, max_length=100)]
    quantity: Annotated[int, Field(ge=1, le=20)] = 1


class ViewCartArguments(StrictModel):
    pass


class PreviewOrderArguments(StrictModel):
    pass


class PlaceOrderArguments(StrictModel):
    confirmation_id: Annotated[str, Field(min_length=1, max_length=200)]
    confirm_high_value: bool = False


class TrackOrderArguments(StrictModel):
    order_id: Annotated[int, Field(ge=1)]


class CancelOrderArguments(StrictModel):
    order_id: Annotated[int, Field(ge=1)]


ToolArguments = (
    SearchRestaurantsArguments
    | GetMenuArguments
    | AddToCartArguments
    | ViewCartArguments
    | PreviewOrderArguments
    | PlaceOrderArguments
    | TrackOrderArguments
    | CancelOrderArguments
    | EmptyArguments
)


class AgentIntent(StrictModel):
    model_config = ConfigDict(extra="forbid", strict=False)
    action: AgentAction
    response: Annotated[str, Field(min_length=1, max_length=4000)]
    tool_arguments: ToolArguments
    clarification_required: bool = False
    clarification_question: Annotated[str | None, Field(min_length=1, max_length=1000)] = None

    @model_validator(mode="before")
    @classmethod
    def validate_action_specific_arguments(cls, data):
        if not isinstance(data, dict):
            return data

        action_value = data.get("action")
        arguments = data.get("tool_arguments")
        if not isinstance(arguments, dict):
            return data

        argument_types = {
            "ASK_QUESTION": EmptyArguments,
            "SEARCH_RESTAURANTS": SearchRestaurantsArguments,
            "GET_MENU": GetMenuArguments,
            "ADD_TO_CART": AddToCartArguments,
            "VIEW_CART": ViewCartArguments,
            "PREVIEW_ORDER": PreviewOrderArguments,
            "PLACE_ORDER": PlaceOrderArguments,
            "TRACK_ORDER": TrackOrderArguments,
            "CANCEL_ORDER": CancelOrderArguments,
        }
        argument_type = argument_types.get(action_value)
        if argument_type is not None:
            parsed = argument_type.model_validate(arguments)
            return {**data, "tool_arguments": parsed}
        return data

    @model_validator(mode="after")
    def validate_action_arguments_and_clarification(self):
        expected_argument_types = {
            AgentAction.SEARCH_RESTAURANTS: SearchRestaurantsArguments,
            AgentAction.GET_MENU: GetMenuArguments,
            AgentAction.ADD_TO_CART: AddToCartArguments,
            AgentAction.VIEW_CART: ViewCartArguments,
            AgentAction.PREVIEW_ORDER: PreviewOrderArguments,
            AgentAction.PLACE_ORDER: PlaceOrderArguments,
            AgentAction.TRACK_ORDER: TrackOrderArguments,
            AgentAction.CANCEL_ORDER: CancelOrderArguments,
            AgentAction.ASK_QUESTION: EmptyArguments,
        }
        expected_type = expected_argument_types[self.action]
        if not isinstance(self.tool_arguments, expected_type):
            raise ValueError(
                f"tool_arguments is invalid for action {self.action.value}"
            )

        if self.clarification_required and not self.clarification_question:
            raise ValueError(
                "clarification_question is required when clarification_required is true"
            )
        if not self.clarification_required and self.clarification_question is not None:
            raise ValueError(
                "clarification_question must be omitted when clarification_required is false"
            )

        return self
