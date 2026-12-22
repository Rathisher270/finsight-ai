"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  AlertTriangle,
  BarChart3,
  BookOpen,
  Bot,
  Calculator,
  FileSpreadsheet,
  FileText,
  GitCompare,
  HelpCircle,
  History,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  Settings,
  ShieldAlert,
  Sparkles,
  Sun,
  TrendingUp,
  UserCircle,
  X,
} from "lucide-react";
import { useApp } from "@/components/AppContext";

const NAV_GROUPS = [
  {
    label: "Workspace",
    items: [
      { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
      { href: "/documents", label: "Documents", icon: FileText },
      { href: "/copilot", label: "AI Copilot", icon: Bot },
      { href: "/conversations", label: "Chat History", icon: History },
    ],
  },
  {
    label: "Financial Intelligence",
    items: [
      { href: "/metrics", label: "Financial Metrics", icon: FileSpreadsheet },
      { href: "/ratios", label: "Financial Ratios", icon: Calculator },
      { href: "/trends", label: "Trend Analysis", icon: TrendingUp },
      { href: "/anomalies", label: "Anomaly Detection", icon: AlertTriangle },
      { href: "/risk", label: "Risk Intelligence", icon: ShieldAlert },
      { href: "/comparison", label: "Compare Companies", icon: GitCompare },
      { href: "/reports", label: "Research Reports", icon: BarChart3 },
    ],
  },
  {
    label: "Account & Guide",
    items: [
      { href: "/profile", label: "Profile", icon: UserCircle },
      { href: "/settings", label: "Settings", icon: Settings },
      { href: "/help", label: "Help & Glossary", icon: HelpCircle },
    ],
  },
];

export function AppShell({
  title,
  subtitle,
  actions,
  children,
}: {
  title: string;
  subtitle?: string;
  actions?: React.ReactNode;
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const { profile, loadingAuth, theme, setTheme, explanationMode, setExplanationMode, logout } = useApp();
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    if (!loadingAuth && !profile) {
      router.replace("/login");
    }
  }, [loadingAuth, profile, router]);

  if (loadingAuth || !profile) {
    return (
      <div className="min-h-screen bg-[#060b16] flex items-center justify-center text-slate-300">
        <div className="flex items-center gap-3">
          <Sparkles className="w-5 h-5 text-cyan-400 animate-spin" />
          <span className="text-sm font-medium">Loading FinSight AI Workspace...</span>
        </div>
      </div>
    );
  }

  const sidebarContent = (
    <div className="flex flex-col h-full bg-white dark:bg-[#080e1c] border-r border-slate-200 dark:border-slate-800/80">
      <div className="h-16 px-5 flex items-center justify-between border-b border-slate-200 dark:border-slate-800/80">
        <Link href="/dashboard" className="flex items-center gap-2.5">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-blue-600 via-cyan-500 to-violet-600 flex items-center justify-center text-white font-bold text-sm shadow">
            FS
          </div>
          <div>
            <span className="font-semibold text-sm tracking-tight text-slate-900 dark:text-white block leading-none">
              FinSight AI
            </span>
            <span className="text-[10px] text-cyan-600 dark:text-cyan-400 font-medium tracking-wider uppercase">
              Research Copilot
            </span>
          </div>
        </Link>
        <button
          type="button"
          className="lg:hidden p-1.5 rounded-lg text-slate-400 hover:text-white"
          onClick={() => setMobileOpen(false)}
          aria-label="Close navigation"
        >
          <X className="w-5 h-5" />
        </button>
      </div>

      <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-6">
        {NAV_GROUPS.map((group) => (
          <div key={group.label}>
            <p className="px-3 mb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-400 dark:text-slate-500">
              {group.label}
            </p>
            <div className="space-y-0.5">
              {group.items.map((item) => {
                const active = pathname === item.href || pathname.startsWith(item.href + "/");
                const Icon = item.icon;
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    onClick={() => setMobileOpen(false)}
                    className={`flex items-center gap-3 px-3 py-2 rounded-xl text-sm font-medium transition-colors ${
                      active
                        ? "bg-blue-600/10 text-blue-600 dark:text-cyan-300 border border-blue-500/20"
                        : "text-slate-600 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800/60 hover:text-slate-900 dark:hover:text-slate-100"
                    }`}
                  >
                    <Icon className="w-4 h-4 shrink-0" />
                    <span>{item.label}</span>
                  </Link>
                );
              })}
            </div>
          </div>
        ))}
      </nav>

      <div className="p-3 border-t border-slate-200 dark:border-slate-800/80 space-y-2">
        <div className="px-3 py-2 rounded-xl bg-slate-100 dark:bg-slate-900/80 border border-slate-200 dark:border-slate-800">
          <p className="text-xs font-semibold text-slate-800 dark:text-slate-200 truncate">
            {profile.full_name}
          </p>
          <p className="text-[11px] text-slate-500 dark:text-slate-400 truncate">
            {profile.email || profile.phone_number || (profile.username ? `@${profile.username}` : "Account")} ·{" "}
            <span className="capitalize text-cyan-600 dark:text-cyan-400">{profile.role}</span>
          </p>
        </div>
        <button
          type="button"
          onClick={async () => {
            await logout();
            router.push("/login");
          }}
          className="w-full flex items-center justify-center gap-2 px-3 py-2 rounded-xl text-xs font-medium text-rose-600 dark:text-rose-400 hover:bg-rose-500/10 transition-colors"
        >
          <LogOut className="w-4 h-4" />
          Sign Out
        </button>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex bg-slate-50 dark:bg-[#060b16] text-slate-900 dark:text-slate-100">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:block w-64 shrink-0 sticky top-0 h-screen">
        {sidebarContent}
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="fixed inset-0 bg-black/60" onClick={() => setMobileOpen(false)} />
          <div className="relative w-64 max-w-[80vw] h-full z-10">{sidebarContent}</div>
        </div>
      )}

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="sticky top-0 z-30 h-16 px-4 sm:px-6 flex items-center justify-between border-b border-slate-200 dark:border-slate-800/80 bg-white/80 dark:bg-[#060b16]/80 backdrop-blur-md">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="lg:hidden p-2 rounded-lg border border-slate-200 dark:border-slate-800 text-slate-600 dark:text-slate-300"
              aria-label="Open navigation"
            >
              <Menu className="w-5 h-5" />
            </button>
            <div className="min-w-0">
              <h1 className="text-base sm:text-lg font-semibold truncate">{title}</h1>
              {subtitle && (
                <p className="text-xs text-slate-500 dark:text-slate-400 truncate hidden sm:block">
                  {subtitle}
                </p>
              )}
            </div>
          </div>

          <div className="flex items-center gap-2 sm:gap-3 shrink-0">
            {/* Explanation Mode Toggle */}
            <div
              className="hidden sm:flex items-center rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-100 dark:bg-slate-900 p-0.5 text-xs"
              title="Switch between beginner-friendly Simple Mode and detailed Professional Mode"
            >
              <button
                type="button"
                onClick={() => setExplanationMode("simple")}
                className={`px-2.5 py-1 rounded-lg font-medium transition-colors ${
                  explanationMode === "simple"
                    ? "bg-white dark:bg-cyan-600 text-slate-900 dark:text-white shadow-sm"
                    : "text-slate-500 dark:text-slate-400"
                }`}
              >
                Simple
              </button>
              <button
                type="button"
                onClick={() => setExplanationMode("professional")}
                className={`px-2.5 py-1 rounded-lg font-medium transition-colors ${
                  explanationMode === "professional"
                    ? "bg-white dark:bg-blue-600 text-slate-900 dark:text-white shadow-sm"
                    : "text-slate-500 dark:text-slate-400"
                }`}
              >
                Professional
              </button>
            </div>

            {/* Theme Toggle */}
            <button
              type="button"
              onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
              className="p-2 rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-100 dark:bg-slate-900 text-slate-600 dark:text-slate-300 hover:border-cyan-500/40"
              aria-label="Toggle theme"
              title="Switch light/dark theme"
            >
              {theme === "dark" ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
            </button>

            <Link
              href="/help"
              className="hidden md:flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl border border-slate-200 dark:border-slate-800 text-xs font-medium text-slate-600 dark:text-slate-300 hover:border-cyan-500/40"
            >
              <BookOpen className="w-3.5 h-3.5" />
              Glossary
            </Link>

            {actions}
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6 max-w-[1440px] w-full mx-auto space-y-6">
          {children}
        </main>

        <footer className="px-6 py-4 border-t border-slate-200 dark:border-slate-800/70 text-[11px] text-slate-500 dark:text-slate-400 flex flex-wrap items-center justify-between gap-2">
          <span>FinSight AI — Educational & Financial Research Platform. Not an automated investment adviser.</span>
          <span>All document-based metrics & citations are traceable to uploaded sources.</span>
        </footer>
      </div>
    </div>
  );
}
