"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  BarChart3,
  Bot,
  Building2,
  Database,
  FileText,
  GitCompare,
  ShieldAlert,
  Sparkles,
  Trash2,
  Upload,
} from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AppShell } from "@/components/AppShell";
import { Badge, Card, EmptyState, Skeleton, StatCard } from "@/components/ui";
import { useApp } from "@/components/AppContext";
import { apiFetch } from "@/lib/api";

interface DashboardData {
  overview_cards: {
    total_documents_analyzed: number;
    total_documents: number;
    companies_tracked: number;
    reports_generated: number;
    financial_risk_alerts: number;
  };
  has_demo_data: boolean;
  companies: Array<{ id: string; name: string; ticker?: string; currency: string; sector?: string; is_demo: boolean }>;
  active_company: { id: string; name: string; currency: string; is_demo: boolean } | null;
  financial_insights: Array<{
    period: string;
    revenue: number | null;
    net_profit: number | null;
    total_debt: number | null;
    operating_cash_flow: number | null;
  }>;
  risk_monitoring: {
    counts: Record<string, number>;
    recent_anomalies: Array<{
      id: string;
      title: string;
      period_label: string;
      metric_name: string;
      severity: string;
      percentage_change: number | null;
    }>;
  };
  recent_activity: {
    documents: Array<{ id: string; filename: string; status: string; company_name?: string; created_at: string }>;
    conversations: Array<{ id: string; title: string; updated_at: string }>;
    reports: Array<{ id: string; title: string; created_at: string }>;
  };
}

export default function DashboardPage() {
  const { notify } = useApp();
  const [data, setData] = useState<DashboardData | null>(null);
  const [selectedCompany, setSelectedCompany] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [seeding, setSeeding] = useState(false);

  const loadDashboard = useCallback(async (compId?: string) => {
    setLoading(true);
    try {
      const qs = compId ? `?company_id=${encodeURIComponent(compId)}` : "";
      const res = await apiFetch<DashboardData>(`/api/financial/dashboard${qs}`);
      setData(res);
      if (res.active_company && !compId) {
        setSelectedCompany(res.active_company.id);
      }
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Failed to load dashboard.");
    } finally {
      setLoading(false);
    }
  }, [notify]);

  useEffect(() => {
    loadDashboard();
  }, [loadDashboard]);

  async function handleSeedDemo() {
    setSeeding(true);
    try {
      await apiFetch("/api/financial/demo/seed", { method: "POST" });
      notify("success", "Demo Workspace loaded (2 sample companies, multi-period statements).");
      await loadDashboard();
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Failed to load demo workspace.");
    } finally {
      setSeeding(false);
    }
  }

  async function handleClearDemo() {
    setSeeding(true);
    try {
      await apiFetch("/api/financial/demo", { method: "DELETE" });
      notify("info", "Demo workspace cleared.");
      setSelectedCompany("");
      await loadDashboard();
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Failed to clear demo workspace.");
    } finally {
      setSeeding(false);
    }
  }

  return (
    <AppShell
      title="Financial Intelligence Dashboard"
      subtitle="Live overview computed from your analyzed financial statements and risk pipeline"
      actions={
        <Link
          href="/documents"
          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-blue-600 hover:bg-blue-500 text-white text-xs font-medium shadow-sm"
        >
          <Upload className="w-3.5 h-3.5" />
          Upload Report
        </Link>
      }
    >
      {/* Demo Workspace Banner */}
      {data?.has_demo_data ? (
        <div className="p-3.5 rounded-2xl bg-violet-950/30 border border-violet-500/30 flex flex-wrap items-center justify-between gap-3 text-xs">
          <div className="flex items-center gap-2 text-violet-200">
            <Database className="w-4 h-4 text-violet-400 shrink-0" />
            <span>
              <strong>Demo Workspace Active:</strong> Clearly labelled sample companies (<em>Demo</em>) are loaded alongside any documents you upload.
            </span>
          </div>
          <button
            type="button"
            disabled={seeding}
            onClick={handleClearDemo}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-violet-400/30 text-violet-200 hover:bg-violet-500/20"
          >
            <Trash2 className="w-3.5 h-3.5" />
            Clear Demo Data
          </button>
        </div>
      ) : (
        data &&
        data.overview_cards.total_documents === 0 && (
          <div className="p-4 rounded-2xl bg-cyan-950/30 border border-cyan-500/30 flex flex-wrap items-center justify-between gap-3">
            <div className="text-xs sm:text-sm text-cyan-100">
              <strong>Welcome to FinSight AI!</strong> Your workspace starts clean with zero synthetic stats. Upload a PDF/DOCX/XLSX/CSV financial report or load our optional labelled Demo Workspace to explore right away.
            </div>
            <button
              type="button"
              disabled={seeding}
              onClick={handleSeedDemo}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-cyan-600 hover:bg-cyan-500 text-white text-xs font-medium shrink-0"
            >
              <Sparkles className="w-3.5 h-3.5" />
              {seeding ? "Loading Demo..." : "Load Optional Demo Workspace"}
            </button>
          </div>
        )
      )}

      {/* A. Overview Cards */}
      {loading || !data ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {[1, 2, 3, 4].map((i) => (
            <Skeleton key={i} className="h-28 rounded-2xl" />
          ))}
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <StatCard
            label="Documents Analyzed"
            value={data.overview_cards.total_documents_analyzed}
            sublabel={`${data.overview_cards.total_documents} total uploaded`}
            icon={FileText}
            accent="blue"
          />
          <StatCard
            label="Companies Tracked"
            value={data.overview_cards.companies_tracked}
            sublabel="Isolated private entities"
            icon={Building2}
            accent="cyan"
          />
          <StatCard
            label="Reports Generated"
            value={data.overview_cards.reports_generated}
            sublabel="PDF & Excel research briefs"
            icon={BarChart3}
            accent="violet"
          />
          <StatCard
            label="Open Risk Alerts"
            value={data.overview_cards.financial_risk_alerts}
            sublabel="ML & rule anomaly signals"
            icon={AlertTriangle}
            accent="amber"
          />
        </div>
      )}

      {/* E. Quick Actions */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <Link
          href="/documents"
          className="p-4 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#0b1221] hover:border-blue-500/40 flex items-center gap-3 transition-colors"
        >
          <Upload className="w-5 h-5 text-blue-500 shrink-0" />
          <div>
            <p className="text-sm font-semibold">Upload Financial Report</p>
            <p className="text-xs text-slate-500 dark:text-slate-400">PDF, DOCX, XLSX, CSV</p>
          </div>
        </Link>
        <Link
          href="/metrics"
          className="p-4 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#0b1221] hover:border-cyan-500/40 flex items-center gap-3 transition-colors"
        >
          <BarChart3 className="w-5 h-5 text-cyan-500 shrink-0" />
          <div>
            <p className="text-sm font-semibold">Analyze Company</p>
            <p className="text-xs text-slate-500 dark:text-slate-400">Metrics & financial ratios</p>
          </div>
        </Link>
        <Link
          href="/comparison"
          className="p-4 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#0b1221] hover:border-violet-500/40 flex items-center gap-3 transition-colors"
        >
          <GitCompare className="w-5 h-5 text-violet-500 shrink-0" />
          <div>
            <p className="text-sm font-semibold">Compare Companies</p>
            <p className="text-xs text-slate-500 dark:text-slate-400">Cross-peer benchmarks</p>
          </div>
        </Link>
        <Link
          href="/copilot"
          className="p-4 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#0b1221] hover:border-emerald-500/40 flex items-center gap-3 transition-colors"
        >
          <Bot className="w-5 h-5 text-emerald-500 shrink-0" />
          <div>
            <p className="text-sm font-semibold">Ask Financial AI</p>
            <p className="text-xs text-slate-500 dark:text-slate-400">RAG with page citations</p>
          </div>
        </Link>
      </div>

      {/* C. Financial Insights & D. Risk Monitoring */}
      {data && data.companies.length > 0 ? (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <Card className="lg:col-span-2 p-5">
            <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
              <div>
                <h2 className="text-base font-semibold">
                  Financial Insights {data.active_company ? `— ${data.active_company.name}` : ""}
                </h2>
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  Normalized in Millions ({data.active_company?.currency || "USD"})
                </p>
              </div>
              <select
                value={selectedCompany}
                onChange={(e) => {
                  setSelectedCompany(e.target.value);
                  loadDashboard(e.target.value);
                }}
                className="px-3 py-1.5 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-700 text-xs font-medium"
              >
                {data.companies.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name} ({c.currency})
                  </option>
                ))}
              </select>
            </div>

            {data.financial_insights.length === 0 ? (
              <p className="text-sm text-slate-500 py-10 text-center">No multi-period metrics extracted yet.</p>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="h-60">
                  <p className="text-xs font-medium text-slate-400 mb-2">Revenue vs. Net Profit (M)</p>
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={data.financial_insights}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                      <XAxis dataKey="period" stroke="#94a3b8" fontSize={11} />
                      <YAxis stroke="#94a3b8" fontSize={11} />
                      <Tooltip contentStyle={{ backgroundColor: "#0b1221", borderColor: "#1e293b", fontSize: 12 }} />
                      <Area type="monotone" dataKey="revenue" name="Revenue" stroke="#3b82f6" fill="#3b82f6" fillOpacity={0.2} />
                      <Area type="monotone" dataKey="net_profit" name="Net Profit" stroke="#06b6d4" fill="#06b6d4" fillOpacity={0.25} />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>

                <div className="h-60">
                  <p className="text-xs font-medium text-slate-400 mb-2">Total Debt vs. Operating Cash Flow (M)</p>
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={data.financial_insights}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                      <XAxis dataKey="period" stroke="#94a3b8" fontSize={11} />
                      <YAxis stroke="#94a3b8" fontSize={11} />
                      <Tooltip contentStyle={{ backgroundColor: "#0b1221", borderColor: "#1e293b", fontSize: 12 }} />
                      <Bar dataKey="total_debt" name="Total Debt" fill="#8b5cf6" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="operating_cash_flow" name="Operating CF" fill="#10b981" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            )}
          </Card>

          <Card className="p-5 flex flex-col justify-between">
            <div>
              <div className="flex items-center justify-between mb-4">
                <h2 className="text-base font-semibold flex items-center gap-2">
                  <ShieldAlert className="w-4 h-4 text-amber-400" />
                  Risk Monitoring
                </h2>
                <Link href="/risk" className="text-xs text-cyan-400 hover:underline">
                  Full Matrix →
                </Link>
              </div>

              <div className="grid grid-cols-2 gap-2 mb-5">
                <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/20">
                  <p className="text-[11px] text-rose-400 font-medium">High / Critical</p>
                  <p className="text-lg font-bold text-rose-300">
                    {(data.risk_monitoring.counts.high || 0) + (data.risk_monitoring.counts.critical || 0)}
                  </p>
                </div>
                <div className="p-3 rounded-xl bg-amber-500/10 border border-amber-500/20">
                  <p className="text-[11px] text-amber-400 font-medium">Medium Risk</p>
                  <p className="text-lg font-bold text-amber-300">{data.risk_monitoring.counts.medium || 0}</p>
                </div>
                <div className="p-3 rounded-xl bg-emerald-500/10 border border-emerald-500/20">
                  <p className="text-[11px] text-emerald-400 font-medium">Low Risk</p>
                  <p className="text-lg font-bold text-emerald-300">{data.risk_monitoring.counts.low || 0}</p>
                </div>
                <div className="p-3 rounded-xl bg-slate-800/70 border border-slate-700">
                  <p className="text-[11px] text-slate-400 font-medium">Insufficient Data</p>
                  <p className="text-lg font-bold text-slate-300">{data.risk_monitoring.counts.insufficient_data || 0}</p>
                </div>
              </div>

              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-2">
                Newly Detected Anomalies
              </h3>
              <div className="space-y-2">
                {data.risk_monitoring.recent_anomalies.length === 0 ? (
                  <p className="text-xs text-slate-500">No open anomalies detected.</p>
                ) : (
                  data.risk_monitoring.recent_anomalies.map((a) => (
                    <Link
                      key={a.id}
                      href="/anomalies"
                      className="block p-2.5 rounded-xl bg-slate-900/60 border border-slate-800 hover:border-amber-500/40 text-xs"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-medium text-slate-200 truncate">{a.title}</span>
                        <Badge variant={a.severity === "critical" || a.severity === "high" ? "danger" : "warning"}>
                          {a.severity}
                        </Badge>
                      </div>
                      <p className="text-[11px] text-slate-400 mt-0.5">
                        {a.period_label} · {a.metric_name}
                        {a.percentage_change !== null ? ` (${a.percentage_change > 0 ? "+" : ""}${a.percentage_change}%)` : ""}
                      </p>
                    </Link>
                  ))
                )}
              </div>
            </div>
          </Card>
        </div>
      ) : (
        !loading && (
          <EmptyState
            icon={FileText}
            title="No financial documents analyzed yet"
            description="Upload an annual report, income statement, balance sheet, or spreadsheet to unlock automated metric extraction, ratios, anomaly alerts, and AI Copilot Q&A."
            action={
              <div className="flex flex-wrap gap-3 justify-center">
                <Link
                  href="/documents"
                  className="px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-500 text-white text-sm font-medium"
                >
                  Upload First Document
                </Link>
                <button
                  type="button"
                  onClick={handleSeedDemo}
                  className="px-4 py-2 rounded-xl border border-slate-700 hover:bg-slate-800 text-sm font-medium"
                >
                  Load Demo Workspace
                </button>
              </div>
            }
          />
        )
      )}

      {/* B. Recent Activity */}
      {data && (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
          <Card className="p-5">
            <h3 className="text-sm font-semibold mb-3">Recent Documents</h3>
            {data.recent_activity.documents.length === 0 ? (
              <p className="text-xs text-slate-500">No documents uploaded.</p>
            ) : (
              <div className="space-y-2.5">
                {data.recent_activity.documents.map((d) => (
                  <Link
                    key={d.id}
                    href={`/documents/${d.id}`}
                    className="flex items-center justify-between gap-2 text-xs p-2 rounded-xl hover:bg-slate-100 dark:hover:bg-slate-800/60"
                  >
                    <div className="min-w-0">
                      <p className="font-medium truncate">{d.filename}</p>
                      <p className="text-[11px] text-slate-500 truncate">{d.company_name || "Unassigned"}</p>
                    </div>
                    <Badge variant={d.status === "completed" ? "success" : d.status === "failed" ? "danger" : "warning"}>
                      {d.status}
                    </Badge>
                  </Link>
                ))}
              </div>
            )}
          </Card>

          <Card className="p-5">
            <h3 className="text-sm font-semibold mb-3">Recent AI Conversations</h3>
            {data.recent_activity.conversations.length === 0 ? (
              <p className="text-xs text-slate-500">No AI Copilot chats yet.</p>
            ) : (
              <div className="space-y-2.5">
                {data.recent_activity.conversations.map((c) => (
                  <Link
                    key={c.id}
                    href={`/copilot?conversation=${c.id}`}
                    className="block text-xs p-2 rounded-xl hover:bg-slate-100 dark:hover:bg-slate-800/60"
                  >
                    <p className="font-medium truncate">{c.title}</p>
                    <p className="text-[11px] text-slate-500">{new Date(c.updated_at).toLocaleString()}</p>
                  </Link>
                ))}
              </div>
            )}
          </Card>

          <Card className="p-5">
            <h3 className="text-sm font-semibold mb-3">Generated Research Reports</h3>
            {data.recent_activity.reports.length === 0 ? (
              <p className="text-xs text-slate-500">No reports generated yet.</p>
            ) : (
              <div className="space-y-2.5">
                {data.recent_activity.reports.map((r) => (
                  <Link
                    key={r.id}
                    href="/reports"
                    className="block text-xs p-2 rounded-xl hover:bg-slate-100 dark:hover:bg-slate-800/60"
                  >
                    <p className="font-medium truncate">{r.title}</p>
                    <p className="text-[11px] text-slate-500">{new Date(r.created_at).toLocaleDateString()}</p>
                  </Link>
                ))}
              </div>
            )}
          </Card>
        </div>
      )}
    </AppShell>
  );
}
