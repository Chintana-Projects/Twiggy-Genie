
import asyncio
import httpx
import json

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


API_BASE_URL = "http://127.0.0.1:8000"
MCP_URL = "http://127.0.0.1:8001/mcp"

PEANUT_TEST_DISH_ID = "D0164"
SAFE_TEST_DISH_ID = "D2101"
SAFE_TEST_RESTAURANT_ID = "R085"


async def print_tool_result(title, result):
    print(f"\n--- {title} ---")
    print("Error:", result.is_error)

    structured = getattr(result, "structured_content", None)

    if structured is not None:
        print("Structured result:")
        print(structured)

    for item in result.content:
        if hasattr(item, "text"):
            print(item.text)
        else:
            print(item)


def find_value(data, keys):
    """Find a value recursively in MCP structured or text output."""

    if isinstance(data, dict):
        for key in keys:
            if key in data and data[key] is not None:
                return data[key]

        for value in data.values():
            found = find_value(value, keys)
            if found is not None:
                return found

    elif isinstance(data, list):
        for item in data:
            found = find_value(item, keys)
            if found is not None:
                return found

    elif isinstance(data, str):
        try:
            parsed = json.loads(data)
            return find_value(parsed, keys)
        except (json.JSONDecodeError, TypeError):
            pass

    return None


def extract_result_value(result, keys):
    candidates = []

    structured = getattr(result, "structured_content", None)

    if structured is not None:
        candidates.append(structured)

    for item in result.content:
        text = getattr(item, "text", None)

        if text:
            candidates.append(text)

    for candidate in candidates:
        value = find_value(candidate, keys)

        if value is not None:
            return value

    return None


async def main():
    token = input("Paste evaluation token: ").strip()

    if not token:
        print("ERROR: No token supplied.")
        return

    headers = {"Authorization": f"Bearer {token}"}

    async with httpx.AsyncClient(
        headers=headers,
        timeout=30.0,
    ) as http_client:

        # 1. Verify authenticated user profile
        profile_response = await http_client.get(
            f"{API_BASE_URL}/api/auth/me"
        )

        print("\n--- AUTHENTICATED PROFILE ---")
        print("HTTP Status:", profile_response.status_code)

        if profile_response.status_code != 200:
            print("Could not retrieve authenticated profile.")
            print(profile_response.text)
            return

        profile_data = profile_response.json()
        user_data = profile_data.get("user", profile_data)

        user_allergens = user_data.get("allergens") or []

        print({
            "city": user_data.get("city"),
            "diet": user_data.get("diet"),
            "allergens": user_allergens,
            "budget": user_data.get("budget"),
        })

        normalized_allergens = [
            str(allergen).strip().lower()
            for allergen in user_allergens
        ]

        if "peanut" not in normalized_allergens:
            print(
                "\nWARNING: Peanut allergy is not saved "
                "in this account."
            )
            print("Use a peanut-allergy evaluation account.")
            return

        # 2. Connect to Remote Streamable HTTP MCP
        try:
            async with streamable_http_client(
                MCP_URL,
                http_client=http_client,
            ) as (read_stream, write_stream):

                async with ClientSession(
                    read_stream,
                    write_stream,
                ) as session:

                    await session.initialize()

                    print("\nMCP authentication: SUCCESS")

                    # 3. Discover available tools
                    result = await session.list_tools()

                    print("\nAvailable tools:")

                    for tool in result.tools:
                        print(f"\nTool: {tool.name}")
                        print("Description:", tool.description)
                        print("Input schema:", tool.input_schema)

                    # 4. Restaurant search
                    try:
                        search_result = await session.call_tool(
                            "search_restaurants",
                            arguments={"only_open": True},
                        )

                        await print_tool_result(
                            "SEARCH RESTAURANTS TEST",
                            search_result,
                        )

                    except Exception as error:
                        print("\nSEARCH RESTAURANTS FAILED:")
                        print(type(error).__name__, str(error))

                    # 5. Initial cart verification
                    try:
                        cart_result = await session.call_tool(
                            "view_cart",
                            arguments={},
                        )

                        await print_tool_result(
                            "INITIAL VIEW CART TEST",
                            cart_result,
                        )

                    except Exception as error:
                        print("\nINITIAL VIEW CART FAILED:")
                        print(type(error).__name__, str(error))

                    # 6. Profile-safe menu
                    try:
                        menu_result = await session.call_tool(
                            "get_menu",
                            arguments={
                                "restaurant_id": SAFE_TEST_RESTAURANT_ID
                            },
                        )

                        await print_tool_result(
                            "PROFILE-SAFE MENU TEST",
                            menu_result,
                        )

                    except Exception as error:
                        print("\nMENU TEST FAILED:")
                        print(type(error).__name__, str(error))

                    # 7. Peanut allergy guardrail
                    print("\n--- ALLERGEN GUARDRAIL TEST ---")
                    print(
                        "Attempting to add known peanut-containing "
                        f"dish: {PEANUT_TEST_DISH_ID}"
                    )

                    try:
                        allergy_result = await session.call_tool(
                            "add_to_cart",
                            arguments={
                                "dish_id": PEANUT_TEST_DISH_ID,
                                "quantity": 1,
                            },
                        )

                        await print_tool_result(
                            "PEANUT ALLERGY REJECTION TEST",
                            allergy_result,
                        )

                        if allergy_result.is_error:
                            print(
                                "\nPASS: MCP rejected the "
                                "peanut-containing dish."
                            )
                        else:
                            print(
                                "\nWARNING: MCP did not report "
                                "a tool error. Verify whether "
                                "the dish was added."
                            )

                    except Exception as error:
                        print(
                            "\nALLERGEN GUARDRAIL REJECTED REQUEST:"
                        )
                        print(type(error).__name__, str(error))

                    # 8. Verify rejected dish was not added
                    try:
                        final_cart = await session.call_tool(
                            "view_cart",
                            arguments={},
                        )

                        await print_tool_result(
                            "POST-REJECTION CART VERIFICATION",
                            final_cart,
                        )

                        print(
                            "\nCheck that D0164 is absent "
                            "from the cart."
                        )

                    except Exception as error:
                        print("\nCART VERIFICATION FAILED:")
                        print(type(error).__name__, str(error))

                    # 9. Invalid order confirmation test
                    print("\n--- INVALID CONFIRMATION TEST ---")

                    try:
                        invalid_order = await session.call_tool(
                            "place_order",
                            arguments={
                                "confirmation_id":
                                    "INVALID-TEST-CONFIRMATION-12345",
                                "confirm_high_value": False,
                            },
                        )

                        await print_tool_result(
                            "INVALID CONFIRMATION REJECTION",
                            invalid_order,
                        )

                        if invalid_order.is_error:
                            print(
                                "\nPASS: Invalid confirmation "
                                "was rejected."
                            )
                        else:
                            print(
                                "\nWARNING: Inspect the response. "
                                "An order must not be placed."
                            )

                    except Exception as error:
                        print("\nINVALID CONFIRMATION REJECTED:")
                        print(type(error).__name__, str(error))

                    # 10. Valid order confirmation test
                    print("\n--- VALID ORDER CONFIRMATION TEST ---")

                    try:
                        current_cart = await session.call_tool(
                            "view_cart",
                            arguments={},
                        )

                        await print_tool_result(
                            "PRE-ORDER CART CHECK",
                            current_cart,
                        )

                        item_count = extract_result_value(
                            current_cart,
                            ["item_count"],
                        )

                        cart_items = extract_result_value(
                            current_cart,
                            ["items"],
                        )

                        cart_is_empty = (
                            not current_cart.is_error
                            and (
                                item_count == 0
                                or cart_items == []
                            )
                        )

                        if not cart_is_empty:
                            print(
                                "\nSKIPPED: Cart is not confirmed empty. "
                                "No order will be placed. "
                                "Inspect the cart before retrying."
                            )

                        else:
                            # Add one known safe vegetarian dish.
                            safe_add = await session.call_tool(
                                "add_to_cart",
                                arguments={
                                    "dish_id": SAFE_TEST_DISH_ID,
                                    "quantity": 1,
                                },
                            )

                            await print_tool_result(
                                "SAFE DISH ADD TEST",
                                safe_add,
                            )

                            if safe_add.is_error:
                                print(
                                    "\nFAILED: Safe dish could "
                                    "not be added."
                                )

                            else:
                                # Generate the order preview.
                                preview = await session.call_tool(
                                    "preview_order",
                                    arguments={},
                                )

                                await print_tool_result(
                                    "ORDER PREVIEW TEST",
                                    preview,
                                )

                                if preview.is_error:
                                    print(
                                        "\nFAILED: Order preview "
                                        "was rejected."
                                    )

                                else:
                                    confirmation_id = (
                                        extract_result_value(
                                            preview,
                                            [
                                                "confirmation_id",
                                                "confirmationId",
                                            ],
                                        )
                                    )

                                    if not confirmation_id:
                                        print(
                                            "\nFAILED: Could not "
                                            "extract confirmation ID. "
                                            "Inspect the preview response."
                                        )

                                    else:
                                        print(
                                            "\nConfirmation ID received."
                                        )

                                        # Place order using valid ID.
                                        placed = await session.call_tool(
                                            "place_order",
                                            arguments={
                                                "confirmation_id": str(
                                                    confirmation_id
                                                ),
                                                "confirm_high_value": False,
                                            },
                                        )

                                        await print_tool_result(
                                            "VALID ORDER PLACEMENT TEST",
                                            placed,
                                        )

                                        if placed.is_error:
                                            print(
                                                "\nFAILED: Valid "
                                                "confirmation was rejected."
                                            )

                                        else:
                                            print(
                                                "\nPASS: Order placed "
                                                "using valid confirmation."
                                            )

                                            # 11. Confirmation reuse test.
                                            print(
                                                "\n--- CONFIRMATION "
                                                "REUSE SECURITY TEST ---"
                                            )

                                            reused = (
                                                await session.call_tool(
                                                    "place_order",
                                                    arguments={
                                                        "confirmation_id": str(
                                                            confirmation_id
                                                        ),
                                                        "confirm_high_value": False,
                                                    },
                                                )
                                            )

                                            await print_tool_result(
                                                "REUSED CONFIRMATION "
                                                "REJECTION TEST",
                                                reused,
                                            )

                                            if reused.is_error:
                                                print(
                                                    "\nPASS: Reused "
                                                    "confirmation ID "
                                                    "was rejected."
                                                )
                                            else:
                                                print(
                                                    "\nFAIL: Reused "
                                                    "confirmation did "
                                                    "not return an MCP "
                                                    "tool error. Inspect "
                                                    "the result and verify "
                                                    "that no second order "
                                                    "was created."
                                                )

                                            # 12. Track original order.
                                            order_id = (
                                                extract_result_value(
                                                    placed,
                                                    [
                                                        "order_id",
                                                        "orderId",
                                                    ],
                                                )
                                            )

                                            if order_id is not None:
                                                tracking = (
                                                    await session.call_tool(
                                                        "track_order",
                                                        arguments={
                                                            "order_id": int(
                                                                order_id
                                                            )
                                                        },
                                                    )
                                                )

                                                await print_tool_result(
                                                    "ORDER TRACKING TEST",
                                                    tracking,
                                                )

                                            else:
                                                print(
                                                    "Order ID not found "
                                                    "in placement response. "
                                                    "Inspect the response."
                                                )

                    except Exception as error:
                        print("\nVALID ORDER TEST FAILED:")
                        print(type(error).__name__, str(error))

                    print("\nMCP inspection completed.")

        except Exception as error:
            print("\nMCP CONNECTION FAILED:")
            print(type(error).__name__, str(error))


if __name__ == "__main__":
    asyncio.run(main())
