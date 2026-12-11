import { useEffect, useState } from "react";
import "../styles/dashboard.css";
import { api, API_BASE, downloadFile } from "../api/client";

// FIXED: all data live from backend — no hardcoded rows

const REORDER_STYLE = {
  Yes:  { background: "#fee2e2", color: "#b91c1c" },
  Soon: { background: "#fef9c3", color: "#854d0e" },
  No:   { background: "#f0fdf4", color: "#15803d" },
};

const ALERT_STYLE = {
  Stockout: { border: "1px solid #fca5a5", background: "#fff1f2" },
  Overstock: { border: "1px solid #c4b5fd", background: "#faf5ff" },
  Seasonal: { border: "1px solid #fde68a", background: "#fffbeb" },
};

function Inventory() {
  const user = JSON.parse(localStorage.getItem("rf_user") || "null");
  const isAdmin = user?.role === "Admin";
  const [summary,  setSummary]  = useState(null);
  const [rows,     setRows]     = useState([]);
  const [alerts,   setAlerts]   = useState([]);
  const [loading,  setLoading]  = useState(true);
  const [products, setProducts] = useState([]);
  const [showReceive, setShowReceive] = useState(false);
  const [receiving, setReceiving] = useState(false);
  const [receiveErr, setReceiveErr] = useState("");
  const [receiveMsg, setReceiveMsg] = useState("");
  const [importError, setImportError] = useState("");
  const [importMessage, setImportMessage] = useState("");
  const [importing, setImporting] = useState(false);
  const [mappingFile, setMappingFile] = useState(null);
  const [mappingPreview, setMappingPreview] = useState(null);
  const [columnMapping, setColumnMapping] = useState({});
  const [showClearConfirm, setShowClearConfirm] = useState(false);
  const [clearing, setClearing] = useState(false);
  const [receiveForm, setReceiveForm] = useState({
    product_id: "",
    change_qty: "",
    reason: "Stock Received",
  });

  const load = () => {
    setLoading(true);
    Promise.all([
      api.get("/api/inventory/summary"),
      api.get("/api/inventory/stock-by-location"),
      api.get("/api/inventory/alerts"),
      api.get("/api/products"),
    ])
      .then(([s, r, a, p]) => { setSummary(s); setRows(r); setAlerts(a); setProducts(p || []); })
      .catch(() => {})
      .finally(() => setLoading(false));
  };

  useEffect(load, []);

  const handleReceive = async (event) => {
    event.preventDefault();
    setReceiveErr("");
    setReceiveMsg("");
    setReceiving(true);
    try {
      await api.post("/api/inventory/adjust", {
        product_id: Number(receiveForm.product_id),
        change_qty: Number(receiveForm.change_qty),
        reason: receiveForm.reason.trim() || "Stock Received",
      });
      setReceiveMsg("Inventory quantity updated.");
      setReceiveForm({ product_id: "", change_qty: "", reason: "Stock Received" });
      setShowReceive(false);
      load();
    } catch (err) {
      setReceiveErr(err.message || "Could not update inventory.");
    } finally {
      setReceiving(false);
    }
  };

  const handleInventoryTemplate = () =>
    downloadFile("/api/imports/inventory-template", "retail_inventory_template.csv");

  const handleInventoryImport = async (event) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;

    setImportError("");
    setImportMessage("");
    try {
      const form = new FormData();
      form.append("file", file);
      const token = localStorage.getItem("rf_token");
      const response = await fetch(`${API_BASE}/api/imports/inventory-preview`, {
        method: "POST",
        headers: token ? { Authorization: `Bearer ${token}` } : {},
        body: form,
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        const detail = data.detail;
        throw new Error(typeof detail === "object" ? detail.message : detail || "Inventory import failed.");
      }
      setMappingFile(file);
      setMappingPreview(data);
      setColumnMapping({});
    } catch (err) {
      setImportError(err.message || "Inventory import failed.");
    }
  };

  const confirmInventoryImport = async () => {
    if (!mappingFile || !columnMapping.product_name || !columnMapping.quantity) {
      setImportError("Map Product Name and Quantity before importing.");
      return;
    }

    setImportError("");
    setImportMessage("");
    setImporting(true);
    try {
      const form = new FormData();
      form.append("file", mappingFile);
      form.append("mapping_json", JSON.stringify(columnMapping));
      const token = localStorage.getItem("rf_token");
      const response = await fetch(`${API_BASE}/api/imports/inventory-upload`, {
        method: "POST",
        headers: token ? { Authorization: `Bearer ${token}` } : {},
        body: form,
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        const detail = data.detail;
        throw new Error(typeof detail === "object" ? detail.message : detail || "Inventory import failed.");
      }
      setImportMessage(`Import #${data.id}: ${data.accepted} accepted, ${data.rejected} rejected.`);
      setMappingPreview(null);
      setMappingFile(null);
      setColumnMapping({});
      load();
    } catch (err) {
      setImportError(err.message || "Inventory import failed.");
    } finally {
      setImporting(false);
    }
  };

  const clearStoreData = async () => {
    setClearing(true);
    setImportError("");
    setImportMessage("");
    try {
      await api.delete("/api/inventory/clear-store-data");
      setShowClearConfirm(false);
      setImportMessage("Store inventory, sales, and import data was cleared.");
      load();
    } catch (err) {
      setImportError(err.message || "Could not clear store data.");
    } finally {
      setClearing(false);
    }
  };

  return (
    <div className="dashboard page-shell">
      {/* ── Header ─────────────────────────────── */}
      <div className="page-header">
        <div>
          <h2>Inventory</h2>
          <p className="topbar-subtitle">Stock coverage and reorder priorities</p>
        </div>
        <button className="page-action" onClick={handleInventoryTemplate}>
          Download Template
        </button>
        <label className="page-action" style={{ cursor: importing ? "wait" : "pointer" }}>
          {importing ? "Importing..." : "Import CSV / Excel"}
          <input
            type="file"
            accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            onChange={handleInventoryImport}
            disabled={importing}
            style={{ display: "none" }}
          />
        </label>
        <button className="page-action" onClick={() => setShowReceive(true)}>
          Add Inventory
        </button>
        {isAdmin && (
          <button
            className="page-action"
            style={{ background: "#b91c1c" }}
            onClick={() => setShowClearConfirm(true)}
          >
            Clear Store Data
          </button>
        )}
      </div>

      {importError && <p style={{ color: "#ef4444", fontSize: 13, marginBottom: 12 }}>{importError}</p>}
      {importMessage && <p style={{ color: "#15803d", fontSize: 13, marginBottom: 12 }}>{importMessage}</p>}

      {showClearConfirm && (
        <div className="page-form-overlay">
          <div className="page-form-modal" style={{ maxWidth: 520 }}>
            <div className="page-form-header">
              <h3>Clear Store Data?</h3>
              <button
                className="page-form-close"
                onClick={() => setShowClearConfirm(false)}
              >
                Cancel
              </button>
            </div>
            <p className="page-form-description">
              This permanently removes products, sales, inventory logs, forecasts,
              reorder records, and import history. Users and shop settings are kept.
            </p>
            <div style={{ display: "flex", justifyContent: "flex-end", gap: 10, marginTop: 18 }}>
              <button
                className="page-action"
                type="button"
                onClick={() => setShowClearConfirm(false)}
                disabled={clearing}
                style={{ background: "#64748b" }}
              >
                Keep Data
              </button>
              <button
                className="page-action"
                type="button"
                onClick={clearStoreData}
                disabled={clearing}
                style={{ background: "#b91c1c" }}
              >
                {clearing ? "Clearing..." : "Yes, Clear Store Data"}
              </button>
            </div>
          </div>
        </div>
      )}

      {mappingPreview && (
        <div className="page-form-overlay">
          <div className="page-form-modal" style={{ maxWidth: 760, maxHeight: "90vh", overflowY: "auto" }}>
            <div className="page-form-header">
              <h3>Map Inventory Columns</h3>
              <button
                className="page-form-close"
                onClick={() => {
                  setMappingPreview(null);
                  setMappingFile(null);
                  setColumnMapping({});
                }}
              >
                Close
              </button>
            </div>
            <p className="page-form-description">
              Match each RetailForecaster field to a column in {mappingPreview.filename}.
            </p>
            <form className="page-form-body" onSubmit={(event) => { event.preventDefault(); confirmInventoryImport(); }}>
              {mappingPreview.target_fields.map((field) => (
                <label key={field.key} className="page-form-field">
                  <span>{field.label}{field.required ? " *" : ""}</span>
                  <select
                    value={columnMapping[field.key] || ""}
                    onChange={(event) =>
                      setColumnMapping((current) => ({
                        ...current,
                        [field.key]: event.target.value,
                      }))
                    }
                    required={field.required}
                    style={{ padding: "10px 12px", border: "1px solid #cbd5e1", borderRadius: 8 }}
                  >
                    <option value="">Do not map</option>
                    {mappingPreview.headers.map((header) => (
                      <option key={header} value={header}>{header}</option>
                    ))}
                  </select>
                </label>
              ))}

              <div style={{ gridColumn: "1 / -1", overflowX: "auto" }}>
                <table className="table-clean">
                  <thead>
                    <tr>{mappingPreview.headers.map((header) => <th key={header}>{header}</th>)}</tr>
                  </thead>
                  <tbody>
                    {mappingPreview.sample_rows.map((row, index) => (
                      <tr key={index}>
                        {mappingPreview.headers.map((header) => <td key={header}>{row[header]}</td>)}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {importError && <p style={{ color: "#ef4444", gridColumn: "1 / -1" }}>{importError}</p>}
              <button
                type="button"
                className="page-action"
                onClick={confirmInventoryImport}
                disabled={importing}
                style={{ gridColumn: "1 / -1" }}
              >
                {importing ? "Importing..." : "Import Inventory"}
              </button>
            </form>
          </div>
        </div>
      )}

      {showReceive && (
        <div className="page-form-overlay">
          <div className="page-form-modal">
            <div className="page-form-header">
              <h3>Add Inventory</h3>
              <button className="page-form-close" onClick={() => setShowReceive(false)}>Close</button>
            </div>
            <form className="page-form-body" onSubmit={handleReceive}>
              <label className="page-form-field">
                <span>Product *</span>
                <select
                  value={receiveForm.product_id}
                  onChange={(event) => setReceiveForm((f) => ({ ...f, product_id: event.target.value }))}
                  required
                  style={{ padding: "10px 12px", border: "1px solid #cbd5e1", borderRadius: 8 }}
                >
                  <option value="">Select product</option>
                  {products.map((product) => (
                    <option key={product.id} value={product.id}>
                      {product.name} (current: {product.stock})
                    </option>
                  ))}
                </select>
              </label>
              <label className="page-form-field">
                <span>Quantity to Add *</span>
                <input
                  type="number"
                  min="1"
                  value={receiveForm.change_qty}
                  onChange={(event) => setReceiveForm((f) => ({ ...f, change_qty: event.target.value }))}
                  required
                />
              </label>
              <label className="page-form-field">
                <span>Reason *</span>
                <select
                  value={receiveForm.reason}
                  onChange={(event) => setReceiveForm((f) => ({ ...f, reason: event.target.value }))}
                  style={{ padding: "10px 12px", border: "1px solid #cbd5e1", borderRadius: 8 }}
                >
                  <option>Stock Received</option>
                  <option>Purchase Order</option>
                  <option>Opening Stock</option>
                  <option>Stock Correction</option>
                </select>
              </label>
              {receiveErr && <p style={{ color: "#ef4444", fontSize: 13 }}>{receiveErr}</p>}
              {receiveMsg && <p style={{ color: "#15803d", fontSize: 13 }}>{receiveMsg}</p>}
              <button className="page-action" type="submit" disabled={receiving}>
                {receiving ? "Adding..." : "Add Inventory"}
              </button>
            </form>
          </div>
        </div>
      )}

      {/* ── KPI Cards ──────────────────────────── */}
      <p className="section-label">Overview</p>
      <div className="kpi-grid page-kpi-grid">
        <div className="kpi-card">
          <h4>Total Units</h4>
          <strong>{loading ? "—" : summary?.total_units?.toLocaleString() ?? "—"}</strong>
        </div>
        <div className="kpi-card">
          <h4>Days of Cover</h4>
          <strong>{loading ? "—" : summary?.days_of_cover ?? "—"}</strong>
        </div>
        <div className="kpi-card">
          <h4>Reorder Required</h4>
          <strong className={summary?.reorder_required_skus > 0 ? "warning-text" : ""}>
            {loading ? "—" : `${summary?.reorder_required_skus ?? 0} SKUs`}
          </strong>
        </div>
        <div className="kpi-card">
          <h4>Warehouse Fill</h4>
          <strong>{loading ? "—" : `${summary?.warehouse_fill_pct ?? "—"}%`}</strong>
        </div>
      </div>

      {/* ── Main Grid ──────────────────────────── */}
      <p className="section-label">Inventory Insights</p>
      <div className="page-grid">
        {/* Stock by Location */}
        <div className="card">
          <h3>Stock by Location</h3>
          {loading ? (
            <p style={{ color: "#9ca3af", fontSize: 13, marginTop: 8 }}>Loading…</p>
          ) : (
            <table className="table-clean" style={{ marginTop: 10 }}>
              <thead>
                <tr>
                  <th>Item</th>
                  <th>Location</th>
                  <th>On Hand</th>
                  <th>Days Left</th>
                  <th>Reorder</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((item, i) => {
                  const st = REORDER_STYLE[item.reorder_status] || {};
                  return (
                    <tr key={i} title={item.tooltip || ""}>
                      <td>{item.item}</td>
                      <td>{item.location}</td>
                      <td>{item.on_hand}</td>
                      <td style={{ color: item.days_of_stock_remaining < 15 ? "#dc2626" : "#475569" }}>
                        {item.days_of_stock_remaining != null
                          ? `${Math.round(item.days_of_stock_remaining)}d`
                          : "—"}
                      </td>
                      <td>
                        <span style={{
                          ...st, padding: "3px 10px",
                          borderRadius: 999, fontSize: 12, fontWeight: 700,
                        }}>
                          {item.reorder_status}
                        </span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </div>

        {/* Inventory Alerts */}
        <div className="card">
          <h3>Inventory Alerts</h3>
          {loading && <p style={{ color: "#9ca3af", fontSize: 13, marginTop: 8 }}>Loading…</p>}
          {!loading && alerts.length === 0 && (
            <p style={{ color: "#6b7280", fontSize: 13, marginTop: 8 }}>✅ All stock levels healthy.</p>
          )}
          {alerts.map((a, i) => (
            <div
              key={i}
              style={{
                ...(ALERT_STYLE[a.alert_type] || {}),
                borderRadius: 8, padding: "10px 12px", marginTop: 10,
              }}
            >
              <strong style={{ fontSize: 13 }}>{a.product}</strong>
              <p style={{ fontSize: 12, color: "#475569", marginTop: 3 }}>{a.message}</p>
              {a.predicted_stockout_date && (
                <p style={{ fontSize: 11, color: "#9ca3af", marginTop: 2 }}>
                  Stockout: {a.predicted_stockout_date}
                </p>
              )}
            </div>
          ))}
        </div>
      </div>

    </div>
  );
}

export default Inventory;
