import { NavLink } from "react-router-dom";

function Sidebar({ role = "Sales Associate", collapsed = false, mobileOpen = false, onToggle, onNavigate }) {
  const canView = {
    dashboard: true,
    products: ["Admin", "Store Manager", "Inventory Lead", "Analyst"].includes(role),
    sales: ["Admin", "Store Manager", "Sales Associate"].includes(role),
    analytics: ["Admin", "Store Manager", "Analyst"].includes(role),
    inventory: ["Admin", "Store Manager", "Inventory Lead"].includes(role),
    users: role === "Admin",
    settings: role === "Admin",
    files: true,
  };
  const navLinks = [
    { key: "dashboard", to: "/dashboard", icon: "▦", label: "Overview" },
    { key: "products", to: "/products", icon: "◇", label: "Products" },
    { key: "sales", to: "/sales", icon: "↗", label: "Sales" },
    { key: "analytics", to: "/analytics", icon: "⌁", label: "Analytics" },
    { key: "inventory", to: "/inventory", icon: "▤", label: "Inventory" },
    { key: "files", to: "/files", icon: "▱", label: "Files" },
    { key: "users", to: "/users", icon: "♙", label: "Users" },
    { key: "settings", to: "/settings", icon: "⚙", label: "Settings" },
  ];

  const logout = () => {
    localStorage.removeItem("rf_token");
    localStorage.removeItem("rf_auth");
    localStorage.removeItem("rf_user");
    window.location.href = "/";
  };

  return (
    <aside className={`workspace-sidebar${mobileOpen ? " mobile-open" : ""}`} aria-label="Primary navigation">
      <div className="workspace-brand">
        <button
          type="button"
          className="workspace-brand-icon"
          onClick={onToggle}
          aria-label={mobileOpen ? "Close navigation" : collapsed ? "Expand sidebar" : "Collapse sidebar"}
          title={mobileOpen ? "Close navigation" : collapsed ? "Expand sidebar" : "Collapse sidebar"}
        >↗</button>
        <span><strong>RetailForecaster</strong><small>Decision intelligence</small></span>
      </div>
      <p className="workspace-nav-title">Workspace</p>
      <nav className="workspace-nav" aria-label="Workspace navigation">
        {navLinks.map(({ key, to, icon, label }) => canView[key] && (
          <NavLink key={key} to={to} className="workspace-nav-link" onClick={onNavigate} title={collapsed ? label : undefined}>
            <span className="workspace-nav-icon" aria-hidden="true">{icon}</span><span className="workspace-nav-text">{label}</span>
          </NavLink>
        ))}
      </nav>
      <div className="workspace-sidebar-bottom">
        <div className="workspace-live"><span />Connected workspace</div>
        <button type="button" className="workspace-logout" onClick={logout} title={collapsed ? "Log out" : undefined}><span className="workspace-nav-icon" aria-hidden="true">↪</span><span className="workspace-nav-text">Log out</span></button>
      </div>
    </aside>
  );
}

export default Sidebar;
