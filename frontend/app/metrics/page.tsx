"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { CheckCircle2, Edit3, FileSpreadsheet, Search } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Badge, Card, EmptyState, Skeleton } from "@/components/ui";
import { useApp } from "@/components/AppContext";
import { apiFetch } from "@/lib/api";
import { FinancialMetricItem } from "@/lib/types";

export default function FinancialMetricsPage() {
  const { notify } = useApp();
  const [metrics, setMetrics] = useState<FinancialMetricItem[]>([]);
  const [companies, setCompanies] = useState<Array<{ id: string; name: string }>>([]);
  const [companyId, setCompanyId] = useState("");
  const [category, setCategory] = useState("all");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);

  const [editing, setEditing] = useState<FinancialMetricItem | null>(null);
  const [editVal, setEditVal] = useState("");
  const [editScale, setEditScale] = useState("millions");
  const [editCurrency, setEditCurrency] = useState("USD");
  const [editPeriod, setEditPeriod] = useState("FY2025");

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const compRes = await apiFetch<{ items: Array<{ id: string; name: string }> }>("/api/financial/companies");
      setCompanies(compRes.items);

      const params = new URLSearchParams();
      if (companyId) params.set("company_id", companyId);
      if (category !== "all") params.set("category", category);
      if (search.trim()) params.set("search", search.trim());
      const res = await apiFetch<{ items: FinancialMetricItem[] }>(`/api/financial/metrics?${params.toString()}`);
      setMetrics(res.items);
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Failed to load metrics.");
    } finally {
      setLoading(false);
    }
  }, [companyId, category, search, notify]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  function openEdit(m: FinancialMetricItem) {
    setEditing(m);
    setEditVal(m.raw_value !== null ? String(m.raw_value) : "");
    setEditScale(m.unit_scale);
    setEditCurrency(m.currency);
    setEditPeriod(m.period_label);
  }

  async function saveVerification(e: React.FormEvent) {
    e.preventDefault();
    if (!editing) return;
    try {
      const parsed = editVal.trim() === "" ? null : Number(editVal);
      if (parsed !== null && Number.isNaN(parsed)) {
        notify("error", "Please enter a valid numeric value.");
        return;
      }
      await apiFetch(`/api/financial/metrics/${editing.id}`, {
        method: "PUT",
        body: JSON.stringify({
          raw_value: parsed,
          unit_scale: editScale,
          currency: editCurrency,
          period_label: editPeriod,
          is_verified: true,
        }),
      });
      notify("success", "Metric verified & normalized; ratios and risks recomputed.");
      setEditing(null);
      await loadData();
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Failed to update metric.");
    }
  }

  return (
    <AppShell
      title="Extracted Financial Metrics"
      subtitle="Verify, correct units (lakhs, crores, millions, billions), and trace line items to source pages"
    >
      <div className="flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search metric or company..."
            className="w-full pl-9 pr-4 py-2 rounded-xl bg-white dark:bg-[#0b1221] border border-slate-200 dark:border-slate-800 text-xs"
          />
        </div>
        <select
          value={companyId}
          onChange={(e) => setCompanyId(e.target.value)}
          className="px-3 py-2 rounded-xl bg-white dark:bg-[#0b1221] border border-slate-200 dark:border-slate-800 text-xs"
        >
          <option value="">All Companies</option>
          {companies.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>
        <select
          value={category}
          onChange={(e) => setCategory(e.target.value)}
          className="px-3 py-2 rounded-xl bg-white dark:bg-[#0b1221] border border-slate-200 dark:border-slate-800 text-xs"
        >
          <option value="all">All Statements</option>
          <option value="income_statement">Income Statement</option>
          <option value="balance_sheet">Balance Sheet</option>
          <option value="cash_flow">Cash Flow</option>
        </select>
      </div>

      {loading ? (
        <Skeleton className="h-80 rounded-2xl" />
      ) : metrics.length === 0 ? (
        <EmptyState
          icon={FileSpreadsheet}
          title="No financial metrics extracted yet"
          description="Upload a financial document or load the Demo Workspace from the dashboard."
          action={
            <Link href="/documents" className="px-4 py-2 rounded-xl bg-blue-600 text-white text-xs font-medium">
              Upload Document
            </Link>
          }
        />
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="bg-slate-100 dark:bg-slate-900/90 border-b border-slate-200 dark:border-slate-800 text-slate-500 uppercase text-[11px]">
                <tr>
                  <th className="px-4 py-3">Company</th>
                  <th className="px-4 py-3">Statement</th>
                  <th className="px-4 py-3">Metric</th>
                  <th className="px-4 py-3">Period</th>
                  <th className="px-4 py-3 text-right">Reported Value</th>
                  <th className="px-4 py-3 text-right">Normalized (M)</th>
                  <th className="px-4 py-3">Source</th>
                  <th className="px-4 py-3 text-center">Status</th>
                  <th className="px-4 py-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody>
                {metrics.map((m) => (
                  <tr key={m.id} className="border-b border-slate-200/70 dark:border-slate-800/70 hover:bg-slate-50 dark:hover:bg-slate-900/40">
                    <td className="px-4 py-3 font-medium">{m.company_name}</td>
                    <td className="px-4 py-3 capitalize text-slate-400">{m.statement_category.replace("_", " ")}</td>
                    <td className="px-4 py-3 font-semibold">{m.metric_name}</td>
                    <td className="px-4 py-3">{m.period_label}</td>
                    <td className="px-4 py-3 text-right font-mono">
                      {m.raw_value !== null ? `${m.currency} ${m.raw_value.toLocaleString()} ${m.unit_scale}` : "Unavailable"}
                    </td>
                    <td className="px-4 py-3 text-right font-mono text-cyan-500">
                      {m.normalized_millions !== null ? `${m.normalized_millions.toLocaleString()}M` : "—"}
                    </td>
                    <td className="px-4 py-3">
                      {m.document_id ? (
                        <Link
                          href={`/documents/${m.document_id}?page=${m.source_page || 1}`}
                          className="text-cyan-400 hover:underline"
                        >
                          {m.document_name ? `${m.document_name.slice(0, 20)}... ` : ""}p.{m.source_page || 1}
                        </Link>
                      ) : (
                        "—"
                      )}
                    </td>
                    <td className="px-4 py-3 text-center">
                      <Badge variant={m.is_verified ? "success" : "info"}>
                        {m.is_verified ? (
                          <span className="inline-flex items-center gap-1">
                            <CheckCircle2 className="w-3 h-3" /> Verified
                          </span>
                        ) : (
                          `Fact (${Math.round(m.extraction_confidence * 100)}%)`
                        )}
                      </Badge>
                    </td>
                    <td className="px-4 py-3 text-right">
                      <button
                        type="button"
                        onClick={() => openEdit(m)}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border border-slate-300 dark:border-slate-700 hover:border-cyan-500 text-xs"
                      >
                        <Edit3 className="w-3 h-3" />
                        Verify
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {/* Human Verification & Correction Modal */}
      {editing && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm p-4">
          <div className="w-full max-w-md rounded-2xl bg-white dark:bg-[#0b1221] border border-slate-200 dark:border-slate-800 p-6 shadow-2xl">
            <h3 className="text-base font-semibold">Verify & Correct Metric</h3>
            <p className="text-xs text-slate-400 mt-1">
              {editing.company_name} — {editing.metric_name}
            </p>
            <form onSubmit={saveVerification} className="mt-4 space-y-3">
              <div>
                <label className="block text-xs font-medium mb-1">Reported Numeric Value</label>
                <input
                  type="number"
                  step="any"
                  value={editVal}
                  onChange={(e) => setEditVal(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-300 dark:border-slate-700 text-sm"
                />
              </div>
              <div className="grid grid-cols-3 gap-2">
                <div>
                  <label className="block text-xs font-medium mb-1">Scale</label>
                  <select
                    value={editScale}
                    onChange={(e) => setEditScale(e.target.value)}
                    className="w-full px-2.5 py-2 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-300 dark:border-slate-700 text-xs"
                  >
                    <option value="units">units</option>
                    <option value="thousands">thousands</option>
                    <option value="lakhs">lakhs</option>
                    <option value="millions">millions</option>
                    <option value="crores">crores</option>
                    <option value="billions">billions</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-medium mb-1">Currency</label>
                  <input
                    type="text"
                    value={editCurrency}
                    onChange={(e) => setEditCurrency(e.target.value)}
                    className="w-full px-2.5 py-2 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-300 dark:border-slate-700 text-xs"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium mb-1">Period</label>
                  <input
                    type="text"
                    value={editPeriod}
                    onChange={(e) => setEditPeriod(e.target.value)}
                    className="w-full px-2.5 py-2 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-300 dark:border-slate-700 text-xs"
                  />
                </div>
              </div>
              <div className="pt-3 flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setEditing(null)}
                  className="px-4 py-2 rounded-xl border border-slate-300 dark:border-slate-700 text-xs"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-medium"
                >
                  Save & Recompute Ratios
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </AppShell>
  );
}
