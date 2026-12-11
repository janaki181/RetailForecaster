function WeeklyDemand({ forecast, loading }) {
  const total = Number(forecast?.total_units || 0);
  const products = forecast?.products || [];
  const restockAlerts = products.filter((item) => item.needs_restock);

  return (
    <div className="card">
      <h3>Forecast Based Restock Alerts</h3>
      <p style={{ color: "#6b7280", fontSize: 13, marginTop: 5 }}>
        Next 7-day demand forecast
      </p>

      {loading ? (
        <p style={{ color: "#9ca3af", fontSize: 13, marginTop: 14 }}>Calculating forecast…</p>
      ) : (
        <>
          <div style={{ fontSize: 34, fontWeight: 750, color: "#0f172a", marginTop: 14 }}>
            {Math.round(total).toLocaleString()} <span style={{ fontSize: 16, fontWeight: 500 }}>units</span>
          </div>
          <p style={{ color: "#6b7280", fontSize: 12, marginTop: 2 }}>
            {forecast?.start_date && forecast?.end_date
              ? `${forecast.start_date} to ${forecast.end_date}`
              : "Across all products"}
          </p>

          {restockAlerts.length > 0 ? (
            <div style={{ marginTop: 14 }}>
              {restockAlerts.map((item) => (
                <div key={item.product_id} style={{ padding: "9px 10px", borderTop: "1px solid #f1f5f9", fontSize: 13 }}>
                  <strong style={{ color: "#334155" }}>
                    Restock {item.product}: next 7-day requirement based on forecast is {Math.round(item.predicted_units)} units.
                  </strong>
                </div>
              ))}
            </div>
          ) : (
            <p style={{ color: "#6b7280", fontSize: 13, marginTop: 12 }}>
              {products.length > 0
                ? "Current stock covers the forecasted demand for the next 7 days."
                : "No upcoming model forecast is available yet."}
            </p>
          )}
        </>
      )}
    </div>
  );
}

export default WeeklyDemand;
