"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, Download, Shield } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Badge, Card, EmptyState, Skeleton } from "@/components/ui";
import { useApp } from "@/components/AppContext";
import { apiFetch, downloadAuthenticatedFile } from "@/lib/api";
import { AnomalyItem } from "@/lib/types";

export default function AnomalyDetectionPage() {
  const { notify } = useApp();
  const [items, setItems] = useState<AnomalyItem[]>([]);
  const [companies, setCompanies] = useState<Array<{ id: string; name: string }>>([]);
  const [companyId, setCompanyId] = useState("");
  const [severity, setSeverity] = useState("all");
  const [reviewFilter, setReviewFilter] = useState("all");
  const [loading, setLoading] = useState(true);

  const [reviewing, setReviewing] = useState<AnomalyItem | null>(null);
  const [newStatus, setNewStatus] = useState<"open" | "investigated" | "dismissed">("investigated");
  const [notes, setNotes] = useState("");
  const [dismissReason, setDismissReason] = useState("");

  const loadAnomalies = useCallback(async () => {
    setLoading(true);
    try {
      const compRes = await apiFetch<{ items: Array<{ id: string; name: string }> }>("/api/financial/companies");
      setCompanies(compRes.items);

      const params = new URLSearchParams();
      if (companyId) params.set("company_id", companyId);
      if (severity !== "all") params.set("severity", severity);
      if (reviewFilter !== "all") params.set("review_status", reviewFilter);

      const res = await apiFetch<{ items: AnomalyItem[] }>(`/api/financial/anomalies?${params.toString()}`);
      setItems(res.items);
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Failed to load anomalies.");
    } finally {
      setLoading(false);
    }
  }, [companyId, severity, reviewFilter, notify]);

  useEffect(() => {
    loadAnomalies();
  }, [loadAnomalies]);

  async function submitReview(e: React.FormEvent) {
    e.preventDefault();
    if (!reviewing) return;
    try {
      await apiFetch(`/api/financial/anomalies/${reviewing.id}`, {
        method: "PATCH",
        body: JSON.stringify({
          review_status: newStatus,
          reviewer_notes: notes || null,
          dismiss_reason: newStatus === "dismissed" ? dismissReason || null : null,
        }),
      });
      notify("success", "Anomaly status updated.");
      setReviewing(null);
      await loadAnomalies();
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Failed to update anomaly.");
    }
  }

  return (
    <AppShell
      title="Financial Anomaly Detection"
      subtitle="ML (Isolation Forest), Z-Score, IQR, and financial validation signals"
      actions={
        <button
          type="button"
          onClick={() =>
            downloadAuthenticatedFile(
              `/api/financial/anomalies/export${companyId ? `?company_id=${companyId}` : ""}`,
              "finsight_anomalies_report.csv"
            )
          }
          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-slate-300 dark:border-slate-700 text-xs font-medium hover:border-cyan-500/40"
        >
          <Download className="w-3.5 h-3.5" />
          Export CSV
        </button>
      }
    >
      <div className="p-3.5 rounded-2xl bg-slate-900/70 border border-slate-800 flex items-center gap-2.5 text-xs text-slate-300">
        <Shield className="w-4 h-4 text-cyan-400 shrink-0" />
        <span>
          <strong>Analytical Guidance:</strong> Anomalies represent statistical or accounting investigation signals — never proof of fraud or misconduct. Review supporting source pages before drawing conclusions.
        </span>
      </div>

      <div className="flex flex-wrap items-center gap-3">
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
          value={severity}
          onChange={(e) => setSeverity(e.target.value)}
          className="px-3 py-2 rounded-xl bg-white dark:bg-[#0b1221] border border-slate-200 dark:border-slate-800 text-xs"
        >
          <option value="all">All Severities</option>
          <option value="critical">Critical</option>
          <option value="high">High</option>
          <option value="medium">Medium</option>
          <option value="low">Low</option>
        </select>

        <select
          value={reviewFilter}
          onChange={(e) => setReviewFilter(e.target.value)}
          className="px-3 py-2 rounded-xl bg-white dark:bg-[#0b1221] border border-slate-200 dark:border-slate-800 text-xs"
        >
          <option value="all">All Review States</option>
          <option value="open">Open</option>
          <option value="investigated">Investigated</option>
          <option value="dismissed">Dismissed</option>
        </select>
      </div>

      {loading ? (
        <Skeleton className="h-72 rounded-2xl" />
      ) : items.length === 0 ? (
        <EmptyState
          icon={AlertTriangle}
          title="No anomalies matching filters"
          description="Either no unusual movements were flagged or all signals have been filtered out."
        />
      ) : (
        <div className="space-y-3">
          {items.map((a) => (
            <Card key={a.id} className="p-5 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
              <div className="space-y-1.5 min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <h3 className="text-sm font-semibold">{a.title}</h3>
                  <Badge variant={a.severity === "critical" || a.severity === "high" ? "danger" : a.severity === "medium" ? "warning" : "info"}>
                    {a.severity}
                  </Badge>
                  <Badge variant="violet">{a.detection_method}</Badge>
                  <Badge variant={a.review_status === "investigated" ? "success" : a.review_status === "dismissed" ? "neutral" : "warning"}>
                    {a.review_status}
                  </Badge>
                </div>

                <p className="text-xs text-slate-400">
                  <strong>{a.company_name}</strong> · {a.period_label} · {a.metric_name}
                  {a.actual_value !== null ? ` · Actual: ${a.actual_value.toLocaleString()}M` : ""}
                  {a.previous_value !== null ? ` · Prior: ${a.previous_value.toLocaleString()}M` : ""}
                  {a.percentage_change !== null ? ` (${a.percentage_change > 0 ? "+" : ""}${a.percentage_change}%)` : ""}
                  {a.z_score !== null ? ` · Score/Z: ${a.z_score}` : ""}
                </p>

                <p className="text-xs text-slate-300 leading-relaxed">{a.explanation}</p>
                {a.reviewer_notes && (
                  <p className="text-xs text-emerald-400">
                    <CheckCircle2 className="w-3 h-3 inline mr-1" />
                    Reviewer Note: {a.reviewer_notes}
                  </p>
                )}
              </div>

              <button
                type="button"
                onClick={() => {
                  setReviewing(a);
                  setNewStatus(a.review_status === "open" ? "investigated" : a.review_status);
                  setNotes(a.reviewer_notes || "");
                  setDismissReason(a.dismiss_reason || "");
                }}
                className="px-4 py-2 rounded-xl bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 text-xs font-medium shrink-0"
              >
                Review Signal
              </button>
            </Card>
          ))}
        </div>
      )}

      {reviewing && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm p-4">
          <div className="w-full max-w-md rounded-2xl bg-white dark:bg-[#0b1221] border border-slate-200 dark:border-slate-800 p-6 shadow-2xl">
            <h3 className="text-base font-semibold">Review Anomaly Signal</h3>
            <p className="text-xs text-slate-400 mt-1">{reviewing.title} ({reviewing.period_label})</p>
            <form onSubmit={submitReview} className="mt-4 space-y-3">
              <div>
                <label className="block text-xs font-medium mb-1">Status</label>
                <select
                  value={newStatus}
                  onChange={(e) => setNewStatus(e.target.value as "open" | "investigated" | "dismissed")}
                  className="w-full px-3 py-2 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-300 dark:border-slate-700 text-xs"
                >
                  <option value="investigated">Mark as Investigated</option>
                  <option value="dismissed">Dismiss with Reason</option>
                  <option value="open">Keep Open</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium mb-1">Analyst Notes</label>
                <textarea
                  rows={3}
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  placeholder="Document findings from footnote review..."
                  className="w-full px-3 py-2 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-300 dark:border-slate-700 text-xs"
                />
              </div>
              {newStatus === "dismissed" && (
                <div>
                  <label className="block text-xs font-medium mb-1">Dismissal Reason</label>
                  <input
                    type="text"
                    required
                    value={dismissReason}
                    onChange={(e) => setDismissReason(e.target.value)}
                    placeholder="e.g., Planned CapEx expansion disclosed on p.14"
                    className="w-full px-3 py-2 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-300 dark:border-slate-700 text-xs"
                  />
                </div>
              )}
              <div className="pt-3 flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setReviewing(null)}
                  className="px-4 py-2 rounded-xl border border-slate-300 dark:border-slate-700 text-xs"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-500 text-white text-xs font-medium"
                >
                  Save Review
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </AppShell>
  );
}
