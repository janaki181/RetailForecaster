import { useState } from "react";
import { Outlet } from "react-router-dom";
import Sidebar from "../components/Sidebar";
import Footer from "../components/Footer";

function AppLayout() {
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const user = JSON.parse(localStorage.getItem("rf_user") || "null");
  const role = user?.role || "Sales Associate";
  const shopName = user?.shop || "Not linked";

  return (
    <div className={`workspace-layout${collapsed ? " is-collapsed" : ""}${mobileOpen ? " mobile-sidebar-open" : ""}`}>
      <Sidebar
        role={role}
        collapsed={collapsed}
        mobileOpen={mobileOpen}
        onToggle={() => {
          if (window.matchMedia("(max-width: 760px)").matches) setMobileOpen((open) => !open);
          else setCollapsed((value) => !value);
        }}
        onNavigate={() => setMobileOpen(false)}
      />
      <main className="workspace-main">
        <div className="workspace-toolbar">
          <div className="workspace-account">
            <span className="workspace-account-dot" />
            <span>{shopName}</span>
            <span className="workspace-account-divider" />
            <span>{role}</span>
          </div>
        </div>
        <Outlet />
        <Footer />
      </main>
    </div>
  );
}

export default AppLayout;
