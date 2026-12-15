"use client";

import React, { Suspense, useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { AlertTriangle, ArrowLeft, Bot, Download, FileText, Table2 } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Badge, Card, Skeleton } from "@/components/ui";
import { useApp } from "@/components/AppContext";
import { apiFetch, downloadAuthenticatedFile } from "@/lib/api";
import { DocumentItem } from "@/lib/types";

interface DocumentPageData {
  id: string;
  page_number: number;
  section_title: string;
  raw_text: string;
  extracted_tables: Array<{ table_name: string; rows: string[][]; markdown: string }>;
  extraction_method: string;
  ocr_confidence?: number | null;
  status: string;
  error_detail?: string | null;
}

interface DetailResponse {
  document: DocumentItem;
  pages: DocumentPageData[];
  metrics: Array<{
    id: string;
    statement_category: string;
    metric_name: string;
    period_label: string;
    raw_value: number | null;
    currency: string;
    unit_scale: string;
    normalized_millions: number | null;
    source_page?: number | null;
    table_reference?: string | null;
    extraction_confidence: number;
    is_verified: boolean;
  }>;
}

function DocumentAnalysisContent() {
  const params = useParams<{ id: string }>();
  const searchParams = useSearchParams();
  const { notify } = useApp();
  const [data, setData] = useState<DetailResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const initialPage = Number(searchParams.get("page") || "1");
  const [activePage, setActivePage] = useState<number>(initialPage > 0 ? initialPage : 1);

  const loadDetail = useCallback(async () => {
    setLoading(true);
    try {
      const res = await apiFetch<DetailResponse>(`/api/documents/${params.id}`);
      setData(res);
      if (initialPage && res.pages.some((p) => p.page_number === initialPage)) {
        setActivePage(initialPage);
      } else if (res.pages.length > 0) {
        setActivePage(res.pages[0].page_number);
      }
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Failed to load document analysis.");
    } finally {
      setLoading(false);
    }
  }, [params.id, initialPage, notify]);

  useEffect(() => {
    loadDetail();
  }, [loadDetail]);

  const currentPageObj = data?.pages.find((p) => p.page_number === activePage) || data?.pages[0];

  return (
    <AppShell
      title={data?.document.original_filename || "Document Analysis"}
      subtitle={
        data
          ? `${data.document.detected_company_name || "Unassigned"} · ${data.document.detected_period_label || "N/A"} · ${data.document.page_count} page(s)`
          : "Inspecting extracted text, tables, OCR results, and metrics"
      }
      actions={
        <div className="flex items-center gap-2">
          <Link
            href="/documents"
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-slate-300 dark:border-slate-700 text-xs font-medium"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            All Docs
          </Link>
          {data && !data.document.is_demo && (
            <button
              type="button"
              onClick={() =>
                downloadAuthenticatedFile(`/api/documents/${data.document.id}/file`, data.document.original_filename)
              }
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-blue-600 hover:bg-blue-500 text-white text-xs font-medium"
            >
              <Download className="w-3.5 h-3.5" />
              Original
            </button>
          )}
        </div>
      }
    >
      {loading || !data ? (
        <Skeleton className="h-96 rounded-2xl" />
      ) : (
        <>
          {/* Warnings & Failed Pages */}
          {((data.document.failed_pages?.length || 0) > 0 || (data.document.processing_warnings?.length || 0) > 0) && (
            <Card className="p-4 border-amber-500/40 bg-amber-950/20">
              <div className="flex items-start gap-3">
                <AlertTriangle className="w-5 h-5 text-amber-400 shrink-0 mt-0.5" />
                <div className="text-xs space-y-1">
                  <p className="font-semibold text-amber-300">Extraction Diagnostics & Warnings</p>
                  {data.document.failed_pages?.map((fp, i) => (
                    <p key={i} className="text-rose-300">
                      Page {fp.page_number} failed: {fp.error}
                    </p>
                  ))}
                  {data.document.processing_warnings?.map((w, i) => (
                    <p key={i} className="text-amber-200/90">
                      • {w}
                    </p>
                  ))}
                </div>
              </div>
            </Card>
          )}

          <div className="grid grid-cols-1 lg:grid-cols-4 gap-6">
            {/* Page Navigator */}
            <Card className="p-4 lg:col-span-1 space-y-2 max-h-[680px] overflow-y-auto">
              <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-2">
                Pages & Sections ({data.pages.length})
              </h2>
              {data.pages.map((p) => (
                <button
                  key={p.id}
                  type="button"
                  onClick={() => setActivePage(p.page_number)}
                  className={`w-full text-left p-2.5 rounded-xl border text-xs transition-colors ${
                    p.page_number === activePage
                      ? "bg-blue-600/15 border-cyan-500/40 text-cyan-200"
                      : "border-slate-800/60 hover:bg-slate-800/40 text-slate-300"
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="font-semibold">Page {p.page_number}</span>
                    <Badge
                      variant={
                        p.status === "failed"
                          ? "danger"
                          : p.extraction_method === "ocr"
                          ? "violet"
                          : "neutral"
                      }
                    >
                      {p.extraction_method}
                    </Badge>
                  </div>
                  <p className="mt-1 text-[11px] text-slate-400 truncate">{p.section_title}</p>
                </button>
              ))}
            </Card>

            {/* Page Viewer */}
            <div className="lg:col-span-3 space-y-6">
              {currentPageObj && (
                <Card className="p-5 space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
                    <div>
                      <h2 className="text-base font-semibold flex items-center gap-2">
                        <FileText className="w-4 h-4 text-cyan-400" />
                        Page {currentPageObj.page_number}: {currentPageObj.section_title}
                      </h2>
                      <p className="text-xs text-slate-400">
                        Method: {currentPageObj.extraction_method}
                        {currentPageObj.ocr_confidence !== null && currentPageObj.ocr_confidence !== undefined
                          ? ` · OCR Confidence: ${(currentPageObj.ocr_confidence * 100).toFixed(0)}%`
                          : ""}
                      </p>
                    </div>
                    <Link
                      href={`/copilot?company=${data.document.company_id || ""}`}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-cyan-600/20 border border-cyan-500/30 text-cyan-300 text-xs font-medium"
                    >
                      <Bot className="w-3.5 h-3.5" />
                      Ask AI Copilot About This Doc
                    </Link>
                  </div>

                  {currentPageObj.error_detail && (
                    <div className="p-3 rounded-xl bg-rose-950/40 border border-rose-500/30 text-xs text-rose-200">
                      {currentPageObj.error_detail}
                    </div>
                  )}

                  <div>
                    <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-2">
                      Extracted Text
                    </h3>
                    <pre className="whitespace-pre-wrap text-xs leading-relaxed bg-slate-950/60 border border-slate-800 rounded-xl p-4 max-h-80 overflow-y-auto font-mono text-slate-200">
                      {currentPageObj.raw_text || "(No raw text on this page)"}
                    </pre>
                  </div>

                  {currentPageObj.extracted_tables.length > 0 && (
                    <div className="space-y-3">
                      <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400 flex items-center gap-1.5">
                        <Table2 className="w-3.5 h-3.5 text-cyan-400" />
                        Detected Tables ({currentPageObj.extracted_tables.length})
                      </h3>
                      {currentPageObj.extracted_tables.map((tbl, idx) => (
                        <div key={idx} className="overflow-x-auto rounded-xl border border-slate-800">
                          <div className="px-3 py-2 bg-slate-900 text-xs font-medium text-cyan-300 border-b border-slate-800">
                            {tbl.table_name}
                          </div>
                          <table className="w-full text-xs text-left">
                            <tbody>
                              {tbl.rows.slice(0, 25).map((row, rIdx) => (
                                <tr
                                  key={rIdx}
                                  className={rIdx === 0 ? "bg-slate-900/70 font-semibold" : "border-t border-slate-800/70"}
                                >
                                  {row.map((cell, cIdx) => (
                                    <td key={cIdx} className="px-3 py-1.5 whitespace-nowrap">
                                      {cell}
                                    </td>
                                  ))}
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      ))}
                    </div>
                  )}
                </Card>
              )}

              {/* Extracted Metrics Summary */}
              <Card className="p-5">
                <div className="flex items-center justify-between mb-3">
                  <h3 className="text-sm font-semibold">
                    Extracted Financial Metrics ({data.metrics.length})
                  </h3>
                  <Link href="/metrics" className="text-xs text-cyan-400 hover:underline">
                    Verify / Correct in Metrics View →
                  </Link>
                </div>
                {data.metrics.length === 0 ? (
                  <p className="text-xs text-slate-500">No standard financial line items were automatically matched in this document.</p>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-xs">
                      <thead>
                        <tr className="border-b border-slate-800 text-slate-400">
                          <th className="py-2 text-left">Metric</th>
                          <th className="py-2 text-left">Period</th>
                          <th className="py-2 text-right">Raw Value</th>
                          <th className="py-2 text-right">Normalized (M)</th>
                          <th className="py-2 text-center">Page</th>
                          <th className="py-2 text-center">Confidence</th>
                        </tr>
                      </thead>
                      <tbody>
                        {data.metrics.map((m) => (
                          <tr key={m.id} className="border-b border-slate-800/60">
                            <td className="py-2 font-medium">{m.metric_name}</td>
                            <td className="py-2">{m.period_label}</td>
                            <td className="py-2 text-right">
                              {m.raw_value !== null ? `${m.currency} ${m.raw_value.toLocaleString()} ${m.unit_scale}` : "N/A"}
                            </td>
                            <td className="py-2 text-right">
                              {m.normalized_millions !== null ? `${m.normalized_millions.toLocaleString()}M` : "N/A"}
                            </td>
                            <td className="py-2 text-center">p.{m.source_page || "?"}</td>
                            <td className="py-2 text-center">
                              <Badge variant={m.is_verified ? "success" : m.extraction_confidence >= 0.8 ? "info" : "warning"}>
                                {m.is_verified ? "Verified" : `${Math.round(m.extraction_confidence * 100)}%`}
                              </Badge>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </Card>
            </div>
          </div>
        </>
      )}
    </AppShell>
  );
}

export default function DocumentAnalysisPage() {
  return (
    <Suspense fallback={<div className="p-8 text-slate-400 text-sm">Loading document viewer...</div>}>
      <DocumentAnalysisContent />
    </Suspense>
  );
}
