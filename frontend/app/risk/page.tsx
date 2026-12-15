"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { ShieldAlert } from "lucide-react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { AppShell } from "@/components/AppShell";
import { Badge, Card, EmptyState, Skeleton } from "@/components/ui";
import { useApp } from "@/components/AppContext";
import { apiFetch } from "@/lib/api";

interface RiskAssessmentItem {
  id: string;
  period_label: string;
  risk_category: string;
  risk_level: string;
  score: number | null;
  indicators: string[];
  threshold_rules: Record<string, string>;
  explanation: string;
  source_references: Array<{ document_id?: string; document_name?: string; page?: number }>;
}

export default function RiskDashboardPage() {
  const { notify } = useApp();
  const [companies, setCompanies] = useState<Array<{ id: string; name: string }>>([]);
  const [companyId, setCompanyId] = useState("");
  const [disclaimer, setDisclaimer] = useState("");
  const [assessments, setAssessments] = useState<RiskAssessmentItem[]>([]);
  const [trend, setTrend] = useState<Array<Record<string, unknown>>>([]);
  const [loading, setLoading] = useState(true);

  const loadRisk = useCallback(async () => {
    setLoading(true);
    try {
      const compRes = await apiFetch<{ items: Array<{ id: string; name: string }> }>("/api/financial/companies");
      setCompanies(compRes.items);
      const activeId = companyId || compRes.items[0]?.id || "";
      if (!activeId) {
        setAssessments([]);
        setLoading(false);
        return;
      }
      if (!companyId) setCompanyId(activeId);

      const res = await apiFetch<{
        disclaimer: string;
        assessments: RiskAssessmentItem[];
        trend: Array<Record<string, unknown>>;
      }>(`/api/risk/${activeId}`);
      setDisclaimer(res.disclaimer);
      setAssessments(res.assessments);
      setTrend(res.trend);
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Failed to load risk intelligence.");
    } finally {
      setLoading(false);
    }
  }, [companyId, notify]);

  useEffect(() => {
    loadRisk();
  }, [loadRisk]);

  return (
    <AppShell
      title="Financial Risk Intelligence"
      subtitle="Explainable threshold-based risk indicators across Liquidity, Debt, Profitability, Cash Flow, Revenue, and Reporting"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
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
      </div>

      {disclaimer && (
        <div className="p-3.5 rounded-2xl bg-amber-950/20 border border-amber-500/30 text-xs text-amber-200">
          <strong>Methodology Notice:</strong> {disclaimer}
        </div>
      )}

      {loading ? (
        <Skeleton className="h-80 rounded-2xl" />
      ) : assessments.length === 0 ? (
        <EmptyState
          icon={ShieldAlert}
          title="No risk assessments available"
          description="Analyze a financial statement to compute explainable risk indicators across all 6 risk categories."
        />
      ) : (
        <>
          {trend.length > 0 && (
            <Card className="p-5">
              <h2 className="text-sm font-semibold mb-4">Heuristic Risk Score Trend (0 = Low Risk, 100 = Elevated Risk)</h2>
              <div className="h-60">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={trend}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="period" stroke="#94a3b8" fontSize={11} />
                    <YAxis domain={[0, 100]} stroke="#94a3b8" fontSize={11} />
                    <Tooltip contentStyle={{ backgroundColor: "#0b1221", borderColor: "#1e293b", fontSize: 12 }} />
                    <Line type="monotone" dataKey="overall_heuristic_index" name="Overall Heuristic Index" stroke="#f59e0b" strokeWidth={2.5} />
                    <Line type="monotone" dataKey="debt" name="Debt Risk" stroke="#f43f5e" strokeWidth={1.5} />
                    <Line type="monotone" dataKey="liquidity" name="Liquidity Risk" stroke="#06b6d4" strokeWidth={1.5} />
                    <Line type="monotone" dataKey="cash_flow" name="Cash Flow Risk" stroke="#8b5cf6" strokeWidth={1.5} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </Card>
          )}

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {assessments.map((rk) => (
              <Card key={rk.id} className="p-5 flex flex-col justify-between space-y-3">
                <div>
                  <div className="flex items-center justify-between gap-2">
                    <h3 className="text-sm font-semibold capitalize">
                      {rk.risk_category.replace("_", " ")} Risk
                    </h3>
                    <Badge
                      variant={
                        rk.risk_level === "critical" || rk.risk_level === "high"
                          ? "danger"
                          : rk.risk_level === "medium"
                          ? "warning"
                          : rk.risk_level === "low"
                          ? "success"
                          : "neutral"
                      }
                    >
                      {rk.risk_level.replace("_", " ")}
                      {rk.score !== null ? ` (${rk.score}/100)` : ""}
                    </Badge>
                  </div>
                  <p className="mt-2 text-xs text-slate-300 leading-relaxed">{rk.explanation}</p>
                  <ul className="mt-3 space-y-1 text-[11px] text-slate-400">
                    {rk.indicators.map((ind, i) => (
                      <li key={i}>• {ind}</li>
                    ))}
                  </ul>
                </div>

                <div className="pt-3 border-t border-slate-800/70 text-[11px] space-y-1 text-slate-500">
                  <p className="font-semibold text-slate-400">Documented Thresholds:</p>
                  {Object.entries(rk.threshold_rules).map(([lvl, desc]) => (
                    <p key={lvl}>
                      <span className="uppercase">{lvl}:</span> {desc}
                    </p>
                  ))}
                  {rk.source_references.length > 0 && (
                    <div className="flex flex-wrap gap-2 pt-1">
                      {rk.source_references.map((src, i) =>
                        src.document_id ? (
                          <Link
                            key={i}
                            href={`/documents/${src.document_id}?page=${src.page || 1}`}
                            className="text-cyan-400 hover:underline"
                          >
                            [{src.document_name || "Source"}, p.{src.page || 1}]
                          </Link>
                        ) : null
                      )}
                    </div>
                  )}
                </div>
              </Card>
            ))}
          </div>
        </>
      )}
    </AppShell>
  );
}
