"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Calculator } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Badge, Card, EmptyState, Skeleton, TooltipInfo } from "@/components/ui";
import { useApp } from "@/components/AppContext";
import { apiFetch } from "@/lib/api";
import { FinancialRatioItem } from "@/lib/types";

const CATEGORIES = [
  { key: "all", label: "All Categories" },
  { key: "profitability", label: "Profitability" },
  { key: "liquidity", label: "Liquidity" },
  { key: "solvency", label: "Solvency" },
  { key: "efficiency", label: "Efficiency" },
  { key: "valuation", label: "Valuation" },
];

export default function FinancialRatiosPage() {
  const { explanationMode, notify } = useApp();
  const [ratios, setRatios] = useState<FinancialRatioItem[]>([]);
  const [companies, setCompanies] = useState<Array<{ id: string; name: string }>>([]);
  const [companyId, setCompanyId] = useState("");
  const [category, setCategory] = useState("all");
  const [loading, setLoading] = useState(true);

  const loadRatios = useCallback(async () => {
    setLoading(true);
    try {
      const compRes = await apiFetch<{ items: Array<{ id: string; name: string }> }>("/api/financial/companies");
      setCompanies(compRes.items);
      const params = new URLSearchParams();
      if (companyId) params.set("company_id", companyId);
      if (category !== "all") params.set("category", category);
      const res = await apiFetch<{ items: FinancialRatioItem[] }>(`/api/financial/ratios?${params.toString()}`);
      setRatios(res.items);
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Failed to load financial ratios.");
    } finally {
      setLoading(false);
    }
  }, [companyId, category, notify]);

  useEffect(() => {
    loadRatios();
  }, [loadRatios]);

  return (
    <AppShell
      title="Financial Ratio Engine"
      subtitle={`Showing ${explanationMode === "simple" ? "Simple (Beginner-Friendly)" : "Professional (Analytical)"} explanations`}
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-1.5">
          {CATEGORIES.map((c) => (
            <button
              key={c.key}
              type="button"
              onClick={() => setCategory(c.key)}
              className={`px-3 py-1.5 rounded-xl text-xs font-medium border transition-colors ${
                category === c.key
                  ? "bg-blue-600 text-white border-blue-500"
                  : "bg-white dark:bg-[#0b1221] border-slate-200 dark:border-slate-800 text-slate-600 dark:text-slate-300"
              }`}
            >
              {c.label}
            </button>
          ))}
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
      </div>

      {loading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {[1, 2, 3, 4].map((i) => (
            <Skeleton key={i} className="h-44 rounded-2xl" />
          ))}
        </div>
      ) : ratios.length === 0 ? (
        <EmptyState
          icon={Calculator}
          title="No calculated ratios available"
          description="Upload financial statements to automatically calculate Profitability, Liquidity, Solvency, Efficiency, and Valuation ratios."
        />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {ratios.map((r) => (
            <Card key={r.id} className="p-5 flex flex-col justify-between space-y-3">
              <div>
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="text-[11px] uppercase tracking-wider text-cyan-500 font-semibold">
                      {r.company_name} · {r.period_label} · {r.category}
                    </p>
                    <h3 className="text-base font-semibold mt-0.5 flex items-center">
                      {r.ratio_name}
                      <TooltipInfo text={`Formula: ${r.formula}`} />
                    </h3>
                  </div>
                  <div className="text-right">
                    {r.status === "calculated" && r.value !== null ? (
                      <span className="text-2xl font-bold text-slate-900 dark:text-white">
                        {r.value.toLocaleString()}
                        <span className="text-sm font-medium text-cyan-400 ml-0.5">
                          {r.unit === "%" || r.unit === "x" ? r.unit : ` ${r.unit}`}
                        </span>
                      </span>
                    ) : (
                      <Badge variant="warning">Unavailable</Badge>
                    )}
                  </div>
                </div>

                <p className="mt-2 text-xs text-slate-600 dark:text-slate-300 leading-relaxed">
                  {explanationMode === "simple" ? r.simple_explanation : r.professional_explanation}
                </p>
              </div>

              <div className="pt-3 border-t border-slate-200 dark:border-slate-800/80 text-[11px] space-y-1.5">
                <p className="text-slate-400">
                  <strong>Formula:</strong> {r.formula}
                </p>
                {Object.keys(r.inputs_used).length > 0 && (
                  <p className="text-slate-400 font-mono">
                    <strong>Inputs:</strong>{" "}
                    {Object.entries(r.inputs_used)
                      .map(([k, v]) => `${k}=${typeof v === "number" ? v.toLocaleString() : v}`)
                      .join(", ")}
                  </p>
                )}
                {r.missing_inputs.length > 0 && (
                  <p className="text-amber-400">
                    <strong>Missing inputs:</strong> {r.missing_inputs.join(", ")}
                  </p>
                )}
                {r.calculation_notes && (
                  <p className="text-slate-500 italic">{r.calculation_notes}</p>
                )}
                {r.source_references.length > 0 && (
                  <div className="flex flex-wrap gap-2 pt-1">
                    {r.source_references.map((src, i) =>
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
      )}
    </AppShell>
  );
}
