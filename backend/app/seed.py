import json
from pathlib import Path

from backend.app.database import SessionLocal, create_database
from backend.app.models import Restaurant, Dish

DATA_DIR = Path("backend/data")


def load_json(filename):
    path = DATA_DIR / filename

    if not path.exists():
        raise FileNotFoundError(f"Dataset file not found: {path}")

    with open(path, "r", encoding="utf-8-sig") as file:
        return json.load(file)


def seed_database():
    create_database()

    restaurants = load_json("restaurants.json")
    dishes = load_json("dishes.json")

    db = SessionLocal()

    try:
        # Insert or update restaurants
        for item in restaurants:
            db.merge(Restaurant(**item))

        db.commit()
        print(f"Restaurants processed: {len(restaurants)}")

        # Insert or update dishes
        for item in dishes:
            db.merge(Dish(**item))

        db.commit()
        print(f"Dishes processed: {len(dishes)}")

        # Verify database records
        restaurant_count = db.query(Restaurant).count()
        dish_count = db.query(Dish).count()

        print("\nDATABASE VERIFICATION")
        print("---------------------")
        print(f"Total restaurants: {restaurant_count}")
        print(f"Total dishes: {dish_count}")

        if restaurant_count == 120 and dish_count == 3000:
            print("\nSUCCESS: Official dataset loaded correctly!")
        else:
            raise RuntimeError("Dataset count verification failed.")

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    seed_database()
