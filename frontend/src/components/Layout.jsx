import React from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { useAuth, isBuyer, isSupplier, isAdmin } from "@/contexts/AuthContext";
import {
  Gavel, LayoutDashboard, ListChecks, Users, FileText,
  LogOut, Building2, ShieldCheck, Plus, TrendingDown,
  BarChart3, ShieldAlert, Webhook, CreditCard, KeyRound,
  ShieldOff, BookOpen,
} from "lucide-react";

function NavItem({ to, icon: Icon, label, testId }) {
  const { pathname } = useLocation();
  const active = pathname === to || pathname.startsWith(to + "/");
  return (
    <Link
      to={to}
      data-testid={testId}
      className={`flex items-center gap-3 px-4 py-2.5 text-sm border-l-2 transition-colors ${
        active
          ? "border-blue-700 bg-blue-50 text-blue-900 font-semibold"
          : "border-transparent text-slate-600 hover:bg-slate-50 hover:text-slate-900"
      }`}
    >
      <Icon size={16} strokeWidth={2} />
      <span>{label}</span>
    </Link>
  );
}

export default function Layout({ children }) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const buyer = isBuyer(user);
  const supplier = isSupplier(user);

  const handleLogout = async () => { await logout(); navigate("/login"); };

  return (
    <div className="min-h-screen flex bg-white">
      {/* Sidebar */}
      <aside className="w-64 border-r border-slate-200 flex flex-col" data-testid="sidebar">
        <div className="px-5 py-5 border-b border-slate-200 flex items-center gap-2">
          <div className="w-8 h-8 bg-blue-700 flex items-center justify-center">
            <Gavel size={18} className="text-white" />
          </div>
          <div>
            <div className="font-display font-bold text-[15px] tracking-tight">BiddingPlatform</div>
            <div className="text-[10px] uppercase tracking-widest text-slate-500">v3 — Phase 3</div>
          </div>
        </div>

        <nav className="flex-1 py-3">
          <div className="px-4 pb-2 text-[10px] uppercase tracking-widest text-slate-400">Workspace</div>
          <NavItem to="/dashboard" icon={LayoutDashboard} label="Dashboard" testId="nav-dashboard" />
          <NavItem to="/events" icon={ListChecks} label="Events" testId="nav-events" />
          {buyer && <NavItem to="/events/new" icon={Plus} label="New Event" testId="nav-new-event" />}
          {buyer && <NavItem to="/savings" icon={TrendingDown} label="Savings" testId="nav-savings" />}
          {buyer && <NavItem to="/analytics" icon={BarChart3} label="Analytics" testId="nav-analytics" />}
          {buyer && <NavItem to="/suppliers" icon={Users} label="Suppliers" testId="nav-suppliers" />}
          {buyer && <NavItem to="/anti-gaming" icon={ShieldAlert} label="Anti-gaming" testId="nav-anti-gaming" />}
          {buyer && <NavItem to="/webhooks" icon={Webhook} label="Webhooks" testId="nav-webhooks" />}
          {buyer && <NavItem to="/pricing" icon={CreditCard} label="Pricing" testId="nav-pricing" />}
          {supplier && <NavItem to="/supplier-profile" icon={Building2} label="Company Profile" testId="nav-supplier-profile" />}
          {(buyer || isAdmin(user)) && (
            <NavItem to="/audit" icon={FileText} label="Audit Log" testId="nav-audit" />
          )}
          <NavItem to="/mfa" icon={KeyRound} label="MFA" testId="nav-mfa" />
          {isAdmin(user) && (
            <NavItem to="/break-glass" icon={ShieldOff} label="Break-glass" testId="nav-break-glass" />
          )}
          <div className="px-4 pt-3 pb-2 mt-2 text-[10px] uppercase tracking-widest text-slate-400 border-t border-slate-100">Support</div>
          <NavItem to="/help" icon={BookOpen} label="Help & Manual" testId="nav-help" />
        </nav>

        <div className="border-t border-slate-200 p-4">
          <div className="flex items-center gap-3 mb-3">
            <div className="w-9 h-9 bg-slate-200 rounded-full flex items-center justify-center text-slate-700 font-semibold">
              {user?.name?.[0]?.toUpperCase() || "U"}
            </div>
            <div className="min-w-0">
              <div className="text-sm font-semibold truncate">{user?.name}</div>
              <div className="text-[11px] text-slate-500 truncate">{user?.email}</div>
              <div className="text-[10px] uppercase tracking-wider text-blue-700 font-semibold flex items-center gap-1">
                <ShieldCheck size={10} /> {user?.role?.replace("_", " ")}
              </div>
            </div>
          </div>
          <button
            data-testid="logout-button"
            onClick={handleLogout}
            className="w-full flex items-center justify-center gap-2 px-3 py-2 text-sm border border-slate-300 hover:bg-slate-50 transition-colors"
          >
            <LogOut size={14} /> Sign out
          </button>
        </div>
      </aside>

      {/* Main */}
      <main className="flex-1 overflow-x-hidden">{children}</main>
    </div>
  );
}
