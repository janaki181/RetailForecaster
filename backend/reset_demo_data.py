"""Replace application data with three realistic grocery-store demo tenants."""
import random
from datetime import datetime, timedelta

from database import SessionLocal, engine
from auth import get_password_hash
from models import (
    ActivityNote, DemandForecast, ImportJob, ImportStagingRow, InventoryLog,
    Product, ReorderOrder, Sale, SeasonalPattern, Setting, Shop, ShopMember, User,
)
from ml.seasonal_detector import recompute_seasonal_patterns
from ml.forecaster import retrain_all_models


random.seed(20261211)
TODAY = datetime(2026, 12, 11)
PASSWORD = "StoreDemo123!"
ROLES = ["Admin", "Store Manager", "Sales Associate", "Analyst"]
CUSTOMERS = ["Aarav Shah", "Diya Patel", "Kabir Mehta", "Isha Desai", "Rohan Joshi", "Mira Trivedi", "Walk-in", "Anaya Shah"]

STORES = [
    {
        "name": "Store 1 – Ahmedabad", "city": "Ahmedabad", "profile": "High-footfall urban supermarket",
        "demand": "High daily sales with strong weekday traffic", "daily_tx": (13, 20),
        "weekday": 1.45, "weekend": 0.9,
        "products": [
            ("Amul Gold Milk 1L", "Dairy", 72, 58), ("Amul Butter 500g", "Dairy", 285, 232),
            ("Parle-G Family Pack", "Packaged Foods", 40, 29), ("Tata Salt 1kg", "Packaged Foods", 28, 19),
            ("Maggi Noodles 4-Pack", "Packaged Foods", 56, 40), ("Coca-Cola 1.25L", "Beverages", 75, 54),
            ("Bisleri Water 1L", "Beverages", 20, 12), ("Lays Classic 52g", "Snacks", 20, 12),
            ("Haldiram Bhujia 200g", "Snacks", 65, 44), ("Britannia Bread", "Packaged Foods", 40, 28),
        ],
    },
    {
        "name": "Store 2 – Rajkot", "city": "Rajkot", "profile": "Neighborhood grocery store",
        "demand": "Moderate demand from repeat local customers", "daily_tx": (5, 9),
        "weekday": 1.0, "weekend": 1.1,
        "products": [
            ("Aashirvaad Atta 5kg", "Grains", 275, 225), ("India Gate Basmati 1kg", "Grains", 145, 112),
            ("Toor Dal 1kg", "Grains", 165, 132), ("Tata Salt 1kg", "Daily Essentials", 28, 19),
            ("Fortune Sunflower Oil 1L", "Daily Essentials", 145, 118), ("Amul Taaza Milk 500ml", "Daily Essentials", 29, 23),
            ("Parle-G Family Pack", "Snacks", 40, 29), ("Good Day Cookies 200g", "Snacks", 45, 31),
            ("Vim Dishwash Bar", "Household Goods", 25, 16), ("Surf Excel 500g", "Household Goods", 115, 88),
        ],
    },
    {
        "name": "Store 3 – Surat", "city": "Surat", "profile": "Busy residential and commercial supermarket",
        "demand": "Variable demand with strong weekend spikes", "daily_tx": (7, 12),
        "weekday": 0.78, "weekend": 2.15,
        "products": [
            ("Amul Gold Milk 1L", "Dairy", 72, 58), ("Britannia Cheese Slices", "Dairy", 145, 112),
            ("Kellogg's Corn Flakes 500g", "Packaged Foods", 210, 165), ("Maggi Noodles 4-Pack", "Packaged Foods", 56, 40),
            ("Coca-Cola 1.25L", "Beverages", 75, 54), ("Paper Boat Aam Panna", "Beverages", 35, 22),
            ("Lays Classic 52g", "Snacks", 20, 12), ("Haldiram Bhujia 200g", "Snacks", 65, 44),
            ("Dove Soap 3-Pack", "Personal Care", 165, 126), ("Colgate Total 150g", "Personal Care", 125, 91),
        ],
    },
]

SETTINGS = {
    "currency": "INR", "timezone": "Asia/Kolkata", "forecast_horizon": "7",
    "max_warehouse_capacity": "50000", "safety_buffer_days": "7",
    "estimated_visitors_per_order": "20", "low_stock_alerts": "true",
    "daily_sales_summary": "true", "anomaly_alerts": "true",
    "two_fa_required": "false", "session_timeout": "30",
    "password_rotation_days": "90", "sessions_today": "200",
}


def clear_data(db):
    # Keep the schema and Alembic revision; clear every application data table.
    for model in (ImportStagingRow, Sale, InventoryLog, DemandForecast, SeasonalPattern,
                  ReorderOrder, ImportJob, ActivityNote, ShopMember, User, Product,
                  Setting, Shop):
        db.query(model).delete(synchronize_session=False)
    db.flush()


def add_store(db, store):
    demand_level = "High" if store["city"] == "Ahmedabad" else "Moderate" if store["city"] == "Rajkot" else "Variable"
    shop = Shop(
        name=store["name"], location=store["city"], profile=store["profile"],
        demand_level=demand_level, demand_description=store["demand"],
    )
    db.add(shop)
    db.flush()

    for role in ROLES:
        slug = store["city"].lower().replace(" ", "")
        email = f"{role.lower().replace(' ', '.')}.{slug}@shom.com"
        user = User(
            shop_id=shop.id, name=f"{role} – {store['city']}", email=email,
            password_hash=get_password_hash(PASSWORD), role=role, status="Active",
        )
        db.add(user)
        db.flush()
        db.add(ShopMember(user_id=user.id, shop_id=shop.id, role=role))

    products = []
    for idx, (name, category, price, cost) in enumerate(store["products"], start=1):
        product = Product(
            shop_id=shop.id, sku=f"{store['city'][:3].upper()}-{idx:04d}",
            name=name, category=category, price=price, cost_price=cost,
            stock=random.randint(120, 260), min_stock=random.randint(20, 45),
            location=f"{store['city']} – Aisle {((idx - 1) % 5) + 1}", season_tag="all-season",
        )
        db.add(product)
        products.append(product)
    db.flush()

    # Ninety days of daily transactions, scaled to the store's stated demand pattern.
    start = (TODAY - timedelta(days=89)).replace(hour=9, minute=0, second=0)
    for day_offset in range(90):
        sale_day = start + timedelta(days=day_offset)
        weekend = sale_day.weekday() >= 5
        multiplier = store["weekend"] if weekend else store["weekday"]
        tx_count = max(1, round(random.randint(*store["daily_tx"]) * multiplier))
        for tx_index in range(tx_count):
            product = random.choice(products)
            qty = random.choices([1, 2, 3, 4, 5, 8], weights=[36, 27, 17, 11, 6, 3])[0]
            sold_at = sale_day + timedelta(minutes=random.randint(0, 720))
            db.add(Sale(
                shop_id=shop.id, product_id=product.id,
                customer_name=random.choice(CUSTOMERS), channel=random.choices(
                    ["In-store", "Online", "Phone order"], weights=[82, 13, 5]
                )[0], quantity=qty, revenue=round(price_for(product) * qty, 2),
                status="Delivered", sale_date=sold_at,
            ))

    db.flush()
    db.add(ActivityNote(content=f"Demo data created for {store['city']}: {store['profile']}. {store['demand']}.", created_by=None))
    return shop


def price_for(product):
    return product.price


def main():
    db = SessionLocal()
    try:
        clear_data(db)
        for key, value in SETTINGS.items():
            db.add(Setting(key=key, value=value))
        shops = [add_store(db, store) for store in STORES]
        db.commit()

        recompute_seasonal_patterns(db)
        result = retrain_all_models(db, horizon=7)
        print("Reset complete.")
        print(f"Shops: {len(shops)} | products: {db.query(Product).count()} | users: {db.query(User).count()} | sales: {db.query(Sale).count()}")
        print(f"Forecast models retrained: {result['products_retrained']}")
        print(f"Shared demo password: {PASSWORD}")
        for store in STORES:
            print(f"{store['name']} — profile: {store['profile']} — demand: {store['demand']}")
            print(f"  login example: admin.{store['city'].lower()}@shom.com")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
