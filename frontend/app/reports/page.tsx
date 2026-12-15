"use client";

import React, { useCallback, useEffect, useState } from "react";
import { BarChart3, ChevronDown, ChevronUp, Download, FileSpreadsheet, Plus, Trash2 } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Badge, Card, ConfirmDialog, EmptyState, Skeleton } from "@/components/ui";
import { useApp } from "@/components/AppContext";
import { apiFetch, downloadAuthenticatedFile } from "@/lib/api";

interface ReportItem {
  id: string;
  company_id: string;
  company_name: string;
  title: string;
  period_labels: string[];
  sections: Record<string, string | string[]>;
  has_pdf: boolean;
  has_excel: boolean;
  created_at: string;
}

export default function ResearchReportsPage() {
  const { notify } = useApp();
  const [reports, setReports] = useState<ReportItem[]>([]);
  const [companies, setCompanies] = useState<Array<{ id: string; name: string }>>([]);
  const [companyId, setCompanyId] = useState("");
  const [customTitle, setCustomTitle] = useState("");
  const [periodsInput, setPeriodsInput] = useState("");
  const [compareIds, setCompareIds] = useState<string[]>([]);
  const [generating, setGenerating] = useState(false);
  const [loading, setLoading] = useState(true);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<ReportItem | null>(null);

  const loadReports = useCallback(async () => {
    setLoading(true);
    try {
      const [compRes, repRes] = await Promise.all([
        apiFetch<{ items: Array<{ id: string; name: string }> }>("/api/financial/companies"),
        apiFetch<{ items: ReportItem[] }>("/api/reports"),
      ]);
      setCompanies(compRes.items);
      if (compRes.items.length > 0 && !companyId) {
        setCompanyId(compRes.items[0].id);
      }
      setReports(repRes.items);
      if (repRes.items.length > 0 && !expandedId) {
        setExpandedId(repRes.items[0].id);
      }
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Failed to load reports.");
    } finally {
      setLoading(false);
    }
  }, [companyId, expandedId, notify]);

  useEffect(() => {
    loadReports();
  }, [loadReports]);

  async function handleGenerate(e: React.FormEvent) {
    e.preventDefault();
    if (!companyId) {
      notify("error", "Select a company first.");
      return;
    }
    setGenerating(true);
    try {
      const periods = periodsInput
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
      const created = await apiFetch<{ id: string }>("/api/reports/generate", {
        method: "POST",
        body: JSON.stringify({
          company_id: companyId,
          title: customTitle.trim() || null,
          period_labels: periods.length > 0 ? periods : null,
          comparison_company_ids: compareIds.length > 0 ? compareIds : null,
        }),
      });
      notify("success", "15-section research report generated (PDF & Excel ready).");
      setCustomTitle("");
      setPeriodsInput("");
      setExpandedId(created.id);
      await loadReports();
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Failed to generate report.");
    } finally {
      setGenerating(false);
    }
  }

  async function handleDelete() {
    if (!deleteTarget) return;
    try {
      await apiFetch(`/api/reports/${deleteTarget.id}`, { method: "DELETE" });
      notify("info", "Report deleted.");
      setDeleteTarget(null);
      await loadReports();
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Delete failed.");
    }
  }

  return (
    <AppShell
      title="AI-Generated Financial Research Reports"
      subtitle="Generate 15-section institutional research reports with downloadable PDF and Excel workbooks"
    >
      <Card className="p-5">
        <form onSubmit={handleGenerate} className="space-y-4">
          <h2 className="text-sm font-semibold flex items-center gap-2">
            <Plus className="w-4 h-4 text-cyan-400" />
            Generate New Research Report
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <div>
              <label className="block text-[11px] font-medium text-slate-400 mb-1">Primary Company</label>
              <select
                value={companyId}
                onChange={(e) => setCompanyId(e.target.value)}
                className="w-full px-3 py-2 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-700 text-xs"
              >
                {companies.length === 0 && <option value="">No companies</option>}
                {companies.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-[11px] font-medium text-slate-400 mb-1">Report Title (Optional)</label>
              <input
                type="text"
                value={customTitle}
                onChange={(e) => setCustomTitle(e.target.value)}
                placeholder="Auto-generated if blank"
                className="w-full px-3 py-2 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-700 text-xs"
              />
            </div>
            <div>
              <label className="block text-[11px] font-medium text-slate-400 mb-1">Reporting Periods (Optional, comma-separated)</label>
              <input
                type="text"
                value={periodsInput}
                onChange={(e) => setPeriodsInput(e.target.value)}
                placeholder="e.g. FY2024, FY2025"
                className="w-full px-3 py-2 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-700 text-xs"
              />
            </div>
          </div>

          {companies.length > 1 && (
            <div>
              <p className="text-[11px] font-medium text-slate-400 mb-1.5">Include Peer Comparison (Optional)</p>
              <div className="flex flex-wrap gap-2">
                {companies
                  .filter((c) => c.id !== companyId)
                  .map((c) => {
                    const active = compareIds.includes(c.id);
                    return (
                      <button
                        key={c.id}
                        type="button"
                        onClick={() =>
                          setCompareIds((prev) => (prev.includes(c.id) ? prev.filter((x) => x !== c.id) : [...prev, c.id]))
                        }
                        className={`px-3 py-1 rounded-xl text-xs border ${
                          active
                            ? "bg-blue-600/20 border-cyan-500 text-cyan-300"
                            : "border-slate-300 dark:border-slate-700 text-slate-400"
                        }`}
                      >
                        {c.name}
                      </button>
                    );
                  })}
              </div>
            </div>
          )}

          <div className="flex justify-end">
            <button
              type="submit"
              disabled={generating || !companyId}
              className="px-5 py-2 rounded-xl bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white text-xs font-semibold"
            >
              {generating ? "Generating Report..." : "Generate Report"}
            </button>
          </div>
        </form>
      </Card>

      {loading ? (
        <Skeleton className="h-64 rounded-2xl" />
      ) : reports.length === 0 ? (
        <EmptyState
          icon={BarChart3}
          title="No research reports generated yet"
          description="Select an analyzed company above to compile a traceable 15-section PDF & Excel research report."
        />
      ) : (
        <div className="space-y-4">
          {reports.map((rep) => {
            const isOpen = expandedId === rep.id;
            return (
              <Card key={rep.id} className="p-5 space-y-4">
                <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="text-base font-semibold">{rep.title}</h3>
                      <Badge variant="info">{rep.company_name}</Badge>
                    </div>
                    <p className="text-xs text-slate-400 mt-0.5">
                      Periods: {rep.period_labels.join(", ") || "All"} · Generated{" "}
                      {new Date(rep.created_at).toLocaleString()}
                    </p>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    {rep.has_pdf && (
                      <button
                        type="button"
                        onClick={() =>
                          downloadAuthenticatedFile(
                            `/api/reports/${rep.id}/download?format=pdf`,
                            `${rep.title.slice(0, 40)}.pdf`
                          )
                        }
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-blue-600 hover:bg-blue-500 text-white text-xs font-medium"
                      >
                        <Download className="w-3.5 h-3.5" />
                        PDF
                      </button>
                    )}
                    {rep.has_excel && (
                      <button
                        type="button"
                        onClick={() =>
                          downloadAuthenticatedFile(
                            `/api/reports/${rep.id}/download?format=excel`,
                            `${rep.title.slice(0, 40)}.xlsx`
                          )
                        }
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-medium"
                      >
                        <FileSpreadsheet className="w-3.5 h-3.5" />
                        Excel
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => setExpandedId(isOpen ? null : rep.id)}
                      className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl border border-slate-300 dark:border-slate-700 text-xs"
                    >
                      {isOpen ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
                      {isOpen ? "Hide" : "Preview"}
                    </button>
                    <button
                      type="button"
                      onClick={() => setDeleteTarget(rep)}
                      className="p-2 rounded-xl text-rose-400 hover:bg-rose-500/10"
                      aria-label="Delete report"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                </div>

                {isOpen && (
                  <div className="pt-4 border-t border-slate-800 grid grid-cols-1 md:grid-cols-2 gap-4">
                    {Object.entries(rep.sections).map(([secTitle, content]) => (
                      <div key={secTitle} className="p-3.5 rounded-xl bg-slate-900/50 border border-slate-800/80 text-xs">
                        <h4 className="font-semibold text-cyan-300 mb-1.5">{secTitle}</h4>
                        {Array.isArray(content) ? (
                          <ul className="space-y-1 text-slate-300">
                            {content.map((line, i) => (
                              <li key={i}>• {line}</li>
                            ))}
                          </ul>
                        ) : (
                          <p className="text-slate-300 leading-relaxed">{content}</p>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </Card>
            );
          })}
        </div>
      )}

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title="Delete Research Report?"
        message={`Permanently delete "${deleteTarget?.title}" and its exported PDF/Excel files?`}
        confirmLabel="Delete Report"
        onConfirm={handleDelete}
        onCancel={() => setDeleteTarget(null)}
      />
    </AppShell>
  );
}
