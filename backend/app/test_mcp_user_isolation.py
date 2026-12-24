import asyncio

from app.test_mcp_confirmation_isolation import (
    API_BASE_URL,
    SAFE_DISH_ID,
    create_eval_user,
    call_as_user,
    extract_json,
)
import httpx


def check(condition, message):
    if not condition:
        raise AssertionError("FAIL: " + message)
    print("PASS:", message)


async def main():
    async with httpx.AsyncClient(timeout=30.0) as client:
        print("\n=== CREATING TWO USERS ===")
        token_a = await create_eval_user(client, "Isolation Test Owner")
        token_b = await create_eval_user(client, "Isolation Test User")
        print("Both test users created.")

        print("\n=== SHARED RESTAURANT AND MENU ACCESS ===")
        search = await call_as_user(token_b, "search_restaurants", {})
        check(not search.is_error, "User B can search restaurants")

        menu = await call_as_user(
            token_b, "get_menu", {"restaurant_id": "R085"}
        )
        check(not menu.is_error, "User B can access restaurant menu")

        print("\n=== USER A CREATES CART ===")
        add_a = await call_as_user(
            token_a, "add_to_cart",
            {"dish_id": SAFE_DISH_ID, "quantity": 1}
        )
        check(not add_a.is_error, "User A adds a dish")

        print("\n=== USER B CART IS ISOLATED ===")
        cart_b = await call_as_user(token_b, "view_cart", {})
        data_b = extract_json(cart_b)
        check(not cart_b.is_error, "User B can view own cart")
        check(data_b is not None and data_b.get("item_count") == 0,
              "User B cannot see User A's cart")

        print("\n=== USER B MAKES INDEPENDENT CART ===")
        add_b = await call_as_user(
            token_b, "add_to_cart",
            {"dish_id": SAFE_DISH_ID, "quantity": 2}
        )
        check(not add_b.is_error, "User B adds own dish")

        update_b = await call_as_user(
            token_b, "update_cart_item",
            {"dish_id": SAFE_DISH_ID, "quantity": 3}
        )
        check(not update_b.is_error, "User B updates own cart")

        cart_a = await call_as_user(token_a, "view_cart", {})
        data_a = extract_json(cart_a)
        check(not cart_a.is_error, "User A can still view own cart")
        check(data_a is not None and data_a.get("item_count") == 1,
              "User B's cart edit did not change User A's cart")

        print("\n=== USER A CREATES ORDER PREVIEW ===")
        preview_a = await call_as_user(token_a, "preview_order", {})
        preview_data = extract_json(preview_a)
        check(not preview_a.is_error, "User A creates preview")
        check(preview_data is not None and bool(preview_data.get("confirmation_id")),
              "User A receives confirmation ID")

        confirmation_id = preview_data["confirmation_id"]

        print("\n=== USER B CANNOT USE USER A CONFIRMATION ===")
        attack = await call_as_user(
            token_b, "place_order",
            {"confirmation_id": confirmation_id}
        )
        check(attack.is_error, "User B cannot place order with User A confirmation")

        print("\n=== USER A PLACES OWN ORDER ===")
        placement = await call_as_user(
            token_a, "place_order",
            {"confirmation_id": confirmation_id}
        )
        placement_data = extract_json(placement)
        check(not placement.is_error, "User A places own order")
        check(placement_data is not None and bool(placement_data.get("order_id")),
              "User A receives order ID")

        order_id = placement_data["order_id"]

        print("\n=== ORDER ACCESS IS ISOLATED ===")
        own_track = await call_as_user(
            token_a, "track_order", {"order_id": order_id}
        )
        check(not own_track.is_error, "User A can track own order")

        foreign_track = await call_as_user(
            token_b, "track_order", {"order_id": order_id}
        )
        check(foreign_track.is_error, "User B cannot track User A's order")

        foreign_cancel = await call_as_user(
            token_b, "cancel_order", {"order_id": order_id}
        )
        check(foreign_cancel.is_error, "User B cannot cancel User A's order")

        print("\n=== FINAL CART ISOLATION CHECK ===")
        final_cart_b = await call_as_user(token_b, "view_cart", {})
        final_data_b = extract_json(final_cart_b)
        check(not final_cart_b.is_error, "User B can still view own cart")
        check(final_data_b is not None and final_data_b.get("item_count") == 1 and final_data_b["items"][0]["quantity"] == 3,
              "User B's cart remains independent")

        final_track = await call_as_user(
            token_a, "track_order", {"order_id": order_id}
        )
        check(not final_track.is_error, "User A's order remains intact")

        print("\n====================================")
        print("ALL USER ISOLATION CHECKS PASSED")
        print("====================================")


if __name__ == "__main__":
    asyncio.run(main())
