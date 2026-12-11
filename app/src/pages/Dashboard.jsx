import "../styles/dashboard.css";
import { useEffect, useMemo, useState } from "react";

import Topbar from "../components/dashboard/Topbar";
import KPIGrid from "../components/dashboard/KPIGrid";
import SalesChart from "../components/dashboard/SalesChart";
import CategoryChart from "../components/dashboard/CategoryChart";
import ProductTable from "../components/dashboard/ProductTable";
import WeeklyDemand from "../components/dashboard/WeeklyDemand";
import Footer from "../components/Footer";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";

function Dashboard() {
  const navigate = useNavigate();
  const [summary, setSummary] = useState(null);
  const [salesTrend, setSalesTrend] = useState({ labels: [], actual_values: [], forecast_values: [] });
  const [categories, setCategories] = useState([]);
  const [weeklyDemand, setWeeklyDemand] = useState(null);
  const [forecastLoading, setForecastLoading] = useState(true);
  const [topProducts, setTopProducts] = useState([]);
  const [readiness, setReadiness] = useState(null);

  useEffect(() => {
    let isMounted = true;

    async function loadDashboard() {
      try {
        const [summaryData, salesTrendData, categoryData, weeklyDemandData, topData, readinessData] = await Promise.all([
          api.get("/api/dashboard/summary"),
          api.get("/api/dashboard/sales-trend"),
          api.get("/api/dashboard/category-performance"),
          api.get("/api/dashboard/weekly-demand"),
          api.get("/api/products/top-performing"),
          api.get("/api/dashboard/readiness"),
        ]);

        if (!isMounted) {
          return;
        }

        setSummary(summaryData);
        setSalesTrend(salesTrendData || { labels: [], actual_values: [], forecast_values: [] });
        setCategories(categoryData || []);
        setWeeklyDemand(weeklyDemandData || null);
        setReadiness(readinessData);
        setTopProducts(
          (topData || []).slice(0, 5).map((item) => ({
            name: item.name,
            units: item.forecast_next_7d ?? 0,
            revenue: `${item.trend_7d_pct ?? 0}%`,
          }))
        );
      } catch (_err) {
        if (!isMounted) {
          return;
        }
        setSummary(null);
      } finally {
        if (isMounted) setForecastLoading(false);
      }
    }

    loadDashboard();
    return () => {
      isMounted = false;
    };
  }, []);

  const kpis = useMemo(() => {
    if (!summary) {
      return [];
    }
    return [
      {
        title: "Today's Revenue",
        value: `Rs ${Number(summary.today_revenue || 0).toLocaleString()}`,
        change:
          summary.today_revenue_change_pct == null
            ? null
            : `${summary.today_revenue_change_pct.toFixed(1)}%`,
      },
      {
        title: "Units Sold",
        value: `${summary.units_sold_today || 0}`,
        change:
          summary.units_sold_change_pct == null
            ? null
            : `${summary.units_sold_change_pct.toFixed(1)}%`,
      },
      {
        title: "Low Stock Items",
        value: `${summary.low_stock_items || 0}`,
        warning: (summary.low_stock_items || 0) > 0,
      },
      {
        title: "Monthly Revenue",
        value: `Rs ${Number(summary.monthly_revenue || 0).toLocaleString()}`,
        change:
          summary.monthly_revenue_change_pct == null
            ? null
            : `${summary.monthly_revenue_change_pct.toFixed(1)}%`,
      },
    ];
  }, [summary]);

  return (
    <>
      <div className="dashboard page-shell">
        <Topbar />

        {readiness && !readiness.has_data && (
          <div className="card" style={{ marginBottom: 18, border: "1px solid #c4b5fd", background: "#faf5ff" }}>
            <h3>Start with your real shop data</h3>
            <p style={{ color: "#475569", fontSize: 13, margin: "8px 0 14px" }}>
              No products or sales are recorded yet. Add inventory or enter a sale before using forecasts.
            </p>
            <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
              <button className="page-action" onClick={() => navigate("/products")}>Add Products</button>
              <button className="page-action" onClick={() => navigate("/inventory")}>Add Inventory</button>
              <button className="page-action" onClick={() => navigate("/sales")}>Record Sale</button>
            </div>
          </div>
        )}

        <p className="section-label">Overview</p>
        <KPIGrid kpis={kpis} />

        <p className="section-label">Demand Forecast</p>
        <div className="chart-row">
          <SalesChart
            labels={salesTrend.labels || []}
            actualValues={salesTrend.actual_values || []}
            forecastValues={salesTrend.forecast_values || []}
          />
          <CategoryChart categories={categories} />
        </div>

        <p className="section-label">Intelligence</p>
        <div className="bottom-row">
          <ProductTable topProducts={topProducts} />
          <WeeklyDemand forecast={weeklyDemand} loading={forecastLoading} />
        </div>
      </div>

    </>
  );
}

export default Dashboard;
