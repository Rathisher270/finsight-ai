"use client";

import React, { useEffect, useState } from "react";
import { AlertTriangle, GitCompare } from "lucide-react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { AppShell } from "@/components/AppShell";
import { Badge, Card, EmptyState } from "@/components/ui";
import { useApp } from "@/components/AppContext";
import { apiFetch } from "@/lib/api";

interface CompanyOption {
  id: string;
  name: string;
  default_currency: string;
}

interface CompareRow {
  company_id: string;
  company_name: string;
  ticker?: string;
  period_label: string;
  currency: string;
  data_availability_pct: number;
  metrics: Record<string, number | null>;
}

const METRIC_LABELS: Array<{ key: string; label: string; suffix?: string }> = [
  { key: "revenue", label: "Revenue (M)" },
  { key: "revenue_growth_pct", label: "Revenue Growth", suffix: "%" },
  { key: "net_profit", label: "Net Profit (M)" },
  { key: "net_profit_margin_pct", label: "Net Profit Margin", suffix: "%" },
  { key: "gross_profit_margin_pct", label: "Gross Profit Margin", suffix: "%" },
  { key: "roe_pct", label: "ROE", suffix: "%" },
  { key: "roa_pct", label: "ROA", suffix: "%" },
  { key: "current_ratio", label: "Current Ratio", suffix: "x" },
  { key: "debt_to_equity", label: "Debt-to-Equity", suffix: "x" },
  { key: "operating_cash_flow", label: "Operating Cash Flow (M)" },
  { key: "free_cash_flow", label: "Free Cash Flow (M)" },
];

export default function CompanyComparisonPage() {
  const { notify } = useApp();
  const [companies, setCompanies] = useState<CompanyOption[]>([]);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [periodLabel, setPeriodLabel] = useState("");
  const [targetCurrency, setTargetCurrency] = useState("");
  const [fxRatePair, setFxRatePair] = useState("INR_TO_USD");
  const [fxRateVal, setFxRateVal] = useState("");
  const [result, setResult] = useState<{ companies: CompareRow[]; warnings: string[]; highlights: string[] } | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    apiFetch<{ items: CompanyOption[] }>("/api/financial/companies")
      .then((res) => {
        setCompanies(res.items);
        if (res.items.length >= 2) {
          setSelectedIds([res.items[0].id, res.items[1].id]);
        }
      })
      .catch(() => {});
  }, []);

  function toggleCompany(id: string) {
    setSelectedIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  }

  async function runComparison(e: React.FormEvent) {
    e.preventDefault();
    if (selectedIds.length < 2) {
      notify("error", "Select at least two companies to compare.");
      return;
    }
    setLoading(true);
    try {
      const fxRates: Record<string, number> = {};
      if (targetCurrency && fxRateVal && Number(fxRateVal) > 0) {
        fxRates[fxRatePair] = Number(fxRateVal);
      }
      const res = await apiFetch<{ companies: CompareRow[]; warnings: string[]; highlights: string[] }>(
        "/api/companies/compare",
        {
          method: "POST",
          body: JSON.stringify({
            company_ids: selectedIds,
            period_label: periodLabel.trim() || null,
            target_currency: targetCurrency.trim() || null,
            fx_rates: Object.keys(fxRates).length ? fxRates : null,
          }),
        }
      );
      setResult(res);
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Comparison failed.");
    } finally {
      setLoading(false);
    }
  }

  const chartData = result
    ? result.companies.map((c) => ({
        name: c.company_name.slice(0, 18),
        net_margin: c.metrics.net_profit_margin_pct,
        gross_margin: c.metrics.gross_profit_margin_pct,
        roe: c.metrics.roe_pct,
      }))
    : [];

  return (
    <AppShell
      title="Company Comparison Engine"
      subtitle="Side-by-side peer benchmarking with period alignment and FX discipline"
    >
      <Card className="p-5">
        <form onSubmit={runComparison} className="space-y-4">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-2">
              Select 2 or More Companies
            </p>
            {companies.length < 2 ? (
              <p className="text-xs text-amber-400">
                At least 2 companies are needed in your workspace. Upload another company&apos;s report or load the Demo Workspace from Dashboard.
              </p>
            ) : (
              <div className="flex flex-wrap gap-2">
                {companies.map((c) => {
                  const active = selectedIds.includes(c.id);
                  return (
                    <button
                      key={c.id}
                      type="button"
                      onClick={() => toggleCompany(c.id)}
                      className={`px-3 py-1.5 rounded-xl text-xs font-medium border transition-colors ${
                        active
                          ? "bg-blue-600/20 border-cyan-500 text-cyan-200"
                          : "border-slate-300 dark:border-slate-700 text-slate-400"
                      }`}
                    >
                      {c.name} ({c.default_currency})
                    </button>
                  );
                })}
              </div>
            )}
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
            <input
              type="text"
              value={periodLabel}
              onChange={(e) => setPeriodLabel(e.target.value)}
              placeholder="Period (optional, e.g. FY2025)"
              className="px-3 py-2 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-700 text-xs"
            />
            <input
              type="text"
              value={targetCurrency}
              onChange={(e) => setTargetCurrency(e.target.value)}
              placeholder="Normalize Currency (e.g. USD)"
              className="px-3 py-2 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-700 text-xs"
            />
            <input
              type="text"
              value={fxRatePair}
              onChange={(e) => setFxRatePair(e.target.value)}
              placeholder="FX Pair (INR_TO_USD)"
              className="px-3 py-2 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-700 text-xs"
            />
            <input
              type="number"
              step="any"
              value={fxRateVal}
              onChange={(e) => setFxRateVal(e.target.value)}
              placeholder="Verified FX Rate (e.g. 0.012)"
              className="px-3 py-2 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-700 text-xs"
            />
          </div>

          <div className="flex justify-end">
            <button
              type="submit"
              disabled={loading || selectedIds.length < 2}
              className="px-5 py-2 rounded-xl bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white text-xs font-semibold"
            >
              {loading ? "Comparing..." : "Run Comparison"}
            </button>
          </div>
        </form>
      </Card>

      {!result ? (
        <EmptyState
          icon={GitCompare}
          title="Select companies to compare"
          description="FinSight AI never compares mismatched currencies silently or fabricates exchange rates."
        />
      ) : (
        <div className="space-y-6">
          {result.warnings.length > 0 && (
            <Card className="p-4 border-amber-500/40 bg-amber-950/20 space-y-1">
              {result.warnings.map((w, i) => (
                <p key={i} className="text-xs text-amber-300 flex items-center gap-2">
                  <AlertTriangle className="w-4 h-4 shrink-0" />
                  {w}
                </p>
              ))}
            </Card>
          )}

          {result.highlights.length > 0 && (
            <Card className="p-5 border-cyan-500/30 bg-cyan-950/15 space-y-1.5">
              <h3 className="text-sm font-semibold text-cyan-300">AI Comparison Highlights</h3>
              {result.highlights.map((h, i) => (
                <p key={i} className="text-xs text-slate-200">• {h}</p>
              ))}
            </Card>
          )}

          <Card className="overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="bg-slate-100 dark:bg-slate-900 border-b border-slate-800">
                  <tr>
                    <th className="px-4 py-3">Metric</th>
                    {result.companies.map((c) => (
                      <th key={c.company_id} className="px-4 py-3 text-right">
                        <div>{c.company_name}</div>
                        <div className="text-[10px] font-normal text-slate-400">
                          {c.period_label} · {c.currency} ·{" "}
                          <Badge variant={c.data_availability_pct >= 75 ? "success" : "warning"}>
                            {c.data_availability_pct}% data
                          </Badge>
                        </div>
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {METRIC_LABELS.map((ml) => (
                    <tr key={ml.key} className="border-b border-slate-800/60">
                      <td className="px-4 py-2.5 font-medium">{ml.label}</td>
                      {result.companies.map((c) => {
                        const v = c.metrics[ml.key];
                        return (
                          <td key={c.company_id} className="px-4 py-2.5 text-right font-mono">
                            {v !== null && v !== undefined
                              ? `${ml.suffix ? "" : c.currency + " "}${v.toLocaleString()}${ml.suffix || ""}`
                              : "Unavailable"}
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>

          <Card className="p-5">
            <h3 className="text-sm font-semibold mb-4">Profitability & Return Comparison (%)</h3>
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="name" stroke="#94a3b8" fontSize={11} />
                  <YAxis stroke="#94a3b8" fontSize={11} unit="%" />
                  <Tooltip contentStyle={{ backgroundColor: "#0b1221", borderColor: "#1e293b", fontSize: 12 }} />
                  <Legend />
                  <Bar dataKey="gross_margin" name="Gross Margin %" fill="#3b82f6" />
                  <Bar dataKey="net_margin" name="Net Margin %" fill="#06b6d4" />
                  <Bar dataKey="roe" name="ROE %" fill="#8b5cf6" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </Card>
        </div>
      )}
    </AppShell>
  );
}
