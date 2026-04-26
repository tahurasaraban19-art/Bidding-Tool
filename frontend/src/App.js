import React from "react";
import "@/index.css";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { AuthProvider, useAuth, isBuyer, isSupplier } from "@/contexts/AuthContext";
import Layout from "@/components/Layout";
import Login from "@/pages/Login";
import Register from "@/pages/Register";
import Dashboard from "@/pages/Dashboard";
import Events from "@/pages/Events";
import EventNew from "@/pages/EventNew";
import EventDetail from "@/pages/EventDetail";
import Suppliers from "@/pages/Suppliers";
import SupplierProfile from "@/pages/SupplierProfile";
import Audit from "@/pages/Audit";
import Savings from "@/pages/Savings";
import SavingsReport from "@/pages/SavingsReport";

function Protected({ children, allow }) {
  const { user, loading } = useAuth();
  if (loading) return <div className="min-h-screen flex items-center justify-center text-slate-500 text-sm">Loading…</div>;
  if (!user) return <Navigate to="/login" replace />;
  if (allow && !allow(user)) return <Navigate to="/dashboard" replace />;
  return <Layout>{children}</Layout>;
}

function ProtectedRaw({ children, allow }) {
  const { user, loading } = useAuth();
  if (loading) return <div className="min-h-screen flex items-center justify-center text-slate-500 text-sm">Loading…</div>;
  if (!user) return <Navigate to="/login" replace />;
  if (allow && !allow(user)) return <Navigate to="/dashboard" replace />;
  return children;
}

function getRootRedirect(user, loading) {
  if (loading) return "/login";
  return user ? "/dashboard" : "/login";
}

function Routed() {
  const { user, loading } = useAuth();
  const rootTarget = getRootRedirect(user, loading);
  return (
    <Routes>
      <Route path="/login" element={user ? <Navigate to="/dashboard" replace /> : <Login />} />
      <Route path="/register" element={user ? <Navigate to="/dashboard" replace /> : <Register />} />
      <Route path="/" element={<Navigate to={rootTarget} replace />} />
      <Route path="/dashboard" element={<Protected><Dashboard/></Protected>} />
      <Route path="/events" element={<Protected><Events/></Protected>} />
      <Route path="/events/new" element={<Protected allow={isBuyer}><EventNew/></Protected>} />
      <Route path="/events/:id" element={<Protected><EventDetail/></Protected>} />
      <Route path="/suppliers" element={<Protected allow={isBuyer}><Suppliers/></Protected>} />
      <Route path="/savings" element={<Protected allow={isBuyer}><Savings/></Protected>} />
      <Route path="/savings/report" element={<ProtectedRaw allow={isBuyer}><SavingsReport/></ProtectedRaw>} />
      <Route path="/supplier-profile" element={<Protected allow={isSupplier}><SupplierProfile/></Protected>} />
      <Route path="/audit" element={<Protected allow={(u)=>isBuyer(u)||u.role==="platform_admin"}><Audit/></Protected>} />
      <Route path="*" element={<Navigate to="/dashboard" replace />} />
    </Routes>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routed/>
      </AuthProvider>
    </BrowserRouter>
  );
}
