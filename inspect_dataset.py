import json
from pathlib import Path

folder = Path("backend/data")

for filename in ["restaurants.json", "dishes.json", "intents.json"]:
    path = folder / filename

    with open(path, encoding="utf-8") as f:
        data = json.load(f)

    print(f"\n{'='*50}")
    print(filename)
    print("Data type:", type(data).__name__)

    if isinstance(data, list):
        print("Total records:", len(data))
        print("First record:", json.dumps(data[0], indent=2, ensure_ascii=False))

    elif isinstance(data, dict):
        print("Keys:", list(data.keys()))
        for key, value in data.items():
            if isinstance(value, list):
                print(f"{key}: {len(value)} records")
                if value:
                    print("First record:", json.dumps(value[0], indent=2, ensure_ascii=False))
