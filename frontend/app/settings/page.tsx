"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Globe, Save, ShieldCheck } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Badge, Card } from "@/components/ui";
import { useApp } from "@/components/AppContext";
import { apiFetch } from "@/lib/api";

interface ExternalRecord {
  id: string;
  ticker: string;
  provider: string;
  source_url: string;
  retrieval_date: string;
  reporting_period?: string;
  currency: string;
  data_provenance: string;
  payload: Record<string, unknown>;
}

export default function SettingsPage() {
  const { profile, theme, setTheme, explanationMode, setExplanationMode, refreshProfile, notify } = useApp();
  const [aiConsent, setAiConsent] = useState(false);
  const [llmOverride, setLlmOverride] = useState("");
  const [companies, setCompanies] = useState<Array<{ id: string; name: string }>>([]);
  const [extRecords, setExtRecords] = useState<ExternalRecord[]>([]);

  // External Market / SEC EDGAR inputs
  const [edgarTicker, setEdgarTicker] = useState("");
  const [edgarCompId, setEdgarCompId] = useState("");
  const [fetchingEdgar, setFetchingEdgar] = useState(false);

  const [mktCompId, setMktCompId] = useState("");
  const [mktTicker, setMktTicker] = useState("");
  const [mktProvider, setMktProvider] = useState("bse_nse_disclosure");
  const [mktUrl, setMktUrl] = useState("");
  const [mktCurrency, setMktCurrency] = useState("INR");
  const [mktPrice, setMktPrice] = useState("");
  const [mktShares, setMktShares] = useState("");

  useEffect(() => {
    if (profile) {
      setAiConsent(profile.external_ai_consent);
      setLlmOverride(profile.llm_provider_override || "");
    }
  }, [profile]);

  const loadExternal = useCallback(async () => {
    try {
      const [cRes, eRes] = await Promise.all([
        apiFetch<{ items: Array<{ id: string; name: string }> }>("/api/financial/companies"),
        apiFetch<{ items: ExternalRecord[] }>("/api/external"),
      ]);
      setCompanies(cRes.items);
      setExtRecords(eRes.items);
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    loadExternal();
  }, [loadExternal]);

  async function saveAiSettings(e: React.FormEvent) {
    e.preventDefault();
    try {
      await apiFetch("/api/users/profile", {
        method: "PUT",
        body: JSON.stringify({
          external_ai_consent: aiConsent,
          llm_provider_override: llmOverride || "",
        }),
      });
      await refreshProfile();
      notify("success", "Privacy and AI provider settings saved.");
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Failed to save settings.");
    }
  }

  async function handleFetchEdgar(e: React.FormEvent) {
    e.preventDefault();
    if (!edgarTicker.trim()) return;
    setFetchingEdgar(true);
    try {
      await apiFetch("/api/external/sec-edgar", {
        method: "POST",
        body: JSON.stringify({
          ticker_or_cik: edgarTicker.trim(),
          company_id: edgarCompId || null,
        }),
      });
      notify("success", "SEC EDGAR filing metadata retrieved with full provenance.");
      setEdgarTicker("");
      await loadExternal();
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "SEC EDGAR fetch failed.");
    } finally {
      setFetchingEdgar(false);
    }
  }

  async function handleSaveMarketData(e: React.FormEvent) {
    e.preventDefault();
    try {
      await apiFetch("/api/external/market-data", {
        method: "POST",
        body: JSON.stringify({
          company_id: mktCompId || null,
          ticker: mktTicker,
          provider: mktProvider,
          source_url: mktUrl,
          currency: mktCurrency,
          share_price: mktPrice ? Number(mktPrice) : null,
          shares_outstanding_millions: mktShares ? Number(mktShares) : null,
        }),
      });
      notify("success", "Verified market price provenance saved; valuation ratios updated.");
      setMktTicker("");
      setMktUrl("");
      setMktPrice("");
      setMktShares("");
      await loadExternal();
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Failed to record external market data.");
    }
  }

  return (
    <AppShell
      title="Account Settings & External Data Provenance"
      subtitle="Configure UI preferences, external AI consent, and verified external market/filing sources"
    >
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card className="p-6 space-y-5">
          <h2 className="text-sm font-semibold">Interface & Explanation Preferences</h2>
          <div className="flex items-center justify-between text-xs">
            <div>
              <p className="font-medium">Color Theme</p>
              <p className="text-slate-400">Switch between Dark Navy and Light Slate</p>
            </div>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => setTheme("dark")}
                className={`px-3 py-1.5 rounded-xl border ${theme === "dark" ? "bg-blue-600 text-white border-blue-500" : "border-slate-700"}`}
              >
                Dark
              </button>
              <button
                type="button"
                onClick={() => setTheme("light")}
                className={`px-3 py-1.5 rounded-xl border ${theme === "light" ? "bg-blue-600 text-white border-blue-500" : "border-slate-700"}`}
              >
                Light
              </button>
            </div>
          </div>

          <div className="flex items-center justify-between text-xs">
            <div>
              <p className="font-medium">Default Explanation Mode</p>
              <p className="text-slate-400">Controls language complexity across ratios & AI Copilot</p>
            </div>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => setExplanationMode("simple")}
                className={`px-3 py-1.5 rounded-xl border ${explanationMode === "simple" ? "bg-cyan-600 text-white border-cyan-500" : "border-slate-700"}`}
              >
                Simple
              </button>
              <button
                type="button"
                onClick={() => setExplanationMode("professional")}
                className={`px-3 py-1.5 rounded-xl border ${explanationMode === "professional" ? "bg-blue-600 text-white border-blue-500" : "border-slate-700"}`}
              >
                Professional
              </button>
            </div>
          </div>
        </Card>

        <Card className="p-6">
          <form onSubmit={saveAiSettings} className="space-y-4">
            <h2 className="text-sm font-semibold flex items-center gap-2">
              <ShieldCheck className="w-4 h-4 text-cyan-400" />
              AI Data Flow & Privacy Controls
            </h2>
            <label className="flex items-start gap-2.5 p-3 rounded-xl bg-slate-900/60 border border-slate-800 text-xs cursor-pointer">
              <input
                type="checkbox"
                checked={aiConsent}
                onChange={(e) => setAiConsent(e.target.checked)}
                className="mt-0.5"
              />
              <span className="text-slate-300">
                Grant consent to send retrieved document snippets to the configured external LLM provider (Gemini / OpenAI-compatible) for generative summarization. When disabled, FinSight AI runs 100% locally using grounded extractive RAG.
              </span>
            </label>

            <div>
              <label className="block text-xs font-medium text-slate-400 mb-1">LLM Provider Preference</label>
              <select
                value={llmOverride}
                onChange={(e) => setLlmOverride(e.target.value)}
                className="w-full px-3 py-2 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-700 text-xs"
              >
                <option value="">Server Default (.env LLM_PROVIDER)</option>
                <option value="gemini">Google Gemini API</option>
                <option value="openai_compatible">OpenAI-Compatible API</option>
                <option value="local_extractive">Local Grounded Mode Only</option>
              </select>
            </div>

            <div className="flex justify-end">
              <button
                type="submit"
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold"
              >
                <Save className="w-3.5 h-3.5" />
                Save AI Preferences
              </button>
            </div>
          </form>
        </Card>
      </div>

      {/* External Financial Data Integration */}
      <Card className="p-6 space-y-5">
        <div>
          <h2 className="text-sm font-semibold flex items-center gap-2">
            <Globe className="w-4 h-4 text-cyan-400" />
            External Financial Data Integration (Strict Provenance)
          </h2>
          <p className="text-xs text-slate-400 mt-1">
            External filings (SEC EDGAR) and verified exchange disclosures (BSE/NSE/NASDAQ) are stored separately with URL and retrieval timestamp — never silently mixed with uploaded document figures.
          </p>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <form onSubmit={handleFetchEdgar} className="p-4 rounded-xl border border-slate-800 space-y-3">
            <h3 className="text-xs font-semibold text-cyan-300">Fetch US SEC EDGAR Filings</h3>
            <div className="grid grid-cols-2 gap-2">
              <input
                type="text"
                required
                value={edgarTicker}
                onChange={(e) => setEdgarTicker(e.target.value)}
                placeholder="Ticker or CIK (e.g. AAPL)"
                className="px-3 py-2 rounded-xl bg-slate-900 border border-slate-700 text-xs"
              />
              <select
                value={edgarCompId}
                onChange={(e) => setEdgarCompId(e.target.value)}
                className="px-3 py-2 rounded-xl bg-slate-900 border border-slate-700 text-xs"
              >
                <option value="">Link to Company (Optional)</option>
                {companies.map((c) => (
                  <option key={c.id} value={c.id}>{c.name}</option>
                ))}
              </select>
            </div>
            <button
              type="submit"
              disabled={fetchingEdgar}
              className="px-4 py-2 rounded-xl bg-cyan-600 hover:bg-cyan-500 text-white text-xs font-medium"
            >
              {fetchingEdgar ? "Fetching SEC EDGAR..." : "Retrieve SEC Filings"}
            </button>
          </form>

          <form onSubmit={handleSaveMarketData} className="p-4 rounded-xl border border-slate-800 space-y-3">
            <h3 className="text-xs font-semibold text-violet-300">Attach Verified Market Price (Enables P/E Ratio)</h3>
            <div className="grid grid-cols-2 gap-2">
              <select
                value={mktCompId}
                onChange={(e) => setMktCompId(e.target.value)}
                className="px-3 py-2 rounded-xl bg-slate-900 border border-slate-700 text-xs"
              >
                <option value="">Select Company</option>
                {companies.map((c) => (
                  <option key={c.id} value={c.id}>{c.name}</option>
                ))}
              </select>
              <input
                type="text"
                required
                value={mktTicker}
                onChange={(e) => setMktTicker(e.target.value)}
                placeholder="Ticker (e.g. TCS, APEX)"
                className="px-3 py-2 rounded-xl bg-slate-900 border border-slate-700 text-xs"
              />
              <select
                value={mktProvider}
                onChange={(e) => setMktProvider(e.target.value)}
                className="px-3 py-2 rounded-xl bg-slate-900 border border-slate-700 text-xs"
              >
                <option value="bse_nse_disclosure">BSE / NSE Disclosure</option>
                <option value="sec_edgar">SEC / Exchange Filing</option>
                <option value="official_ir">Official Investor Relations</option>
              </select>
              <input
                type="text"
                value={mktCurrency}
                onChange={(e) => setMktCurrency(e.target.value)}
                placeholder="Currency (INR, USD)"
                className="px-3 py-2 rounded-xl bg-slate-900 border border-slate-700 text-xs"
              />
              <input
                type="number"
                step="any"
                required
                value={mktPrice}
                onChange={(e) => setMktPrice(e.target.value)}
                placeholder="Share Price"
                className="px-3 py-2 rounded-xl bg-slate-900 border border-slate-700 text-xs"
              />
              <input
                type="number"
                step="any"
                value={mktShares}
                onChange={(e) => setMktShares(e.target.value)}
                placeholder="Shares Out (M, optional)"
                className="px-3 py-2 rounded-xl bg-slate-900 border border-slate-700 text-xs"
              />
            </div>
            <input
              type="url"
              required
              value={mktUrl}
              onChange={(e) => setMktUrl(e.target.value)}
              placeholder="Mandatory Source URL (https://...)"
              className="w-full px-3 py-2 rounded-xl bg-slate-900 border border-slate-700 text-xs"
            />
            <button
              type="submit"
              className="px-4 py-2 rounded-xl bg-violet-600 hover:bg-violet-500 text-white text-xs font-medium"
            >
              Record Verified Market Data
            </button>
          </form>
        </div>

        {extRecords.length > 0 && (
          <div className="space-y-2 pt-2">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">Recorded External Provenance</h3>
            {extRecords.map((rec) => (
              <div key={rec.id} className="p-3 rounded-xl bg-slate-900/60 border border-slate-800 text-xs flex flex-wrap justify-between gap-2">
                <div>
                  <span className="font-semibold">{rec.ticker}</span> · <Badge variant="info">{rec.provider}</Badge> ·{" "}
                  <span className="text-slate-400">{rec.data_provenance}</span>
                  <p className="text-[11px] text-cyan-400 truncate max-w-xl">{rec.source_url}</p>
                </div>
                <span className="text-[11px] text-slate-400">
                  Retrieved {new Date(rec.retrieval_date).toLocaleString()} ({rec.currency})
                </span>
              </div>
            ))}
          </div>
        )}
      </Card>
    </AppShell>
  );
}
