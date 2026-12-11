from datetime import date, timedelta
from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from database import get_db
from models import Sale, Product, DemandForecast
from auth import get_current_user
from ml.reorder_engine import reorder_recommendations

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/readiness")
def readiness(db: Session = Depends(get_db), user=Depends(get_current_user)):
    product_count = db.query(Product).count()
    sale_count = db.query(Sale).count()
    has_data = product_count > 0 or sale_count > 0
    return {
        "has_data": has_data,
        "product_count": product_count,
        "sale_count": sale_count,
        "message": None if has_data else "Add products or record inventory before opening the dashboard.",
    }


def _pct(cur: float, prev: float):
    if prev == 0:
        return None
    return ((cur - prev) / prev) * 100


def _as_date(value):
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value))


@router.get("/summary")
def summary(db: Session = Depends(get_db), _=Depends(get_current_user)):
    latest_sale_dt = db.query(func.max(func.date(Sale.sale_date))).scalar()
    if not latest_sale_dt:
        return {
            "today_revenue": 0.0,
            "today_revenue_change_pct": 0.0,
            "units_sold_today": 0,
            "units_sold_change_pct": 0.0,
            "low_stock_items": int(db.query(func.count(Product.id)).filter(Product.stock < Product.min_stock).scalar() or 0),
            "monthly_revenue": 0.0,
            "monthly_revenue_change_pct": 0.0,
        }

    today = _as_date(latest_sale_dt)
    yday = today - timedelta(days=1)
    this_month = today.replace(day=1)
    prev_month_end = this_month - timedelta(days=1)
    prev_month_start = prev_month_end.replace(day=1)

    tr = db.query(func.coalesce(func.sum(Sale.revenue), 0.0)).filter(func.date(Sale.sale_date) == today).scalar() or 0.0
    yr = db.query(func.coalesce(func.sum(Sale.revenue), 0.0)).filter(func.date(Sale.sale_date) == yday).scalar() or 0.0
    tu = db.query(func.coalesce(func.sum(Sale.quantity), 0)).filter(func.date(Sale.sale_date) == today).scalar() or 0
    yu = db.query(func.coalesce(func.sum(Sale.quantity), 0)).filter(func.date(Sale.sale_date) == yday).scalar() or 0
    low = db.query(func.count(Product.id)).filter(Product.stock < Product.min_stock).scalar() or 0
    mr = db.query(func.coalesce(func.sum(Sale.revenue), 0.0)).filter(func.date(Sale.sale_date) >= this_month).scalar() or 0.0
    pmr = db.query(func.coalesce(func.sum(Sale.revenue), 0.0)).filter(func.date(Sale.sale_date) >= prev_month_start, func.date(Sale.sale_date) <= prev_month_end).scalar() or 0.0

    return {
        "today_revenue": float(tr),
        "today_revenue_change_pct": _pct(float(tr), float(yr)),
        "units_sold_today": int(tu),
        "units_sold_change_pct": _pct(float(tu), float(yu)),
        "low_stock_items": int(low),
        "monthly_revenue": float(mr),
        "monthly_revenue_change_pct": _pct(float(mr), float(pmr)),
    }


@router.get("/sales-trend")
def sales_trend(db: Session = Depends(get_db), _=Depends(get_current_user)):
    latest_sale_dt = db.query(func.max(func.date(Sale.sale_date))).scalar()
    anchor = _as_date(latest_sale_dt) if latest_sale_dt else date.today()
    history_days = 23
    forecast_days = 7
    start = anchor - timedelta(days=history_days - 1)
    labels = [start + timedelta(days=i) for i in range(history_days + forecast_days)]
    actual = []
    forecast = []
    for d in labels:
        ar = db.query(func.coalesce(func.sum(Sale.revenue), 0.0)).filter(func.date(Sale.sale_date) == d).scalar() or 0.0

        if d > anchor:
            fr = (
                db.query(func.coalesce(func.sum(DemandForecast.predicted_qty * Product.price), 0.0))
                .join(Product, Product.id == DemandForecast.product_id)
                .filter(DemandForecast.forecast_date == d)
                .scalar()
                or 0.0
            )
            forecast.append(float(fr))
            actual.append(None)
        else:
            actual.append(float(ar))
            forecast.append(None)

    return {"labels": [str(d) for d in labels], "actual_values": actual, "forecast_values": forecast}


@router.get("/category-performance")
def category_performance(db: Session = Depends(get_db), _=Depends(get_current_user)):
    rows = (
        db.query(Product.category, func.coalesce(func.sum(Sale.revenue), 0.0).label("rev"))
        .join(Sale, Sale.product_id == Product.id)
        .group_by(Product.category)
        .all()
    )
    total = sum(float(r.rev) for r in rows) or 1.0
    return [{"category": r.category, "revenue_pct": round((float(r.rev) / total) * 100, 2)} for r in rows]


@router.get("/demand-alerts")
def demand_alerts(db: Session = Depends(get_db), _=Depends(get_current_user)):
    recs = reorder_recommendations(db)
    urgent = [r for r in recs if r["urgency"] in ["Critical", "High", "Medium"]]
    urgent.sort(key=lambda x: {"Critical": 0, "High": 1, "Medium": 2}.get(x["urgency"], 9))
    out = []
    for r in urgent[:3]:
        if r["days_of_stock_remaining"] is not None:
            msg = f"Stockout predicted in {int(r['days_of_stock_remaining'])} days, reorder {r['reorder_qty_recommended']} units"
        else:
            msg = "Demand signal unavailable due to insufficient data"
        out.append({"product": r["name"], "alert": msg, "urgency": r["urgency"]})
    return out


@router.get("/weekly-demand")
def weekly_demand(db: Session = Depends(get_db), _=Depends(get_current_user)):
    """Return the model's total and per-product unit forecast for the next 7 days."""
    start = date.today() + timedelta(days=1)
    end = start + timedelta(days=6)
    rows = (
        db.query(
            Product.id,
            Product.name,
            Product.stock,
            func.coalesce(func.sum(DemandForecast.predicted_qty), 0.0).label("predicted_units"),
        )
        .join(DemandForecast, DemandForecast.product_id == Product.id)
        .filter(DemandForecast.forecast_date >= start, DemandForecast.forecast_date <= end)
        .group_by(Product.id, Product.name, Product.stock)
        .order_by(func.sum(DemandForecast.predicted_qty).desc())
        .all()
    )
    products = [
        {
            "product_id": row.id,
            "product": row.name,
            "predicted_units": round(float(row.predicted_units), 1),
            "current_stock": row.stock,
            "needs_restock": float(row.predicted_units) > row.stock,
        }
        for row in rows
    ]
    return {
        "start_date": str(start),
        "end_date": str(end),
        "total_units": round(sum(item["predicted_units"] for item in products), 1),
        "products": products,
    }
