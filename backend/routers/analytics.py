from datetime import date, timedelta
from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from database import get_db
from models import Sale, DemandForecast, Product, SeasonalPattern, Setting
from auth import get_current_user
from channel_utils import normalize_channel
from ml.llm_insights import generate_performance_highlights, generate_recommended_actions
from ml.reorder_engine import reorder_recommendations
from ml.seasonal_detector import upcoming_seasonal_forecast

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


@router.get("/summary")
def summary(db: Session = Depends(get_db), _=Depends(get_current_user)):
    today = date.today()
    last7 = today - timedelta(days=6)
    last30 = today - timedelta(days=29)
    orders7 = db.query(func.count(Sale.id)).filter(func.date(Sale.sale_date) >= last7).scalar() or 0
    orders30 = db.query(func.count(Sale.id)).filter(func.date(Sale.sale_date) >= last30).scalar() or 0
    units30 = db.query(func.coalesce(func.sum(Sale.quantity), 0)).filter(func.date(Sale.sale_date) >= last30).scalar() or 0
    avg_conf = (
        db.query(func.avg(DemandForecast.confidence_score))
        .filter(DemandForecast.forecast_date >= today, DemandForecast.forecast_date <= today + timedelta(days=7))
        .scalar()
    )
    conf_pct = round(max(0.0, float(avg_conf)) * 100, 2) if avg_conf is not None else None

    total_customers = db.query(func.count(func.distinct(Sale.customer_name))).filter(func.date(Sale.sale_date) >= last30).scalar() or 0
    returning = (
        db.query(func.count())
        .select_from(
            db.query(Sale.customer_name)
            .filter(func.date(Sale.sale_date) >= last30)
            .group_by(Sale.customer_name)
            .having(func.count(Sale.id) > 1)
            .subquery()
        )
        .scalar()
    ) or 0
    returning_pct = round((returning / total_customers) * 100, 2) if total_customers else 0.0

    return {
        "orders_7d": int(orders7),
        "avg_units_per_order_30d": round(float(units30) / orders30, 2) if orders30 else 0.0,
        "forecast_confidence_pct": conf_pct,
        "repeat_customers_pct_30d": returning_pct,
    }


@router.get("/performance-highlights")
def performance_highlights(db: Session = Depends(get_db), _=Depends(get_current_user)):
    cat = (
        db.query(Product.category, func.coalesce(func.sum(Sale.revenue), 0.0))
        .join(Sale, Sale.product_id == Product.id)
        .group_by(Product.category)
        .all()
    )
    raw_channels = db.query(Sale.channel, func.coalesce(func.sum(Sale.revenue), 0.0)).group_by(Sale.channel).all()
    channel_revenue = {}
    for channel, revenue in raw_channels:
        label = normalize_channel(channel)
        channel_revenue[label] = channel_revenue.get(label, 0.0) + float(revenue)
    chan = sorted(channel_revenue.items())
    conf = db.query(func.avg(DemandForecast.confidence_score)).scalar()
    patterns = db.query(func.count(SeasonalPattern.id)).scalar() or 0
    summary_text = (
        f"Category revenue={cat}; Channel revenue={chan}; "
        f"AvgForecastConfidence={conf}; SeasonalPatterns={patterns}"
    )
    return {"highlights": generate_performance_highlights(summary_text)}


@router.get("/recommended-actions")
def recommended_actions(db: Session = Depends(get_db), _=Depends(get_current_user)):
    recs = reorder_recommendations(db)
    return {"actions": generate_recommended_actions(str(recs[:15]))}


@router.get("/seasonal-forecast")
def seasonal_forecast(db: Session = Depends(get_db), _=Depends(get_current_user)):
    return upcoming_seasonal_forecast(db)
