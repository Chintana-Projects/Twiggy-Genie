
import asyncio
import json

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


API_BASE_URL = "http://127.0.0.1:8000"
MCP_URL = "http://127.0.0.1:8001/mcp"

SAFE_DISH_ID = "D2101"


async def create_eval_user(client):
    response = await client.post(
        f"{API_BASE_URL}/api/eval/token",
        json={
            "name": "Confirmation Replay Test",
            "city": "Bengaluru",
            "diet": "veg",
            "allergens": ["peanut"],
            "budget": 500,
        },
    )
    response.raise_for_status()
    return response.json()["token"]


def extract_json(result):
    for item in result.content:
        if hasattr(item, "text"):
            try:
                return json.loads(item.text)
            except (json.JSONDecodeError, TypeError):
                pass
    return None


async def main():
    async with httpx.AsyncClient(timeout=30.0) as client:

        print("\n--- CREATING FRESH TEST USER ---")
        token = await create_eval_user(client)
        print("Test user created.")

        headers = {
            "Authorization": f"Bearer {token}"
        }

        async with httpx.AsyncClient(
            headers=headers,
            timeout=30.0,
        ) as mcp_http_client:

            async with streamable_http_client(
                MCP_URL,
                http_client=mcp_http_client,
            ) as (read, write):

                async with ClientSession(read, write) as session:
                    await session.initialize()

                    # Add one safe dish.
                    print("\n--- ADDING SAFE DISH ---")

                    add_result = await session.call_tool(
                        "add_to_cart",
                        arguments={
                            "dish_id": SAFE_DISH_ID,
                            "quantity": 1,
                        },
                    )

                    print("Add error:", add_result.is_error)

                    if add_result.is_error:
                        print("STOP: Could not add dish.")
                        return

                    # Generate confirmation.
                    print("\n--- GENERATING PREVIEW ---")

                    preview_result = await session.call_tool(
                        "preview_order",
                        arguments={},
                    )

                    if preview_result.is_error:
                        print("STOP: Preview failed.")
                        return

                    preview = extract_json(preview_result)

                    if not preview:
                        print("STOP: Could not read preview.")
                        return

                    confirmation_id = preview.get("confirmation_id")

                    if not confirmation_id:
                        print("STOP: Confirmation ID missing.")
                        return

                    print("Preview generated successfully.")
                    print("Confirmation ID kept private.")

                    # First placement: should succeed.
                    print("\n--- FIRST ORDER PLACEMENT ---")

                    first_result = await session.call_tool(
                        "place_order",
                        arguments={
                            "confirmation_id": confirmation_id,
                            "confirm_high_value": False,
                        },
                    )

                    print("First placement error:", first_result.is_error)

                    if first_result.is_error:
                        for item in first_result.content:
                            if hasattr(item, "text"):
                                print(item.text)

                        print("STOP: First order placement failed.")
                        return

                    first_order = extract_json(first_result)
                    print("First order placed successfully.")

                    # Second placement using the SAME confirmation.
                    print("\n--- REPLAY ATTEMPT ---")

                    replay_result = await session.call_tool(
                        "place_order",
                        arguments={
                            "confirmation_id": confirmation_id,
                            "confirm_high_value": False,
                        },
                    )

                    print("Replay error:", replay_result.is_error)

                    for item in replay_result.content:
                        if hasattr(item, "text"):
                            print(item.text)

                    if replay_result.is_error:
                        print("PASS: Reused confirmation was rejected.")
                    else:
                        print("WARNING: Replay was not rejected.")

        # Verify exactly one order exists.
        print("\n--- VERIFYING ORDER COUNT ---")

        orders_response = await client.get(
            f"{API_BASE_URL}/api/orders",
            headers=headers,
        )

        if orders_response.status_code != 200:
            print("Order check failed:", orders_response.text)
            return

        orders_data = orders_response.json()
        order_count = orders_data.get("count", 0)

        print("Order count:", order_count)

        if order_count == 1:
            print("PASS: Exactly one order was created.")
        else:
            print("WARNING: Expected exactly one order.")

        # Verify cart was cleared after the successful order.
        print("\n--- VERIFYING CART ---")

        cart_response = await client.get(
            f"{API_BASE_URL}/api/cart",
            headers=headers,
        )

        if cart_response.status_code == 200:
            cart_data = cart_response.json()
            item_count = cart_data.get("item_count", 0)

            print("Cart item count:", item_count)

            if item_count == 0:
                print("PASS: Cart cleared after successful placement.")
            else:
                print("WARNING: Cart is not empty.")

    print("\n--- REPLAY PROTECTION TEST COMPLETED ---")


if __name__ == "__main__":
    asyncio.run(main())
