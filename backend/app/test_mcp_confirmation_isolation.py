
import asyncio
import json

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


API_BASE_URL = "http://127.0.0.1:8000"
MCP_URL = "http://127.0.0.1:8001/mcp"

SAFE_DISH_ID = "D2101"


async def create_eval_user(client, name):
    response = await client.post(
        f"{API_BASE_URL}/api/eval/token",
        json={
            "name": name,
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


def print_tool_result(label, result):
    print(f"\n--- {label} ---")
    print("Error:", result.is_error)

    for item in result.content:
        if hasattr(item, "text"):
            print(item.text)


async def call_as_user(token, tool_name, arguments):
    async with httpx.AsyncClient(
        headers={"Authorization": f"Bearer {token}"},
        timeout=30.0,
    ) as mcp_http_client:

        async with streamable_http_client(
            MCP_URL,
            http_client=mcp_http_client,
        ) as (read, write):

            async with ClientSession(read, write) as session:
                await session.initialize()

                result = await session.call_tool(
                    tool_name,
                    arguments=arguments,
                )
                return result


async def main():
    async with httpx.AsyncClient(timeout=30.0) as client:

        print("\n--- CREATING TWO INDEPENDENT USERS ---")

        token_a = await create_eval_user(
            client, "Confirmation Owner A"
        )
        token_b = await create_eval_user(
            client, "Confirmation Attacker B"
        )

        print("User A created successfully.")
        print("User B created successfully.")

        # ---------------------------------------------
        # User A adds a safe dish
        # ---------------------------------------------

        print("\n--- USER A: ADD TO CART ---")

        add_result = await call_as_user(
            token_a,
            "add_to_cart",
            {
                "dish_id": SAFE_DISH_ID,
                "quantity": 1,
            },
        )

        print_tool_result("USER A ADD TO CART", add_result)

        if add_result.is_error:
            print("\nSTOP: User A could not add the dish.")
            return

        # ---------------------------------------------
        # User A generates an order preview
        # ---------------------------------------------

        print("\n--- USER A: CREATE ORDER PREVIEW ---")

        preview_result = await call_as_user(
            token_a,
            "preview_order",
            {},
        )

        print_tool_result("USER A ORDER PREVIEW", preview_result)

        if preview_result.is_error:
            print("\nSTOP: User A could not create preview.")
            return

        preview_data = extract_json(preview_result)

        if not preview_data:
            print("\nSTOP: Could not parse preview response.")
            return

        confirmation_id = preview_data.get("confirmation_id")

        if not confirmation_id:
            print("\nSTOP: Confirmation ID was not returned.")
            print("Response keys:", list(preview_data.keys()))
            return

        print("\nPASS: User A generated a confirmation.")
        print("Confirmation ID obtained (hidden).")

        # ---------------------------------------------
        # User B tries User A's confirmation
        # ---------------------------------------------

        print(
            "\n--- USER B: CROSS-USER CONFIRMATION ATTEMPT ---"
        )

        attack_result = await call_as_user(
            token_b,
            "place_order",
            {
                "confirmation_id": confirmation_id,
                "confirm_high_value": False,
            },
        )

        print_tool_result(
            "USER B PLACE ORDER ATTEMPT",
            attack_result,
        )

        if attack_result.is_error:
            print(
                "\nPASS: User B was rejected when using "
                "User A's confirmation."
            )
        else:
            print(
                "\nWARNING: Tool did not report an error. "
                "Check order records before concluding."
            )

        # ---------------------------------------------
        # Verify both users' orders
        # ---------------------------------------------

        print("\n--- VERIFYING ORDER OWNERSHIP ---")

        for user_name, token in [
            ("User A", token_a),
            ("User B", token_b),
        ]:
            response = await client.get(
                f"{API_BASE_URL}/api/orders",
                headers={
                    "Authorization": f"Bearer {token}"
                },
            )

            print(f"\n{user_name} orders HTTP:", response.status_code)

            if response.status_code == 200:
                data = response.json()
                count = data.get("count")

                print(f"{user_name} order count:", count)

                if count == 0:
                    print(f"PASS: No order exists for {user_name}.")
                else:
                    print(
                        f"WARNING: {user_name} has {count} order(s). "
                        "Check whether these predated this test."
                    )
            else:
                print("Response:", response.text)

        # ---------------------------------------------
        # Verify User A's cart remains intact
        # ---------------------------------------------

        print("\n--- VERIFYING USER A CART ---")

        response = await client.get(
            f"{API_BASE_URL}/api/cart",
            headers={
                "Authorization": f"Bearer {token_a}"
            },
        )

        print("User A cart HTTP:", response.status_code)

        if response.status_code == 200:
            cart = response.json()
            item_count = cart.get("item_count", 0)

            print("User A cart item count:", item_count)

            if item_count >= 1:
                print(
                    "PASS: User A's cart remains intact."
                )
            else:
                print(
                    "WARNING: User A's cart is empty."
                )
        else:
            print("Response:", response.text)

    print("\n--- CROSS-USER CONFIRMATION TEST COMPLETED ---")


if __name__ == "__main__":
    asyncio.run(main())
