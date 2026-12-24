import asyncio
import time
import httpx
from jose import jwt
from app.auth import SECRET_KEY, ALGORITHM
from app.test_mcp_confirmation_isolation import (
    create_eval_user,
    call_as_user,
)

async def main():
    async with httpx.AsyncClient(timeout=30) as client:
        valid_token = await create_eval_user(client, "JWT Security Test")

        expired_token = jwt.encode(
            {"sub": "999999", "exp": int(time.time()) - 3600},
            SECRET_KEY,
            algorithm=ALGORITHM,
        )

        nonexistent_user_token = jwt.encode(
            {"sub": "999999", "exp": int(time.time()) + 3600},
            SECRET_KEY,
            algorithm=ALGORITHM,
        )

        tests = [
            ("Malformed JWT", "not.a.valid.jwt"),
            ("Expired JWT", expired_token),
            ("Nonexistent user ID", nonexistent_user_token),
        ]

        for label, token in tests:
            print(f"\n--- {label} ---")
            try:
                result = await call_as_user(
                    token, "view_cart", {}
                )
                print("Rejected:", result.is_error)
                if result.is_error:
                    print("PASS:", label, "rejected")
                else:
                    print("FAIL:", label, "was accepted")
            except Exception as exc:
                print("Rejected during authentication:", type(exc).__name__)
                print("PASS:", label, "rejected")

        print("\nJWT SECURITY TEST COMPLETE")

asyncio.run(main())
