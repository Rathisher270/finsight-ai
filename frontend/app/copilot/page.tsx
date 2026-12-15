"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Bot, FileText, Send, Sparkles } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Badge, Card } from "@/components/ui";
import { useApp } from "@/components/AppContext";
import { apiFetch } from "@/lib/api";
import { CopilotStructuredResponse, DocumentItem } from "@/lib/types";

interface ChatTurn {
  id: string;
  role: "user" | "assistant";
  content: string;
  structured_response?: CopilotStructuredResponse;
}

const SUGGESTED_QUESTIONS = [
  "What was the company's revenue in FY2025?",
  "How much debt does the company have?",
  "Explain the company's cash flow position.",
  "What are the major financial risks?",
  "Summarize the auditor's observations.",
];

function CopilotContent() {
  const searchParams = useSearchParams();
  const { explanationMode, notify } = useApp();
  const [conversationId, setConversationId] = useState<string | null>(searchParams.get("conversation"));
  const [companyId, setCompanyId] = useState<string>(searchParams.get("company") || "");
  const [companies, setCompanies] = useState<Array<{ id: string; name: string }>>([]);
  const [docs, setDocs] = useState<DocumentItem[]>([]);
  const [selectedDocId, setSelectedDocId] = useState<string>("");
  const [messages, setMessages] = useState<ChatTurn[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);

  useEffect(() => {
    apiFetch<{ items: Array<{ id: string; name: string }> }>("/api/financial/companies")
      .then((r) => setCompanies(r.items))
      .catch(() => {});
    apiFetch<{ items: DocumentItem[] }>("/api/documents")
      .then((r) => setDocs(r.items))
      .catch(() => {});
  }, []);

  useEffect(() => {
    const convParam = searchParams.get("conversation");
    if (!convParam) return;
    apiFetch<{ messages: ChatTurn[]; conversation: { id: string; company_id?: string } }>(
      `/api/ai/conversations/${convParam}`
    )
      .then((res) => {
        setConversationId(res.conversation.id);
        if (res.conversation.company_id) setCompanyId(res.conversation.company_id);
        setMessages(res.messages);
      })
      .catch(() => {});
  }, [searchParams]);

  async function sendQuestion(text: string) {
    const q = text.trim();
    if (!q || sending) return;
    setInput("");
    const tempUser: ChatTurn = { id: `u-${Date.now()}`, role: "user", content: q };
    setMessages((prev) => [...prev, tempUser]);
    setSending(true);
    try {
      const res = await apiFetch<{
        conversation_id: string;
        message_id: string;
        response: CopilotStructuredResponse;
      }>("/api/ai/chat", {
        method: "POST",
        body: JSON.stringify({
          message: q,
          conversation_id: conversationId,
          company_id: companyId || null,
          document_ids: selectedDocId ? [selectedDocId] : null,
          explanation_mode: explanationMode,
        }),
      });
      setConversationId(res.conversation_id);
      setMessages((prev) => [
        ...prev,
        {
          id: res.message_id,
          role: "assistant",
          content: res.response.direct_answer,
          structured_response: res.response,
        },
      ]);
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "AI Copilot request failed.");
    } finally {
      setSending(false);
    }
  }

  return (
    <AppShell
      title="AI Financial Copilot"
      subtitle="Retrieval-Augmented Generation with verified citations — zero fabricated metrics"
      actions={
        <button
          type="button"
          onClick={() => {
            setConversationId(null);
            setMessages([]);
          }}
          className="px-3 py-1.5 rounded-xl border border-slate-300 dark:border-slate-700 text-xs font-medium"
        >
          New Chat
        </button>
      }
    >
      {/* Scope Filters */}
      <div className="flex flex-wrap items-center gap-3">
        <select
          value={companyId}
          onChange={(e) => setCompanyId(e.target.value)}
          className="px-3 py-2 rounded-xl bg-white dark:bg-[#0b1221] border border-slate-200 dark:border-slate-800 text-xs"
        >
          <option value="">All Workspace Companies</option>
          {companies.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>

        <select
          value={selectedDocId}
          onChange={(e) => setSelectedDocId(e.target.value)}
          className="px-3 py-2 rounded-xl bg-white dark:bg-[#0b1221] border border-slate-200 dark:border-slate-800 text-xs"
        >
          <option value="">All Uploaded Documents</option>
          {docs.map((d) => (
            <option key={d.id} value={d.id}>
              {d.original_filename}
            </option>
          ))}
        </select>

        <Badge variant="info">Mode: {explanationMode === "simple" ? "Simple" : "Professional"}</Badge>
      </div>

      {/* Chat Stream */}
      <Card className="p-5 min-h-[420px] flex flex-col justify-between space-y-4">
        <div className="space-y-4 max-h-[540px] overflow-y-auto pr-1">
          {messages.length === 0 && (
            <div className="py-10 text-center space-y-4">
              <div className="w-12 h-12 rounded-2xl bg-cyan-500/10 border border-cyan-500/20 flex items-center justify-center text-cyan-400 mx-auto">
                <Bot className="w-6 h-6" />
              </div>
              <div>
                <h2 className="text-base font-semibold">Ask about your uploaded financial reports</h2>
                <p className="text-xs text-slate-400 mt-1 max-w-lg mx-auto">
                  Every document-based answer includes source citations linking directly to the exact page and section.
                </p>
              </div>
              <div className="flex flex-wrap justify-center gap-2 max-w-2xl mx-auto">
                {SUGGESTED_QUESTIONS.map((sq) => (
                  <button
                    key={sq}
                    type="button"
                    onClick={() => sendQuestion(sq)}
                    className="px-3 py-1.5 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-800 hover:border-cyan-500/40 text-xs"
                  >
                    {sq}
                  </button>
                ))}
              </div>
            </div>
          )}

          {messages.map((m) => (
            <div
              key={m.id}
              className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}
            >
              {m.role === "user" ? (
                <div className="max-w-xl px-4 py-2.5 rounded-2xl bg-blue-600 text-white text-sm">
                  {m.content}
                </div>
              ) : (
                <div className="w-full max-w-3xl rounded-2xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-900/70 p-4 space-y-3 text-xs">
                  {m.structured_response ? (
                    <>
                      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800/70 pb-2">
                        <span className="font-semibold text-cyan-400 flex items-center gap-1.5">
                          <Sparkles className="w-3.5 h-3.5" />
                          1. Direct Answer
                        </span>
                        <div className="flex items-center gap-2">
                          <Badge variant="violet">Period: {m.structured_response.relevant_reporting_period}</Badge>
                          <Badge
                            variant={
                              m.structured_response.confidence_indicator === "High"
                                ? "success"
                                : m.structured_response.confidence_indicator === "Insufficient Evidence"
                                ? "danger"
                                : "warning"
                            }
                          >
                            Evidence: {m.structured_response.confidence_indicator}
                          </Badge>
                        </div>
                      </div>
                      <p className="text-sm text-slate-900 dark:text-slate-100 leading-relaxed">
                        {m.structured_response.direct_answer}
                      </p>

                      {m.structured_response.key_financial_evidence.length > 0 && (
                        <div className="space-y-1.5">
                          <p className="font-semibold text-slate-300">2. Key Financial Evidence</p>
                          {m.structured_response.key_financial_evidence.map((ev, i) => (
                            <div
                              key={i}
                              className="p-2.5 rounded-xl bg-white dark:bg-[#0b1221] border border-slate-200 dark:border-slate-800"
                            >
                              <Badge variant={ev.origin.includes("Calculated") ? "violet" : "info"}>
                                {ev.origin}
                              </Badge>
                              <p className="mt-1 text-slate-200">{ev.statement}</p>
                              <p className="mt-0.5 text-[11px] text-cyan-400">{ev.citation}</p>
                            </div>
                          ))}
                        </div>
                      )}

                      <div>
                        <p className="font-semibold text-slate-300 mb-1">3. Explanation</p>
                        <p className="text-slate-300 leading-relaxed">{m.structured_response.explanation}</p>
                      </div>

                      {m.structured_response.source_citations.length > 0 && (
                        <div>
                          <p className="font-semibold text-slate-300 mb-1.5">
                            4. Clickable Source Citations (Click to open document page)
                          </p>
                          <div className="flex flex-wrap gap-2">
                            {m.structured_response.source_citations.map((cit, i) => (
                              <Link
                                key={i}
                                href={`/documents/${cit.document_id}?page=${cit.page_number}`}
                                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-cyan-950/50 border border-cyan-500/30 text-cyan-300 hover:bg-cyan-900/60 transition-colors"
                                title={cit.excerpt}
                              >
                                <FileText className="w-3.5 h-3.5" />
                                {cit.formatted}
                              </Link>
                            ))}
                          </div>
                        </div>
                      )}

                      <p className="text-[11px] text-slate-500 border-t border-slate-800/70 pt-2">
                        <strong>Limitations:</strong> {m.structured_response.limitations}
                      </p>
                    </>
                  ) : (
                    <p>{m.content}</p>
                  )}
                </div>
              )}
            </div>
          ))}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            sendQuestion(input);
          }}
          className="flex gap-2 pt-3 border-t border-slate-200 dark:border-slate-800"
        >
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask about revenue, debt, margins, risks, cash flow, or auditor observations..."
            className="flex-1 px-4 py-2.5 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-700 text-sm focus:outline-none focus:border-cyan-500"
          />
          <button
            type="submit"
            disabled={sending || !input.trim()}
            className="px-5 py-2.5 rounded-xl bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white text-sm font-medium inline-flex items-center gap-2"
          >
            <Send className="w-4 h-4" />
            {sending ? "Retrieving..." : "Ask"}
          </button>
        </form>
      </Card>
    </AppShell>
  );
}

export default function CopilotPage() {
  return (
    <Suspense fallback={<div className="p-8 text-slate-400 text-sm">Loading AI Copilot...</div>}>
      <CopilotContent />
    </Suspense>
  );
}
