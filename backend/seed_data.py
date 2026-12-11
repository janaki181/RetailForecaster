import random
from datetime import datetime, timedelta

from database import SessionLocal, engine
from models import Base, Product, Sale, User, Setting, InventoryLog, Shop, ShopMember
from auth import get_password_hash


PRODUCTS = [
    ("Denim Jeans", "Clothing", "all-season"),
    ("Basic T-Shirt", "Clothing", "all-season"),
    ("Classic Shirt", "Clothing", "all-season"),
    ("Black Leggings", "Clothing", "all-season"),
    ("Daily Sneakers", "Footwear", "all-season"),
    ("Woolen Jacket", "Clothing", "winter"),
    ("Thermal Wear Set", "Clothing", "winter"),
    ("Winter Boots", "Footwear", "winter"),
    ("Knit Sweater", "Clothing", "winter"),
    ("Cotton Kurti", "Clothing", "summer"),
    ("Linen Shorts", "Clothing", "summer"),
    ("Kids Summer Set", "Kids", "summer"),
    ("Open Sandals", "Footwear", "summer"),
    ("Ethnic Wear Set", "Clothing", "festive"),
    ("Formal Blazer", "Clothing", "festive"),
    ("Gift Accessory Box", "Accessories", "festive"),
    ("Party Heels", "Footwear", "festive"),
    ("Raincoat", "Clothing", "monsoon"),
    ("Waterproof Boots", "Footwear", "monsoon"),
    ("Indoor Slippers", "Home", "monsoon"),
]


def _season_factor(day: datetime, tag: str) -> float:
    month = day.month
    factor = 1.0
    if day.weekday() in [5, 6]:
        factor *= random.uniform(1.2, 1.3)

    if tag == "summer" and month in [4, 5, 6]:
        factor *= random.uniform(1.4, 1.8)
    if tag == "winter" and month in [10, 11, 12, 1, 2]:
        factor *= random.uniform(1.4, 1.9)
    if tag == "monsoon" and month in [7, 8, 9]:
        factor *= random.uniform(1.4, 1.8)
    if tag == "festive" and month in [10, 11, 12, 1]:
        factor *= random.uniform(1.6, 2.2)

    if month in [10, 11]:
        factor *= random.uniform(1.1, 1.4)
    if month == 12:
        factor *= random.uniform(1.1, 1.3)

    return factor


def run_seed():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()

    default_shop = db.query(Shop).filter(Shop.name == "Default Store").first()
    if not default_shop:
        default_shop = db.query(Shop).order_by(Shop.id.asc()).first()
    if not default_shop:
        default_shop = Shop(name="Default Store")
        db.add(default_shop)
        db.flush()

    for user in db.query(User).all():
        membership = db.query(ShopMember).filter(ShopMember.user_id == user.id).first()
        if not membership:
            user.shop_id = default_shop.id
            db.add(ShopMember(user_id=user.id, shop_id=default_shop.id, role=user.role))
    db.commit()

    if db.query(User).count() == 0:
        users = [
            User(name="Admin User", email="admin@retail.com", password_hash=get_password_hash("admin123"), shop_id=default_shop.id, role="Admin", status="Active"),
            User(name="Store Manager", email="manager@retail.com", password_hash=get_password_hash("manager123"), shop_id=default_shop.id, role="Store Manager", status="Active"),
            User(name="Sales Associate", email="sales@retail.com", password_hash=get_password_hash("sales123"), shop_id=default_shop.id, role="Sales Associate", status="Active"),
            User(name="Analyst", email="analyst@retail.com", password_hash=get_password_hash("analyst123"), shop_id=default_shop.id, role="Analyst", status="Active"),
        ]
        db.add_all(users)
        db.flush()
        for user in users:
            db.add(ShopMember(user_id=user.id, shop_id=default_shop.id, role=user.role))
        db.commit()

    default_settings = {
        "currency": "INR",
        "timezone": "Asia/Kolkata",
        "forecast_horizon": "7",
        "max_warehouse_capacity": "50000",
        "safety_buffer_days": "7",
        "estimated_visitors_per_order": "20",
        "low_stock_alerts": "true",
        "daily_sales_summary": "true",
        "anomaly_alerts": "true",
        "two_fa_required": "true",
        "session_timeout": "30",
        "password_rotation_days": "90",
        "sessions_today": "200",
    }
    for k, v in default_settings.items():
        if not db.query(Setting).filter(Setting.key == k).first():
            db.add(Setting(key=k, value=v))

    db.commit()
    db.close()


if __name__ == "__main__":
    run_seed()
