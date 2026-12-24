import httpx

url = "http://127.0.0.1:8001/mcp"

tests = [
    ("No Authorization header", {}),
    ("Empty Bearer token", {"Authorization": "Bearer "}),
    ("Invalid Bearer token", {"Authorization": "Bearer invalid-test-token"}),
]

payload = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-03-26",
        "capabilities": {},
        "clientInfo": {"name": "security-test", "version": "1.0"},
    },
}

for name, headers in tests:
    try:
        response = httpx.post(url, headers=headers, json=payload, timeout=10)
        print(f"\n{name}: HTTP {response.status_code}")
        print(response.text[:300])
    except Exception as exc:
        print(f"\n{name}: {type(exc).__name__}: {exc}")
