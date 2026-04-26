import React, { createContext, useContext, useEffect, useState, useCallback, useMemo } from "react";
import { api } from "@/lib/api";
import { logger } from "@/lib/logger";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null); // null=loading, false=anon, object=auth
  const [loading, setLoading] = useState(true);

  const fetchMe = useCallback(async () => {
    try {
      const { data } = await api.get("/auth/me");
      setUser(data);
    } catch (err) {
      // Anonymous (no/invalid session) is expected; only log unexpected errors.
      if (err?.response?.status && err.response.status !== 401) {
        logger.error("[auth] fetchMe failed:", err);
      }
      setUser(false);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    // CRITICAL: If returning from OAuth callback, skip the /me check.
    // AuthCallback will exchange the session_id and establish the session first.
    if (typeof window !== "undefined" && window.location.hash?.includes("session_id=")) {
      setLoading(false);
      return;
    }
    fetchMe();
  }, [fetchMe]);

  const login = useCallback(async (email, password) => {
    const { data } = await api.post("/auth/login", { email, password });
    setUser(data.user);
    return data.user;
  }, []);

  const register = useCallback(async (payload) => {
    const { data } = await api.post("/auth/register", payload);
    setUser(data.user);
    return data.user;
  }, []);

  const logout = useCallback(async () => {
    try { await api.post("/auth/logout"); }
    catch (err) { logger.error("[auth] logout failed:", err); }
    setUser(false);
  }, []);

  const value = useMemo(
    () => ({ user, loading, login, register, logout, refetch: fetchMe }),
    [user, loading, login, register, logout, fetchMe],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export const useAuth = () => useContext(AuthContext);

export const ROLES_BUYER = ["buyer_admin", "buyer_creator", "buyer_reviewer", "buyer_approver", "buyer_observer"];
export const ROLES_SUPPLIER = ["supplier_admin", "supplier_bidder"];

export const isBuyer = (u) => u && (ROLES_BUYER.includes(u.role) || u.role === "platform_admin");
export const isSupplier = (u) => u && ROLES_SUPPLIER.includes(u.role);
export const isAdmin = (u) => u && u.role === "platform_admin";
