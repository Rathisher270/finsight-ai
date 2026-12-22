"use client";

import React, { useEffect, useState } from "react";
import { Camera, Monitor, Save, Shield, Trash2, UserCircle } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Badge, Card } from "@/components/ui";
import { useApp } from "@/components/AppContext";
import { apiFetch, buildApiUrl } from "@/lib/api";

interface SessionItem {
  id: string;
  user_agent?: string | null;
  ip_address?: string | null;
  is_revoked: boolean;
  created_at: string;
  last_active_at: string;
  expires_at: string;
}

export default function UserProfilePage() {
  const { profile, refreshProfile, notify } = useApp();
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [phoneNumber, setPhoneNumber] = useState("");
  const [username, setUsername] = useState("");
  const [organization, setOrganization] = useState("");
  const [jobTitle, setJobTitle] = useState("");
  const [bio, setBio] = useState("");
  const [currency, setCurrency] = useState("USD");
  const [saving, setSaving] = useState(false);
  const [sessions, setSessions] = useState<SessionItem[]>([]);

  useEffect(() => {
    if (profile) {
      setFullName(profile.full_name || "");
      setEmail(profile.email || "");
      setPhoneNumber(profile.phone_number || "");
      setUsername(profile.username || "");
      setOrganization(profile.organization || "");
      setJobTitle(profile.job_title || "");
      setBio(profile.bio || "");
      setCurrency(profile.preferred_currency || "USD");
    }
  }, [profile]);

  async function loadSessions() {
    try {
      const res = await apiFetch<SessionItem[]>("/api/auth/sessions");
      setSessions(res);
    } catch {
      // ignore
    }
  }

  useEffect(() => {
    loadSessions();
  }, []);

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    try {
      await apiFetch("/api/users/profile", {
        method: "PUT",
        body: JSON.stringify({
          full_name: fullName,
          email: email.trim() || null,
          phone_number: phoneNumber.trim(),
          username: username.trim(),
          organization,
          job_title: jobTitle,
          bio,
          preferred_currency: currency,
        }),
      });
      await refreshProfile();
      notify("success", "Profile updated.");
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Failed to update profile.");
    } finally {
      setSaving(false);
    }
  }

  async function handleAvatarUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    try {
      await apiFetch("/api/users/profile/avatar", { method: "POST", body: fd });
      await refreshProfile();
      notify("success", "Profile picture updated.");
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Avatar upload failed.");
    }
  }

  async function revokeSession(id: string) {
    try {
      await apiFetch(`/api/auth/sessions/${id}`, { method: "DELETE" });
      notify("info", "Session revoked.");
      await loadSessions();
    } catch (err) {
      notify("error", err instanceof Error ? err.message : "Failed to revoke session.");
    }
  }

  return (
    <AppShell title="User Profile & Active Sessions" subtitle="Manage your researcher identity, avatar, and active security sessions">
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card className="p-6 flex flex-col items-center text-center space-y-4">
          <div className="relative">
            {profile?.avatar_url ? (
              <img
                src={buildApiUrl(profile.avatar_url)}
                alt={profile.full_name}
                className="w-24 h-24 rounded-full object-cover border-2 border-cyan-500/40"
              />
            ) : (
              <div className="w-24 h-24 rounded-full bg-slate-800 flex items-center justify-center text-slate-400">
                <UserCircle className="w-12 h-12" />
              </div>
            )}
            <label className="absolute bottom-0 right-0 p-2 rounded-full bg-blue-600 hover:bg-blue-500 text-white cursor-pointer shadow">
              <Camera className="w-3.5 h-3.5" />
              <input type="file" accept="image/png,image/jpeg,image/webp" className="hidden" onChange={handleAvatarUpload} />
            </label>
          </div>
          <div>
            <h2 className="text-base font-semibold">{profile?.full_name}</h2>
            <p className="text-xs text-slate-400">
              {profile?.email || profile?.phone_number || (profile?.username ? `@${profile.username}` : "")}
            </p>
            <div className="mt-2">
              <Badge variant="violet">Role: {profile?.role}</Badge>
            </div>
          </div>
        </Card>

        <Card className="p-6 lg:col-span-2">
          <h3 className="text-sm font-semibold mb-4">Profile Information</h3>
          <form onSubmit={handleSave} className="space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-medium text-slate-400 mb-1">Full Name</label>
                <input
                  type="text"
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-700 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-400 mb-1">Email Address</label>
                <input
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="Optional if phone/username set"
                  className="w-full px-3 py-2 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-700 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-400 mb-1">Phone Number</label>
                <input
                  type="tel"
                  value={phoneNumber}
                  onChange={(e) => setPhoneNumber(e.target.value)}
                  placeholder="+919876543210"
                  className="w-full px-3 py-2 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-700 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-400 mb-1">Username</label>
                <input
                  type="text"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  placeholder="your_username"
                  className="w-full px-3 py-2 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-700 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-400 mb-1">Preferred Currency</label>
                <select
                  value={currency}
                  onChange={(e) => setCurrency(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-700 text-sm"
                >
                  <option value="USD">USD ($)</option>
                  <option value="INR">INR (₹)</option>
                  <option value="EUR">EUR (€)</option>
                  <option value="GBP">GBP (£)</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-400 mb-1">Organization / University</label>
                <input
                  type="text"
                  value={organization}
                  onChange={(e) => setOrganization(e.target.value)}
                  placeholder="Optional"
                  className="w-full px-3 py-2 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-700 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-400 mb-1">Job Title / Focus</label>
                <input
                  type="text"
                  value={jobTitle}
                  onChange={(e) => setJobTitle(e.target.value)}
                  placeholder="Equity Research Analyst"
                  className="w-full px-3 py-2 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-700 text-sm"
                />
              </div>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-400 mb-1">Research Bio</label>
              <textarea
                rows={3}
                value={bio}
                onChange={(e) => setBio(e.target.value)}
                className="w-full px-3 py-2 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-700 text-sm"
              />
            </div>
            <div className="flex justify-end">
              <button
                type="submit"
                disabled={saving}
                className="inline-flex items-center gap-2 px-5 py-2 rounded-xl bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold"
              >
                <Save className="w-3.5 h-3.5" />
                {saving ? "Saving..." : "Save Profile"}
              </button>
            </div>
          </form>
        </Card>
      </div>

      {/* Session Management */}
      <Card className="p-6">
        <h3 className="text-sm font-semibold flex items-center gap-2 mb-4">
          <Shield className="w-4 h-4 text-cyan-400" />
          Session Management
        </h3>
        <div className="space-y-2.5">
          {sessions.map((s) => (
            <div key={s.id} className="p-3 rounded-xl border border-slate-800 flex items-center justify-between gap-3 text-xs">
              <div className="flex items-center gap-3 min-w-0">
                <Monitor className="w-4 h-4 text-slate-400 shrink-0" />
                <div className="min-w-0">
                  <p className="font-medium truncate">{s.user_agent || "API Client"}</p>
                  <p className="text-[11px] text-slate-400">
                    IP: {s.ip_address || "unknown"} · Created {new Date(s.created_at).toLocaleString()}
                  </p>
                </div>
              </div>
              <div className="flex items-center gap-2 shrink-0">
                <Badge variant={s.is_revoked ? "danger" : "success"}>{s.is_revoked ? "Revoked" : "Active"}</Badge>
                {!s.is_revoked && (
                  <button
                    type="button"
                    onClick={() => revokeSession(s.id)}
                    className="p-1.5 rounded-lg text-rose-400 hover:bg-rose-500/10"
                    title="Revoke session"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      </Card>
    </AppShell>
  );
}
