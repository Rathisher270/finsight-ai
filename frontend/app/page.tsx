"use client";

import React from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  BarChart3,
  Bot,
  Calculator,
  CheckCircle2,
  FileSearch,
  GitCompare,
  ShieldCheck,
  Sparkles,
} from "lucide-react";

const CAPABILITIES = [
  {
    icon: FileSearch,
    title: "Multi-Format Extraction + OCR",
    desc: "Ingest PDFs, DOCX, XLSX, and CSV statements. Automatically detects tables, reporting periods, currencies, and runs Tesseract OCR on scanned pages.",
  },
  {
    icon: Calculator,
    title: "Transparent Ratio Engine",
    desc: "Computes Profitability, Liquidity, Solvency, Efficiency, and Valuation ratios with exact formulas, inputs, and opening/closing balance disclosures.",
  },
  {
    icon: Bot,
    title: "Citation-Backed AI Copilot",
    desc: "Ask questions across annual reports using hybrid RAG. Every factual claim links directly to [Document Name, Page Number, Section] — zero fabricated figures.",
  },
  {
    icon: AlertTriangle,
    title: "ML Anomaly Detection",
    desc: "Combines Isolation Forest, Z-Score, IQR, and accounting validation rules to surface investigation signals without false fraud accusations.",
  },
  {
    icon: GitCompare,
    title: "Multi-Company Comparison",
    desc: "Benchmark peers side by side with data availability indicators, currency mismatch alerts, and fiscal period alignment checks.",
  },
  {
    icon: BarChart3,
    title: "Research Report Export",
    desc: "Generate structured 15-section investment research reports downloadable as PDF and Excel workbooks with traceable citations.",
  },
];

export default function LandingPage() {
  return (
    <div className="min-h-screen bg-[#060b16] text-slate-100 flex flex-col">
      <header className="border-b border-slate-800/80 bg-[#060b16]/90 backdrop-blur-md sticky top-0 z-30">
        <div className="max-w-7xl mx-auto px-6 h-16 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-blue-600 via-cyan-500 to-violet-600 flex items-center justify-center font-bold text-white text-sm">
              FS
            </div>
            <span className="font-semibold text-base tracking-tight">FinSight AI</span>
          </div>
          <div className="flex items-center gap-3">
            <Link
              href="/login"
              className="px-4 py-2 rounded-xl text-sm font-medium text-slate-300 hover:text-white transition-colors"
            >
              Sign In
            </Link>
            <Link
              href="/register"
              className="px-4 py-2 rounded-xl text-sm font-medium bg-blue-600 hover:bg-blue-500 text-white shadow-lg shadow-blue-600/20 transition-colors"
            >
              Get Started
            </Link>
          </div>
        </div>
      </header>

      <main className="flex-1">
        <section className="max-w-7xl mx-auto px-6 pt-20 pb-16 text-center">
          <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-cyan-950/60 border border-cyan-500/30 text-cyan-300 text-xs font-medium mb-6">
            <Sparkles className="w-3.5 h-3.5" />
            Evidence-Backed Financial Intelligence & Investment Research Copilot
          </div>
          <h1 className="text-4xl sm:text-6xl font-bold tracking-tight text-white max-w-4xl mx-auto leading-tight">
            Understand Financial Statements with{" "}
            <span className="text-transparent bg-clip-text bg-gradient-to-r from-cyan-400 via-blue-400 to-violet-400">
              Verifiable Precision
            </span>
          </h1>
          <p className="mt-6 text-base sm:text-lg text-slate-400 max-w-2xl mx-auto leading-relaxed">
            Upload annual reports, balance sheets, and cash flow statements. FinSight AI extracts and normalizes
            metrics, calculates ratios, flags statistical anomalies, and answers questions with clickable page citations.
          </p>

          <div className="mt-9 flex flex-wrap items-center justify-center gap-4">
            <Link
              href="/register"
              className="inline-flex items-center gap-2 px-6 py-3 rounded-xl font-medium bg-gradient-to-r from-blue-600 to-cyan-600 hover:from-blue-500 hover:to-cyan-500 text-white shadow-lg shadow-blue-600/25 transition-all"
            >
              Create Research Workspace
              <ArrowRight className="w-4 h-4" />
            </Link>
            <Link
              href="/login"
              className="inline-flex items-center gap-2 px-6 py-3 rounded-xl font-medium border border-slate-700 bg-slate-900/70 hover:bg-slate-800 text-slate-200 transition-colors"
            >
              Sign In to Dashboard
            </Link>
          </div>

          <div className="mt-10 flex flex-wrap items-center justify-center gap-6 text-xs text-slate-400">
            <span className="flex items-center gap-1.5">
              <CheckCircle2 className="w-4 h-4 text-emerald-400" />
              Zero Fabricated Numbers
            </span>
            <span className="flex items-center gap-1.5">
              <ShieldCheck className="w-4 h-4 text-cyan-400" />
              Private Per-User Document Isolation
            </span>
            <span className="flex items-center gap-1.5">
              <CheckCircle2 className="w-4 h-4 text-violet-400" />
              Simple & Professional Modes
            </span>
          </div>
        </section>

        <section className="max-w-7xl mx-auto px-6 pb-20">
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
            {CAPABILITIES.map((cap) => {
              const Icon = cap.icon;
              return (
                <div
                  key={cap.title}
                  className="p-6 rounded-2xl bg-[#0b1221] border border-slate-800/80 hover:border-cyan-500/30 transition-colors"
                >
                  <div className="w-10 h-10 rounded-xl bg-blue-500/10 border border-blue-500/20 flex items-center justify-center text-cyan-400 mb-4">
                    <Icon className="w-5 h-5" />
                  </div>
                  <h3 className="text-base font-semibold text-white">{cap.title}</h3>
                  <p className="mt-2 text-sm text-slate-400 leading-relaxed">{cap.desc}</p>
                </div>
              );
            })}
          </div>
        </section>
      </main>

      <footer className="border-t border-slate-800/80 py-6 px-6 text-center text-xs text-slate-500">
        FinSight AI is a financial research and educational platform — not an automated investment adviser.
      </footer>
    </div>
  );
}
