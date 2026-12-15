"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowRight, KeyRound, Lock, Mail } from "lucide-react";
import { apiFetch, setTokens } from "@/lib/api";
import { useApp } from "@/components/AppContext";

export default function LoginPage() {
  const router = useRouter();
  const { refreshProfile, notify } = useApp();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [showForgot, setShowForgot] = useState(false);
  const [forgotEmail, setForgotEmail] = useState("");
  const [devResetToken, setDevResetToken] = useState<string | null>(null);

  async function handleLogin(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const res = await apiFetch<{ access_token: string; refresh_token: string }>("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      setTokens(res.access_token, res.refresh_token);
      await refreshProfile();
      notify("success", "Welcome back to FinSight AI.");
      router.push("/dashboard");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed.");
    } finally {
      setLoading(false);
    }
  }

  async function handleForgot(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    try {
      const res = await apiFetch<{ message: string; dev_reset_token?: string }>("/api/auth/forgot-password", {
        method: "POST",
        body: JSON.stringify({ email: forgotEmail }),
      });
      notify("info", res.message);
      if (res.dev_reset_token) {
        setDevResetToken(res.dev_reset_token);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to initiate password reset.");
    }
  }

  return (
    <div className="min-h-screen bg-[#060b16] text-slate-100 flex items-center justify-center p-4">
      <div className="w-full max-w-md rounded-2xl bg-[#0b1221] border border-slate-800 p-8 shadow-2xl">
        <Link href="/" className="flex items-center gap-2 mb-6">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-blue-600 via-cyan-500 to-violet-600 flex items-center justify-center font-bold text-white text-sm">
            FS
          </div>
          <span className="font-semibold text-base">FinSight AI</span>
        </Link>

        {!showForgot ? (
          <>
            <h1 className="text-2xl font-bold text-white">Sign in to your workspace</h1>
            <p className="mt-1 text-sm text-slate-400">
              Access your private financial documents, ratios, and AI Copilot.
            </p>

            {error && (
              <div className="mt-4 p-3 rounded-xl bg-rose-950/60 border border-rose-500/40 text-rose-200 text-xs">
                {error}
              </div>
            )}

            <form onSubmit={handleLogin} className="mt-6 space-y-4">
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1.5">Email Address</label>
                <div className="relative">
                  <Mail className="w-4 h-4 text-slate-500 absolute left-3.5 top-3" />
                  <input
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="analyst@company.com"
                    className="w-full pl-10 pr-4 py-2.5 rounded-xl bg-slate-900 border border-slate-700 text-sm text-white focus:outline-none focus:border-cyan-500"
                  />
                </div>
              </div>

              <div>
                <div className="flex items-center justify-between mb-1.5">
                  <label className="text-xs font-medium text-slate-300">Password</label>
                  <button
                    type="button"
                    onClick={() => setShowForgot(true)}
                    className="text-xs text-cyan-400 hover:text-cyan-300"
                  >
                    Forgot password?
                  </button>
                </div>
                <div className="relative">
                  <Lock className="w-4 h-4 text-slate-500 absolute left-3.5 top-3" />
                  <input
                    type="password"
                    required
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="••••••••"
                    className="w-full pl-10 pr-4 py-2.5 rounded-xl bg-slate-900 border border-slate-700 text-sm text-white focus:outline-none focus:border-cyan-500"
                  />
                </div>
              </div>

              <button
                type="submit"
                disabled={loading}
                className="w-full py-2.5 rounded-xl bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white font-medium text-sm flex items-center justify-center gap-2 transition-colors"
              >
                {loading ? "Signing in..." : "Sign In"}
                <ArrowRight className="w-4 h-4" />
              </button>
            </form>

            <p className="mt-6 text-center text-xs text-slate-400">
              Don&apos;t have an account?{" "}
              <Link href="/register" className="text-cyan-400 hover:text-cyan-300 font-medium">
                Create account
              </Link>
            </p>
          </>
        ) : (
          <>
            <h1 className="text-xl font-bold text-white flex items-center gap-2">
              <KeyRound className="w-5 h-5 text-cyan-400" />
              Reset Password
            </h1>
            <p className="mt-1 text-sm text-slate-400">
              Enter your registered email to generate a password reset token.
            </p>

            <form onSubmit={handleForgot} className="mt-5 space-y-4">
              <input
                type="email"
                required
                value={forgotEmail}
                onChange={(e) => setForgotEmail(e.target.value)}
                placeholder="you@example.com"
                className="w-full px-4 py-2.5 rounded-xl bg-slate-900 border border-slate-700 text-sm text-white focus:outline-none focus:border-cyan-500"
              />
              <button
                type="submit"
                className="w-full py-2.5 rounded-xl bg-cyan-600 hover:bg-cyan-500 text-white font-medium text-sm"
              >
                Request Reset Token
              </button>
            </form>

            {devResetToken && (
              <div className="mt-4 p-3 rounded-xl bg-cyan-950/60 border border-cyan-500/30 text-xs space-y-2">
                <p className="text-cyan-200 font-medium">Development Reset Token Generated:</p>
                <code className="block break-all text-cyan-300 bg-slate-950 p-2 rounded-lg">{devResetToken}</code>
                <Link
                  href={`/reset-password?token=${encodeURIComponent(devResetToken)}`}
                  className="inline-block text-cyan-400 underline font-medium"
                >
                  Proceed to Reset Password →
                </Link>
              </div>
            )}

            <button
              type="button"
              onClick={() => setShowForgot(false)}
              className="mt-5 text-xs text-slate-400 hover:text-white"
            >
              ← Back to Sign In
            </button>
          </>
        )}
      </div>
    </div>
  );
}
