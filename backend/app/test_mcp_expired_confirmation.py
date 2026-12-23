
import asyncio
import json
from datetime import datetime, timedelta

import httpx
from sqlalchemy import select

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from .database import SessionLocal
from .models import Confirmation


API_BASE_URL = "http://127.0.0.1:8000"
MCP_URL = "http://127.0.0.1:8001/mcp"

SAFE_DISH_ID = "D2101"


async def create_eval_user(client):
    response = await client.post(
        f"{API_BASE_URL}/api/eval/token",
        json={
            "name": "Expired Confirmation Test",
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


def age_confirmation(confirmation_id):
    """Expire only the confirmation created by this test."""
    db = SessionLocal()

    try:
        confirmation = db.execute(
            select(Confirmation).where(
                Confirmation.id == confirmation_id
            )
        ).scalar_one_or_none()

        if confirmation is None:
            raise RuntimeError(
                "Test confirmation was not found in the database."
            )

        # Set expiry to five minutes in the past.
        confirmation.expires_at = (
            datetime.utcnow() - timedelta(minutes=5)
        )

        db.commit()

        print("Test confirmation expiry updated successfully.")

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


async def main():
    async with httpx.AsyncClient(timeout=30.0) as client:

        # 1. Create fresh user.
        print("\n--- CREATING TEST USER ---")

        token = await create_eval_user(client)

        print("Evaluation user created successfully.")

        # 2. Connect to MCP using this user's token.
        print("\n--- CONNECTING TO MCP ---")

        async with httpx.AsyncClient(
            headers={
                "Authorization": f"Bearer {token}"
            },
            timeout=30.0,
        ) as mcp_http_client:

            async with streamable_http_client(
                MCP_URL,
                http_client=mcp_http_client,
            ) as (read, write):

                async with ClientSession(read, write) as session:
                    await session.initialize()

                    # 3. Add a safe dish.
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
                        print("STOP: Could not add test dish.")
                        return

                    # 4. Generate valid preview.
                    print("\n--- GENERATING ORDER PREVIEW ---")

                    preview_result = await session.call_tool(
                        "preview_order",
                        arguments={},
                    )

                    print(
                        "Preview error:",
                        preview_result.is_error,
                    )

                    if preview_result.is_error:
                        print("STOP: Preview failed.")
                        return

                    preview_data = extract_json(preview_result)

                    if not preview_data:
                        print("STOP: Could not parse preview.")
                        return

                    confirmation_id = preview_data.get(
                        "confirmation_id"
                    )

                    if not confirmation_id:
                        print("STOP: Confirmation ID missing.")
                        print("Response:", preview_data)
                        return

                    print("Valid preview generated.")
                    print("Confirmation ID kept private.")

                    # 5. Expire the test confirmation.
                    print("\n--- EXPIRING TEST CONFIRMATION ---")

                    age_confirmation(confirmation_id)

                    # 6. Attempt order placement.
                    print(
                        "\n--- ATTEMPTING EXPIRED CONFIRMATION ---"
                    )

                    order_result = await session.call_tool(
                        "place_order",
                        arguments={
                            "confirmation_id": confirmation_id,
                            "confirm_high_value": False,
                        },
                    )

                    print(
                        "Place order error:",
                        order_result.is_error,
                    )

                    for item in order_result.content:
                        if hasattr(item, "text"):
                            print(item.text)

                    if order_result.is_error:
                        print(
                            "\nPASS: Expired confirmation rejected."
                        )
                    else:
                        print(
                            "\nWARNING: Tool did not report an error. "
                            "Verify order records."
                        )

        # 7. Verify no order was placed and cart remains.
        print("\n--- VERIFYING ORDER AND CART ---")

        headers = {
            "Authorization": f"Bearer {token}"
        }

        orders_response = await client.get(
            f"{API_BASE_URL}/api/orders",
            headers=headers,
        )

        if orders_response.status_code == 200:
            orders = orders_response.json()
            count = orders.get("count", 0)

            print("Order count:", count)

            if count == 0:
                print("PASS: No order was created.")
            else:
                print("WARNING: Inspect existing order records.")

        else:
            print("Orders check failed:", orders_response.text)

        cart_response = await client.get(
            f"{API_BASE_URL}/api/cart",
            headers=headers,
        )

        if cart_response.status_code == 200:
            cart = cart_response.json()
            item_count = cart.get("item_count", 0)

            print("Cart item count:", item_count)

            if item_count >= 1:
                print("PASS: Cart remains intact.")
            else:
                print("WARNING: Cart is empty.")

        else:
            print("Cart check failed:", cart_response.text)

    print("\n--- EXPIRED CONFIRMATION TEST COMPLETED ---")


if __name__ == "__main__":
    asyncio.run(main())
