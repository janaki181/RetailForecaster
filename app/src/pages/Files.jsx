import { useEffect, useState } from "react";
import "../styles/dashboard.css";
import { api, API_BASE } from "../api/client";

function formatBytes(bytes) {
  if (!bytes) return "0 KB";
  if (bytes < 1024 * 1024) return `${Math.ceil(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function Files() {
  const [files, setFiles] = useState([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [deleteId, setDeleteId] = useState(null);
  const [deleting, setDeleting] = useState(false);

  const load = () => {
    setLoading(true);
    api.get("/api/imports/files")
      .then((items) => setFiles(items || []))
      .catch((err) => setError(err.message || "Could not load files"))
      .finally(() => setLoading(false));
  };

  useEffect(load, []);

  const uploadFile = async (event) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;

    setError("");
    setMessage("");
    setUploading(true);
    try {
      const form = new FormData();
      form.append("file", file);
      const token = localStorage.getItem("rf_token");
      const response = await fetch(`${API_BASE}/api/imports/files/upload`, {
        method: "POST",
        headers: token ? { Authorization: `Bearer ${token}` } : {},
        body: form,
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        const detail = data.detail;
        if (typeof detail === "object" && detail.code === "DUPLICATE_FILE") {
          setMessage(
            `Already available: ${detail.filename} (File #${detail.import_id}).`
          );
          load();
          return;
        }
        throw new Error(typeof detail === "object" ? detail.message : detail || "Upload failed");
      }
      setMessage(`${file.name} uploaded.`);
      load();
    } catch (err) {
      setError(err.message || "Upload failed");
    } finally {
      setUploading(false);
    }
  };

  const download = (file) => {
    const token = localStorage.getItem("rf_token");
    fetch(`${API_BASE}/api/imports/files/${file.id}/download`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    })
      .then((response) => {
        if (!response.ok) throw new Error("Could not download file");
        return response.blob();
      })
      .then((blob) => {
        const url = URL.createObjectURL(blob);
        const link = document.createElement("a");
        link.href = url;
        link.download = file.filename;
        document.body.appendChild(link);
        link.click();
        link.remove();
        URL.revokeObjectURL(url);
      })
      .catch((err) => setError(err.message));
  };

  const deleteFile = async () => {
    if (!deleteId) return;
    setDeleting(true);
    setError("");
    try {
      await api.delete(`/api/imports/files/${deleteId}`);
      setDeleteId(null);
      setMessage("File deleted.");
      load();
    } catch (err) {
      setError(err.message || "Could not delete file");
    } finally {
      setDeleting(false);
    }
  };

  return (
    <div className="dashboard page-shell">
      <div className="page-header">
        <div>
          <h2>Files</h2>
          <p className="topbar-subtitle">Uploaded CSV and Excel files</p>
        </div>
        <label className="page-action" style={{ cursor: uploading ? "wait" : "pointer" }}>
          {uploading ? "Checking..." : "Upload File"}
          <input
            type="file"
            accept=".csv,.xlsx"
            onChange={uploadFile}
            disabled={uploading}
            style={{ display: "none" }}
          />
        </label>
      </div>

      {error && <p style={{ color: "#ef4444", fontSize: 13, marginBottom: 12 }}>{error}</p>}
      {message && <p style={{ color: "#15803d", fontSize: 13, marginBottom: 12 }}>{message}</p>}

      <div className="card">
        <h3>Available Files</h3>
        {loading ? (
          <p style={{ color: "#64748b" }}>Loading...</p>
        ) : files.length === 0 ? (
          <p style={{ color: "#64748b" }}>No uploaded files.</p>
        ) : (
          <table className="table-clean" style={{ marginTop: 12 }}>
            <thead>
              <tr>
                <th>Filename</th>
                <th>Type</th>
                <th>Status</th>
                <th>Size</th>
                <th>Uploaded</th>
                <th>Accepted</th>
                <th>Rejected</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {files.map((file) => (
                <tr key={file.id}>
                  <td>{file.filename}</td>
                  <td>{file.type}</td>
                  <td>{file.status}</td>
                  <td>{formatBytes(file.size)}</td>
                  <td>{file.created_at ? new Date(file.created_at).toLocaleString("en-IN") : "—"}</td>
                  <td>{file.accepted}</td>
                  <td>{file.rejected}</td>
                  <td>
                    <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                      <button className="page-action" type="button" onClick={() => download(file)}>Download</button>
                      <button
                        className="page-action"
                        type="button"
                        style={{ background: "#b91c1c" }}
                        onClick={() => setDeleteId(file.id)}
                      >
                        Delete
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {deleteId && (
        <div className="page-form-overlay">
          <div className="page-form-modal" style={{ maxWidth: 520 }}>
            <div className="page-form-header">
              <h3>Delete this file?</h3>
              <button className="page-form-close" onClick={() => setDeleteId(null)}>Cancel</button>
            </div>
            <p className="page-form-description">
              This removes the file from the website's list and deletes its import record. The CSV or Excel file stays on disk. Already imported Sales or Inventory data is not reversed.
            </p>
            <div style={{ display: "flex", justifyContent: "flex-end", gap: 10, marginTop: 18 }}>
              <button className="page-action" type="button" onClick={() => setDeleteId(null)} disabled={deleting}>Keep File</button>
              <button
                className="page-action"
                type="button"
                style={{ background: "#b91c1c" }}
                onClick={deleteFile}
                disabled={deleting}
              >
                {deleting ? "Deleting..." : "Yes, Delete File"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export default Files;
