"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { ArrowRight, History, Trash2 } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Badge, Card, ConfirmDialog, EmptyState, Skeleton } from "@/components/ui";
import { useApp } from "@/components/AppContext";
import { apiFetch } from "@/lib/api";

interface ConversationItem {
  id: string;
  title: string;
  company_id?: string | null;
  explanation_mode: string;
  created_at: string;
  updated_at: string;
}

export default function ConversationHistoryPage() {
  const { notify } = useApp();
  const [items, setItems] = useState<ConversationItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [deleteTarget, setDeleteTarget] = useState<ConversationItem | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await apiFetch<{ items: ConversationItem[] }>("/api/ai/conversations");
      setItems(res.items);
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Failed to load conversation history.");
    } finally {
      setLoading(false);
    }
  }, [notify]);

  useEffect(() => {
    load();
  }, [load]);

  async function handleDelete() {
    if (!deleteTarget) return;
    try {
      await apiFetch(`/api/ai/conversations/${deleteTarget.id}`, { method: "DELETE" });
      notify("info", "Conversation deleted.");
      setDeleteTarget(null);
      await load();
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Failed to delete conversation.");
    }
  }

  return (
    <AppShell
      title="Conversation History"
      subtitle="Revisit and continue your evidence-backed financial Q&A sessions"
      actions={
        <Link
          href="/copilot"
          className="px-3.5 py-2 rounded-xl bg-blue-600 hover:bg-blue-500 text-white text-xs font-medium"
        >
          New Copilot Chat
        </Link>
      }
    >
      {loading ? (
        <Skeleton className="h-64 rounded-2xl" />
      ) : items.length === 0 ? (
        <EmptyState
          icon={History}
          title="No conversations recorded yet"
          description="Ask a question in the AI Financial Copilot to start your research conversation history."
          action={
            <Link href="/copilot" className="px-4 py-2 rounded-xl bg-blue-600 text-white text-xs font-medium">
              Open AI Copilot
            </Link>
          }
        />
      ) : (
        <div className="space-y-3">
          {items.map((c) => (
            <Card key={c.id} className="p-4 flex items-center justify-between gap-4">
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <Link href={`/copilot?conversation=${c.id}`} className="text-sm font-semibold hover:text-cyan-400 truncate">
                    {c.title}
                  </Link>
                  <Badge variant="info">{c.explanation_mode}</Badge>
                </div>
                <p className="text-xs text-slate-400 mt-1">
                  Updated {new Date(c.updated_at).toLocaleString()}
                </p>
              </div>
              <div className="flex items-center gap-2 shrink-0">
                <Link
                  href={`/copilot?conversation=${c.id}`}
                  className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl bg-slate-100 dark:bg-slate-800 text-xs font-medium"
                >
                  Resume
                  <ArrowRight className="w-3.5 h-3.5" />
                </Link>
                <button
                  type="button"
                  onClick={() => setDeleteTarget(c)}
                  className="p-2 rounded-xl text-rose-400 hover:bg-rose-500/10"
                  aria-label="Delete conversation"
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
        title="Delete Conversation?"
        message={`Delete "${deleteTarget?.title}" and all its messages?`}
        confirmLabel="Delete"
        onConfirm={handleDelete}
        onCancel={() => setDeleteTarget(null)}
      />
    </AppShell>
  );
}
