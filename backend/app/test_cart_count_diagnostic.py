import asyncio
from app.test_mcp_confirmation_isolation import create_eval_user, call_as_user
import httpx

async def main():
    async with httpx.AsyncClient(timeout=30) as client:
        token = await create_eval_user(client, "Cart Count Diagnostic")
        await call_as_user(token, "add_to_cart", {
            "dish_id": "D2101", "quantity": 2
        })
        await call_as_user(token, "update_cart_item", {
            "dish_id": "D2101", "quantity": 3
        })
        result = await call_as_user(token, "view_cart", {})
        for item in result.content:
            if hasattr(item, "text"):
                print(item.text)

asyncio.run(main())
