"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertCircle,
  CheckCircle2,
  Eye,
  FileSpreadsheet,
  FileText,
  RefreshCw,
  Search,
  Trash2,
  UploadCloud,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Badge, Card, ConfirmDialog, EmptyState, Skeleton } from "@/components/ui";
import { useApp } from "@/components/AppContext";
import { apiFetch, uploadWithProgress } from "@/lib/api";
import { DocumentItem } from "@/lib/types";

const CATEGORIES = [
  { value: "annual_report", label: "Annual Report" },
  { value: "income_statement", label: "Income Statement" },
  { value: "balance_sheet", label: "Balance Sheet" },
  { value: "cash_flow", label: "Cash Flow Statement" },
  { value: "quarterly_report", label: "Quarterly Report" },
  { value: "investor_presentation", label: "Investor Presentation" },
  { value: "research_document", label: "Financial Research Document" },
];

export default function DocumentsPage() {
  const { notify } = useApp();
  const [docs, setDocs] = useState<DocumentItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [catFilter, setCatFilter] = useState("all");
  const [statusFilter, setStatusFilter] = useState("all");

  // Upload state
  const [dragOver, setDragOver] = useState(false);
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [uploadCat, setUploadCat] = useState("annual_report");
  const [companyOverride, setCompanyOverride] = useState("");
  const [periodOverride, setPeriodOverride] = useState("");
  const [currencyOverride, setCurrencyOverride] = useState("");
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState(0);

  const [deleteTarget, setDeleteTarget] = useState<DocumentItem | null>(null);

  const fetchDocs = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      if (search.trim()) params.set("search", search.trim());
      if (catFilter !== "all") params.set("category", catFilter);
      if (statusFilter !== "all") params.set("status", statusFilter);
      const res = await apiFetch<{ items: DocumentItem[] }>(`/api/documents?${params.toString()}`);
      setDocs(res.items);
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Failed to load documents.");
    } finally {
      setLoading(false);
    }
  }, [search, catFilter, statusFilter, notify]);

  useEffect(() => {
    fetchDocs();
  }, [fetchDocs]);

  function validateAndAddFiles(fileList: FileList | null) {
    if (!fileList) return;
    const allowed = ["pdf", "docx", "xlsx", "csv"];
    const valid: File[] = [];
    Array.from(fileList).forEach((f) => {
      const ext = f.name.split(".").pop()?.toLowerCase() || "";
      if (!allowed.includes(ext)) {
        notify("error", `Unsupported file '${f.name}'. Only PDF, DOCX, XLSX, and CSV are allowed.`);
        return;
      }
      if (f.size > 50 * 1024 * 1024) {
        notify("error", `'${f.name}' exceeds the 50 MB size limit.`);
        return;
      }
      valid.push(f);
    });
    if (valid.length > 0) {
      setSelectedFiles((prev) => [...prev, ...valid]);
    }
  }

  async function handleUpload(e: React.FormEvent) {
    e.preventDefault();
    if (selectedFiles.length === 0) {
      notify("error", "Select at least one financial document to upload.");
      return;
    }
    setUploading(true);
    setProgress(0);
    try {
      const fd = new FormData();
      selectedFiles.forEach((f) => fd.append("files", f));
      fd.append("document_category", uploadCat);
      if (companyOverride.trim()) fd.append("company_name", companyOverride.trim());
      if (periodOverride.trim()) fd.append("period_label", periodOverride.trim());
      if (currencyOverride.trim()) fd.append("currency", currencyOverride.trim());
      fd.append("auto_analyze", "true");

      const res = await uploadWithProgress<{ count: number; documents: DocumentItem[] }>(
        "/api/documents/upload",
        fd,
        (pct) => setProgress(pct)
      );
      notify("success", `Uploaded & processed ${res.count} document(s).`);
      setSelectedFiles([]);
      setCompanyOverride("");
      setPeriodOverride("");
      setCurrencyOverride("");
      await fetchDocs();
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Upload failed.");
    } finally {
      setUploading(false);
      setProgress(0);
    }
  }

  async function handleDeleteConfirm() {
    if (!deleteTarget) return;
    try {
      await apiFetch(`/api/documents/${deleteTarget.id}`, { method: "DELETE" });
      notify("info", `Deleted '${deleteTarget.original_filename}'.`);
      setDeleteTarget(null);
      await fetchDocs();
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Failed to delete document.");
    }
  }

  async function handleReanalyze(docId: string) {
    try {
      await apiFetch(`/api/documents/${docId}/analyze`, { method: "POST" });
      notify("success", "Document re-analyzed successfully.");
      await fetchDocs();
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Re-analysis failed.");
    }
  }

  return (
    <AppShell
      title="Document Management"
      subtitle="Upload, categorize, inspect, and manage financial statements and annual reports"
    >
      {/* Upload Panel */}
      <Card className="p-6">
        <form onSubmit={handleUpload} className="space-y-4">
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragOver(true);
            }}
            onDragLeave={() => setDragOver(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragOver(false);
              validateAndAddFiles(e.dataTransfer.files);
            }}
            className={`border-2 border-dashed rounded-2xl p-8 text-center transition-colors ${
              dragOver
                ? "border-cyan-400 bg-cyan-500/10"
                : "border-slate-300 dark:border-slate-700 hover:border-blue-500/50"
            }`}
          >
            <UploadCloud className="w-10 h-10 text-cyan-500 mx-auto mb-3" />
            <p className="text-sm font-medium">
              Drag & drop financial documents here, or{" "}
              <label className="text-cyan-500 hover:text-cyan-400 cursor-pointer underline">
                browse files
                <input
                  type="file"
                  multiple
                  accept=".pdf,.docx,.xlsx,.csv"
                  className="hidden"
                  onChange={(e) => validateAndAddFiles(e.target.files)}
                />
              </label>
            </p>
            <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
              Supported: PDF (native & scanned OCR), DOCX, XLSX, CSV · Max 50 MB per file
            </p>
          </div>

          {selectedFiles.length > 0 && (
            <div className="flex flex-wrap gap-2">
              {selectedFiles.map((f, idx) => (
                <div
                  key={`${f.name}-${idx}`}
                  className="inline-flex items-center gap-2 px-3 py-1.5 rounded-xl bg-slate-100 dark:bg-slate-800 text-xs"
                >
                  <FileText className="w-3.5 h-3.5 text-cyan-400" />
                  <span>{f.name}</span>
                  <span className="text-slate-400">({(f.size / 1024).toFixed(1)} KB)</span>
                  <button
                    type="button"
                    onClick={() => setSelectedFiles((prev) => prev.filter((_, i) => i !== idx))}
                    className="text-rose-400 hover:text-rose-300 ml-1"
                  >
                    ×
                  </button>
                </div>
              ))}
            </div>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            <div>
              <label className="block text-[11px] font-medium text-slate-400 mb-1">Category</label>
              <select
                value={uploadCat}
                onChange={(e) => setUploadCat(e.target.value)}
                className="w-full px-3 py-2 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-700 text-xs"
              >
                {CATEGORIES.map((c) => (
                  <option key={c.value} value={c.value}>
                    {c.label}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-[11px] font-medium text-slate-400 mb-1">Company Name (Optional)</label>
              <input
                type="text"
                value={companyOverride}
                onChange={(e) => setCompanyOverride(e.target.value)}
                placeholder="Auto-detected if blank"
                className="w-full px-3 py-2 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-700 text-xs"
              />
            </div>
            <div>
              <label className="block text-[11px] font-medium text-slate-400 mb-1">Period (Optional)</label>
              <input
                type="text"
                value={periodOverride}
                onChange={(e) => setPeriodOverride(e.target.value)}
                placeholder="e.g. FY2025"
                className="w-full px-3 py-2 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-700 text-xs"
              />
            </div>
            <div>
              <label className="block text-[11px] font-medium text-slate-400 mb-1">Currency (Optional)</label>
              <input
                type="text"
                value={currencyOverride}
                onChange={(e) => setCurrencyOverride(e.target.value)}
                placeholder="USD, INR, EUR..."
                className="w-full px-3 py-2 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-700 text-xs"
              />
            </div>
          </div>

          {uploading && (
            <div className="space-y-1">
              <div className="flex justify-between text-xs text-cyan-400">
                <span>Uploading & running extraction, OCR, metric normalization, and RAG indexing...</span>
                <span>{progress}%</span>
              </div>
              <div className="h-2 rounded-full bg-slate-800 overflow-hidden">
                <div
                  className="h-full bg-gradient-to-r from-blue-500 to-cyan-400 transition-all"
                  style={{ width: `${Math.max(progress, 15)}%` }}
                />
              </div>
            </div>
          )}

          <div className="flex justify-end">
            <button
              type="submit"
              disabled={uploading || selectedFiles.length === 0}
              className="px-5 py-2.5 rounded-xl bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white text-xs font-semibold shadow-sm"
            >
              {uploading ? "Processing Pipeline..." : `Upload & Analyze (${selectedFiles.length})`}
            </button>
          </div>
        </form>
      </Card>

      {/* Search & Filters */}
      <div className="flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by filename, company, or period..."
            className="w-full pl-9 pr-4 py-2 rounded-xl bg-white dark:bg-[#0b1221] border border-slate-200 dark:border-slate-800 text-xs"
          />
        </div>
        <select
          value={catFilter}
          onChange={(e) => setCatFilter(e.target.value)}
          className="px-3 py-2 rounded-xl bg-white dark:bg-[#0b1221] border border-slate-200 dark:border-slate-800 text-xs"
        >
          <option value="all">All Categories</option>
          {CATEGORIES.map((c) => (
            <option key={c.value} value={c.value}>
              {c.label}
            </option>
          ))}
        </select>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="px-3 py-2 rounded-xl bg-white dark:bg-[#0b1221] border border-slate-200 dark:border-slate-800 text-xs"
        >
          <option value="all">All Statuses</option>
          <option value="completed">Completed</option>
          <option value="partial">Partial (With Page Warnings)</option>
          <option value="failed">Failed</option>
        </select>
      </div>

      {/* Document List */}
      {loading ? (
        <div className="space-y-3">
          {[1, 2, 3].map((i) => (
            <Skeleton key={i} className="h-20 rounded-2xl" />
          ))}
        </div>
      ) : docs.length === 0 ? (
        <EmptyState
          icon={FileSpreadsheet}
          title="No documents found"
          description="Upload a financial document above or adjust your search filters."
        />
      ) : (
        <div className="space-y-3">
          {docs.map((doc) => (
            <Card key={doc.id} className="p-4 flex flex-col md:flex-row md:items-center justify-between gap-4">
              <div className="min-w-0 space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <Link
                    href={`/documents/${doc.id}`}
                    className="text-sm font-semibold hover:text-cyan-400 truncate"
                  >
                    {doc.original_filename}
                  </Link>
                  <Badge
                    variant={
                      doc.status === "completed"
                        ? "success"
                        : doc.status === "partial"
                        ? "warning"
                        : doc.status === "failed"
                        ? "danger"
                        : "info"
                    }
                  >
                    {doc.status === "completed" && <CheckCircle2 className="w-3 h-3 mr-1" />}
                    {doc.status === "failed" && <AlertCircle className="w-3 h-3 mr-1" />}
                    {doc.status}
                  </Badge>
                  {doc.is_demo && <Badge variant="violet">Demo</Badge>}
                </div>

                <p className="text-xs text-slate-500 dark:text-slate-400">
                  {doc.detected_company_name || "Unknown Company"} ·{" "}
                  {doc.detected_period_label || "Period N/A"} ·{" "}
                  {doc.detected_currency || "USD"} ({doc.detected_unit_scale || "units"}) ·{" "}
                  {doc.page_count} page(s), {doc.tables_detected_count} table(s)
                  {doc.ocr_pages_count > 0 ? `, ${doc.ocr_pages_count} OCR page(s)` : ""}
                </p>

                {doc.failed_pages && doc.failed_pages.length > 0 && (
                  <p className="text-xs text-amber-400">
                    Warning: {doc.failed_pages.length} page(s) could not be processed cleanly — inspect document analysis for details.
                  </p>
                )}
                {doc.error_message && (
                  <p className="text-xs text-rose-400">Error: {doc.error_message}</p>
                )}
              </div>

              <div className="flex items-center gap-2 shrink-0">
                <Link
                  href={`/documents/${doc.id}`}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 text-xs font-medium"
                >
                  <Eye className="w-3.5 h-3.5" />
                  Inspect
                </Link>
                {!doc.is_demo && (
                  <button
                    type="button"
                    onClick={() => handleReanalyze(doc.id)}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-slate-200 dark:border-slate-700 hover:border-cyan-500/40 text-xs font-medium"
                  >
                    <RefreshCw className="w-3.5 h-3.5" />
                    Re-analyze
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => setDeleteTarget(doc)}
                  className="p-2 rounded-xl text-rose-400 hover:bg-rose-500/10"
                  aria-label="Delete document"
                >
                  <Trash2 className="w-4 h-4" />
                </button>
              </div>
            </Card>
          ))}
        </div>
      )}

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title="Delete Financial Document?"
        message={`This will permanently remove "${deleteTarget?.original_filename}", its extracted metrics, vector chunks, and recompute company analytics.`}
        confirmLabel="Delete Document"
        onConfirm={handleDeleteConfirm}
        onCancel={() => setDeleteTarget(null)}
      />
    </AppShell>
  );
}
