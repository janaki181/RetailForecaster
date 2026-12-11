import os
from dotenv import load_dotenv
from sqlalchemy import create_engine, text, event
from sqlalchemy.orm import with_loader_criteria
from sqlalchemy.engine.url import make_url
from sqlalchemy.orm import sessionmaker, declarative_base

load_dotenv()

# FIXED: removed accidental "DATABASE_URL=" prefix from default value
DATABASE_URL = os.getenv("DATABASE_URL")


# def ensure_database_exists(db_url: str) -> None:
#     url = make_url(db_url)

#     # Only applies to PostgreSQL URLs.
#     if url.get_backend_name() != "postgresql":
#         return

#     db_name = url.database
#     if not db_name:
#         return

#     admin_url = url.set(database="postgres")
#     admin_engine = create_engine(admin_url, future=True, isolation_level="AUTOCOMMIT")

#     try:
#         with admin_engine.connect() as conn:
#             exists = conn.execute(
#                 text("SELECT 1 FROM pg_database WHERE datname = :name"),
#                 {"name": db_name},
#             ).scalar()

#             if not exists:
#                 safe_db_name = db_name.replace('"', '""')
#                 conn.execute(text(f'CREATE DATABASE "{safe_db_name}"'))
#     finally:
#         admin_engine.dispose()


# ensure_database_exists(DATABASE_URL)

engine = create_engine(DATABASE_URL, future=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


@event.listens_for(SessionLocal.class_, "do_orm_execute")
def _scope_shop_reads(execute_state):
    shop_id = execute_state.session.info.get("shop_id")
    if shop_id is None or not execute_state.is_select:
        return
    from models import Product, Sale, InventoryLog, DemandForecast, SeasonalPattern, ReorderOrder, User

    execute_state.statement = execute_state.statement.options(
        with_loader_criteria(Product, lambda model: model.shop_id == shop_id, include_aliases=True),
        with_loader_criteria(Sale, lambda model: model.shop_id == shop_id, include_aliases=True),
        with_loader_criteria(InventoryLog, lambda model: model.shop_id == shop_id, include_aliases=True),
        with_loader_criteria(DemandForecast, lambda model: model.shop_id == shop_id, include_aliases=True),
        with_loader_criteria(SeasonalPattern, lambda model: model.shop_id == shop_id, include_aliases=True),
        with_loader_criteria(ReorderOrder, lambda model: model.shop_id == shop_id, include_aliases=True),
        with_loader_criteria(User, lambda model: model.shop_id == shop_id, include_aliases=True),
    )


@event.listens_for(SessionLocal.class_, "before_flush")
def _assign_shop_to_new_products(session, flush_context, instances):
    shop_id = session.info.get("shop_id")
    from models import Product, Sale, InventoryLog, DemandForecast, SeasonalPattern, ReorderOrder, User
    for obj in session.new:
        if getattr(obj, "shop_id", None) is not None:
            continue
        if isinstance(obj, User):
            obj.shop_id = shop_id
        elif isinstance(obj, Product):
            obj.shop_id = shop_id
        elif isinstance(obj, (Sale, InventoryLog, DemandForecast, SeasonalPattern, ReorderOrder)):
            product = getattr(obj, "product", None)
            product_shop_id = getattr(product, "shop_id", None)
            if product_shop_id is None and obj.product_id:
                product_shop_id = session.connection().execute(
                    text("SELECT shop_id FROM products WHERE id = :product_id"),
                    {"product_id": obj.product_id},
                ).scalar()
            obj.shop_id = product_shop_id or shop_id


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
