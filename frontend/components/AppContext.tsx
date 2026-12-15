"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { apiFetch, clearTokens, getAccessToken } from "@/lib/api";
import { ExplanationMode, ThemeMode, UserProfile } from "@/lib/types";

interface ToastItem {
  id: string;
  type: "success" | "error" | "info";
  message: string;
}

interface AppContextValue {
  profile: UserProfile | null;
  loadingAuth: boolean;
  theme: ThemeMode;
  explanationMode: ExplanationMode;
  setTheme: (t: ThemeMode) => void;
  setExplanationMode: (m: ExplanationMode) => void;
  refreshProfile: () => Promise<void>;
  logout: () => Promise<void>;
  notify: (type: "success" | "error" | "info", message: string) => void;
}

const AppContext = createContext<AppContextValue | undefined>(undefined);

export function AppProvider({ children }: { children: React.ReactNode }) {
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [loadingAuth, setLoadingAuth] = useState(true);
  const [theme, setThemeState] = useState<ThemeMode>("dark");
  const [explanationMode, setExplanationModeState] = useState<ExplanationMode>("professional");
  const [toasts, setToasts] = useState<ToastItem[]>([]);

  const notify = useCallback((type: "success" | "error" | "info", message: string) => {
    const id = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
    setToasts((prev) => [...prev, { id, type, message }]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 4200);
  }, []);

  const applyTheme = useCallback((t: ThemeMode) => {
    setThemeState(t);
    if (typeof document !== "undefined") {
      document.documentElement.classList.toggle("dark", t === "dark");
    }
    if (typeof window !== "undefined") {
      localStorage.setItem("finsight_theme", t);
    }
  }, []);

  const refreshProfile = useCallback(async () => {
    const token = getAccessToken();
    if (!token) {
      setProfile(null);
      setLoadingAuth(false);
      return;
    }
    try {
      const data = await apiFetch<UserProfile>("/api/users/profile");
      setProfile(data);
      if (data.theme_preference === "light" || data.theme_preference === "dark") {
        applyTheme(data.theme_preference);
      }
      if (data.explanation_mode === "simple" || data.explanation_mode === "professional") {
        setExplanationModeState(data.explanation_mode);
      }
    } catch {
      clearTokens();
      setProfile(null);
    } finally {
      setLoadingAuth(false);
    }
  }, [applyTheme]);

  useEffect(() => {
    const savedTheme = typeof window !== "undefined" ? (localStorage.getItem("finsight_theme") as ThemeMode | null) : null;
    applyTheme(savedTheme === "light" ? "light" : "dark");
    refreshProfile();
  }, [applyTheme, refreshProfile]);

  const setTheme = useCallback(
    (t: ThemeMode) => {
      applyTheme(t);
      if (getAccessToken()) {
        apiFetch("/api/users/profile", {
          method: "PUT",
          body: JSON.stringify({ theme_preference: t }),
        }).catch(() => {});
      }
    },
    [applyTheme]
  );

  const setExplanationMode = useCallback((m: ExplanationMode) => {
    setExplanationModeState(m);
    if (getAccessToken()) {
      apiFetch("/api/users/profile", {
        method: "PUT",
        body: JSON.stringify({ explanation_mode: m }),
      }).catch(() => {});
    }
  }, []);

  const logout = useCallback(async () => {
    try {
      if (getAccessToken()) {
        await apiFetch("/api/auth/logout", { method: "POST" });
      }
    } catch {
      // ignore
    } finally {
      clearTokens();
      setProfile(null);
      notify("info", "Signed out cleanly.");
    }
  }, [notify]);

  return (
    <AppContext.Provider
      value={{
        profile,
        loadingAuth,
        theme,
        explanationMode,
        setTheme,
        setExplanationMode,
        refreshProfile,
        logout,
        notify,
      }}
    >
      {children}
      {/* Toast Notifications */}
      <div className="fixed bottom-4 right-4 z-50 flex flex-col gap-2 max-w-sm">
        {toasts.map((t) => (
          <div
            key={t.id}
            role="status"
            className={`px-4 py-3 rounded-xl shadow-lg border text-sm font-medium backdrop-blur-md transition-all ${
              t.type === "success"
                ? "bg-emerald-950/90 border-emerald-500/40 text-emerald-100"
                : t.type === "error"
                ? "bg-rose-950/90 border-rose-500/40 text-rose-100"
                : "bg-slate-900/95 border-cyan-500/40 text-slate-100"
            }`}
          >
            {t.message}
          </div>
        ))}
      </div>
    </AppContext.Provider>
  );
}

export function useApp() {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error("useApp must be used inside AppProvider");
  return ctx;
}
