"use client";

import React, { useCallback, useEffect, useState } from "react";
import { TrendingUp } from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AppShell } from "@/components/AppShell";
import { Card, EmptyState, Skeleton } from "@/components/ui";
import { useApp } from "@/components/AppContext";
import { apiFetch } from "@/lib/api";

interface TrendPoint {
  period: string;
  revenue: number | null;
  net_profit: number | null;
  total_debt: number | null;
  shareholders_equity: number | null;
  operating_cash_flow: number | null;
  free_cash_flow: number | null;
  revenue_growth_pct: number | null;
  operating_margin_pct: number | null;
  net_profit_margin_pct: number | null;
}

export default function TrendAnalysisPage() {
  const { notify } = useApp();
  const [companies, setCompanies] = useState<Array<{ id: string; name: string }>>([]);
  const [companyId, setCompanyId] = useState("");
  const [periodType, setPeriodType] = useState("all");
  const [companyInfo, setCompanyInfo] = useState<{ name: string; currency: string } | null>(null);
  const [series, setSeries] = useState<TrendPoint[]>([]);
  const [explanations, setExplanations] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);

  const loadTrends = useCallback(async () => {
    setLoading(true);
    try {
      const compRes = await apiFetch<{ items: Array<{ id: string; name: string }> }>("/api/financial/companies");
      setCompanies(compRes.items);
      const activeComp = companyId || compRes.items[0]?.id || "";
      if (activeComp && !companyId) setCompanyId(activeComp);

      const params = new URLSearchParams();
      if (activeComp) params.set("company_id", activeComp);
      params.set("period_type", periodType);
      const res = await apiFetch<{
        company: { name: string; currency: string } | null;
        series: TrendPoint[];
        explanations: string[];
      }>(`/api/financial/trends?${params.toString()}`);
      setCompanyInfo(res.company);
      setSeries(res.series);
      setExplanations(res.explanations);
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Failed to load trends.");
    } finally {
      setLoading(false);
    }
  }, [companyId, periodType, notify]);

  useEffect(() => {
    loadTrends();
  }, [loadTrends]);

  return (
    <AppShell
      title="Financial Trend Analysis"
      subtitle="Multi-period revenue, profitability margins, leverage, and cash flow trajectories"
    >
      <div className="flex flex-wrap items-center gap-3">
        <select
          value={companyId}
          onChange={(e) => setCompanyId(e.target.value)}
          className="px-3 py-2 rounded-xl bg-white dark:bg-[#0b1221] border border-slate-200 dark:border-slate-800 text-xs font-medium"
        >
          {companies.length === 0 && <option value="">No companies</option>}
          {companies.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>

        <div className="flex rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#0b1221] p-0.5 text-xs">
          {["all", "annual", "quarterly"].map((pt) => (
            <button
              key={pt}
              type="button"
              onClick={() => setPeriodType(pt)}
              className={`px-3 py-1.5 rounded-lg capitalize font-medium ${
                periodType === pt ? "bg-blue-600 text-white" : "text-slate-400"
              }`}
            >
              {pt}
            </button>
          ))}
        </div>
      </div>

      {loading ? (
        <Skeleton className="h-96 rounded-2xl" />
      ) : series.length === 0 ? (
        <EmptyState
          icon={TrendingUp}
          title="No trend data available"
          description="Upload financial statements across one or more periods to visualize multi-period performance."
        />
      ) : (
        <>
          {explanations.length > 0 && (
            <Card className="p-5 border-cyan-500/30 bg-cyan-950/15 space-y-2">
              <h2 className="text-sm font-semibold text-cyan-300">
                Grounded Trend Insights — {companyInfo?.name} ({companyInfo?.currency} Millions)
              </h2>
              {explanations.map((exp, idx) => (
                <p key={idx} className="text-xs text-slate-300 leading-relaxed">
                  • {exp}
                </p>
              ))}
            </Card>
          )}

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <Card className="p-5">
              <h3 className="text-sm font-semibold mb-4">Revenue vs. Net Profit (Millions)</h3>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={series}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="period" stroke="#94a3b8" fontSize={11} />
                    <YAxis stroke="#94a3b8" fontSize={11} />
                    <Tooltip contentStyle={{ backgroundColor: "#0b1221", borderColor: "#1e293b", fontSize: 12 }} />
                    <Area type="monotone" dataKey="revenue" name="Revenue" stroke="#3b82f6" fill="#3b82f6" fillOpacity={0.2} />
                    <Area type="monotone" dataKey="net_profit" name="Net Profit" stroke="#10b981" fill="#10b981" fillOpacity={0.25} />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </Card>

            <Card className="p-5">
              <h3 className="text-sm font-semibold mb-4">Revenue Growth % & Profit Margin Trends</h3>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={series}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="period" stroke="#94a3b8" fontSize={11} />
                    <YAxis stroke="#94a3b8" fontSize={11} unit="%" />
                    <Tooltip contentStyle={{ backgroundColor: "#0b1221", borderColor: "#1e293b", fontSize: 12 }} />
                    <Line type="monotone" dataKey="revenue_growth_pct" name="Revenue Growth %" stroke="#06b6d4" strokeWidth={2} />
                    <Line type="monotone" dataKey="operating_margin_pct" name="Operating Margin %" stroke="#8b5cf6" strokeWidth={2} />
                    <Line type="monotone" dataKey="net_profit_margin_pct" name="Net Margin %" stroke="#f59e0b" strokeWidth={2} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </Card>

            <Card className="p-5">
              <h3 className="text-sm font-semibold mb-4">Total Debt vs. Shareholders&apos; Equity (Millions)</h3>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={series}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="period" stroke="#94a3b8" fontSize={11} />
                    <YAxis stroke="#94a3b8" fontSize={11} />
                    <Tooltip contentStyle={{ backgroundColor: "#0b1221", borderColor: "#1e293b", fontSize: 12 }} />
                    <Bar dataKey="total_debt" name="Total Debt" fill="#f43f5e" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="shareholders_equity" name="Equity" fill="#3b82f6" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>

            <Card className="p-5">
              <h3 className="text-sm font-semibold mb-4">Operating Cash Flow vs. Free Cash Flow (Millions)</h3>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={series}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="period" stroke="#94a3b8" fontSize={11} />
                    <YAxis stroke="#94a3b8" fontSize={11} />
                    <Tooltip contentStyle={{ backgroundColor: "#0b1221", borderColor: "#1e293b", fontSize: 12 }} />
                    <Bar dataKey="operating_cash_flow" name="Operating CF" fill="#10b981" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="free_cash_flow" name="Free Cash Flow" fill="#06b6d4" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>
          </div>
        </>
      )}
    </AppShell>
  );
}
