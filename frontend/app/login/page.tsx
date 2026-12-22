"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowRight, AtSign, KeyRound, Lock, Mail, Phone, ShieldCheck } from "lucide-react";
import { apiFetch, setTokens } from "@/lib/api";
import { useApp } from "@/components/AppContext";

type AuthTab = "password" | "otp";
type IdentifierMode = "email" | "phone" | "username";

interface AuthMethodsInfo {
  otp_login: { enabled: boolean; sms_configured: boolean; email_configured: boolean; dev_preview_mode: boolean };
  google_oauth: { enabled: boolean; client_id: string | null };
}

declare global {
  interface Window {
    google?: {
      accounts?: {
        id?: {
          initialize: (cfg: { client_id: string; callback: (resp: { credential: string }) => void }) => void;
          renderButton: (el: HTMLElement, opts: Record<string, unknown>) => void;
        };
      };
    };
  }
}

export default function LoginPage() {
  const router = useRouter();
  const { refreshProfile, notify } = useApp();

  const [authTab, setAuthTab] = useState<AuthTab>("password");
  const [idMode, setIdMode] = useState<IdentifierMode>("email");
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");

  // OTP flow
  const [otpIdentifier, setOtpIdentifier] = useState("");
  const [otpCode, setOtpCode] = useState("");
  const [otpSent, setOtpSent] = useState(false);
  const [devOtp, setDevOtp] = useState<string | null>(null);

  // Forgot password flow
  const [showForgot, setShowForgot] = useState(false);
  const [forgotIdentifier, setForgotIdentifier] = useState("");
  const [devResetToken, setDevResetToken] = useState<string | null>(null);

  const [methodsInfo, setMethodsInfo] = useState<AuthMethodsInfo | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    apiFetch<AuthMethodsInfo>("/api/auth/methods")
      .then((info) => {
        setMethodsInfo(info);
        if (info.google_oauth.enabled && info.google_oauth.client_id && typeof window !== "undefined") {
          const script = document.createElement("script");
          script.src = "https://accounts.google.com/gsi/client";
          script.async = true;
          script.defer = true;
          script.onload = () => {
            const container = document.getElementById("google-signin-btn");
            if (container && window.google?.accounts?.id && info.google_oauth.client_id) {
              window.google.accounts.id.initialize({
                client_id: info.google_oauth.client_id,
                callback: async (resp: { credential: string }) => {
                  try {
                    const tok = await apiFetch<{ access_token: string; refresh_token: string }>("/api/auth/google", {
                      method: "POST",
                      body: JSON.stringify({ id_token: resp.credential }),
                    });
                    setTokens(tok.access_token, tok.refresh_token);
                    await refreshProfile();
                    notify("success", "Signed in with Google.");
                    router.push("/dashboard");
                  } catch (err) {
                    setError(err instanceof Error ? err.message : "Google Sign-In failed.");
                  }
                },
              });
              window.google.accounts.id.renderButton(container, {
                theme: "filled_black",
                size: "large",
                width: 360,
              });
            }
          };
          document.body.appendChild(script);
        }
      })
      .catch(() => {});
  }, [notify, refreshProfile, router]);

  async function handlePasswordLogin(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const res = await apiFetch<{ access_token: string; refresh_token: string }>("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({ identifier, password }),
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

  async function handleRequestOtp(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const res = await apiFetch<{ message: string; dev_otp?: string }>("/api/auth/otp/request", {
        method: "POST",
        body: JSON.stringify({ identifier: otpIdentifier }),
      });
      setOtpSent(true);
      setDevOtp(res.dev_otp || null);
      notify("info", res.message);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to send verification code.");
    } finally {
      setLoading(false);
    }
  }

  async function handleVerifyOtp(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const res = await apiFetch<{ access_token: string; refresh_token: string }>("/api/auth/otp/verify", {
        method: "POST",
        body: JSON.stringify({ identifier: otpIdentifier, code: otpCode }),
      });
      setTokens(res.access_token, res.refresh_token);
      await refreshProfile();
      notify("success", "Verified! Welcome back to FinSight AI.");
      router.push("/dashboard");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Invalid verification code.");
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
        body: JSON.stringify({ identifier: forgotIdentifier }),
      });
      notify("info", res.message);
      if (res.dev_reset_token) {
        setDevResetToken(res.dev_reset_token);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to initiate password reset.");
    }
  }

  const placeholderMap: Record<IdentifierMode, string> = {
    email: "analyst@company.com",
    phone: "+919876543210",
    username: "aarav_analyst",
  };

  const labelMap: Record<IdentifierMode, string> = {
    email: "Email Address",
    phone: "Phone Number (with country code)",
    username: "Username",
  };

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
              Sign in with Email, Phone Number, Username, or One-Time Code.
            </p>

            {/* Primary Auth Mode Tabs */}
            <div className="mt-5 grid grid-cols-2 gap-1 p-1 rounded-xl bg-slate-900 border border-slate-800 text-xs font-medium">
              <button
                type="button"
                onClick={() => {
                  setAuthTab("password");
                  setError("");
                }}
                className={`py-2 rounded-lg transition-colors ${
                  authTab === "password" ? "bg-blue-600 text-white" : "text-slate-400 hover:text-slate-200"
                }`}
              >
                Password Sign In
              </button>
              <button
                type="button"
                onClick={() => {
                  setAuthTab("otp");
                  setError("");
                }}
                className={`py-2 rounded-lg transition-colors ${
                  authTab === "otp" ? "bg-cyan-600 text-white" : "text-slate-400 hover:text-slate-200"
                }`}
              >
                One-Time Code (OTP)
              </button>
            </div>

            {error && (
              <div className="mt-4 p-3 rounded-xl bg-rose-950/60 border border-rose-500/40 text-rose-200 text-xs">
                {error}
              </div>
            )}

            {authTab === "password" ? (
              <form onSubmit={handlePasswordLogin} className="mt-5 space-y-4">
                <div>
                  <div className="flex items-center justify-between mb-1.5">
                    <label className="text-xs font-medium text-slate-300">{labelMap[idMode]}</label>
                    <div className="flex gap-1 text-[11px]">
                      {(["email", "phone", "username"] as IdentifierMode[]).map((m) => (
                        <button
                          key={m}
                          type="button"
                          onClick={() => setIdMode(m)}
                          className={`px-2 py-0.5 rounded-md capitalize border ${
                            idMode === m
                              ? "border-cyan-500/50 bg-cyan-500/15 text-cyan-300"
                              : "border-slate-800 text-slate-400 hover:text-slate-200"
                          }`}
                        >
                          {m}
                        </button>
                      ))}
                    </div>
                  </div>
                  <div className="relative">
                    {idMode === "email" && <Mail className="w-4 h-4 text-slate-500 absolute left-3.5 top-3" />}
                    {idMode === "phone" && <Phone className="w-4 h-4 text-slate-500 absolute left-3.5 top-3" />}
                    {idMode === "username" && <AtSign className="w-4 h-4 text-slate-500 absolute left-3.5 top-3" />}
                    <input
                      type={idMode === "email" ? "email" : idMode === "phone" ? "tel" : "text"}
                      required
                      value={identifier}
                      onChange={(e) => setIdentifier(e.target.value)}
                      placeholder={placeholderMap[idMode]}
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
            ) : (
              <div className="mt-5 space-y-4">
                {methodsInfo && !methodsInfo.otp_login.enabled && (
                  <div className="p-3 rounded-xl bg-amber-950/40 border border-amber-500/30 text-xs text-amber-200">
                    OTP delivery requires Twilio (SMS) or SMTP (Email) credentials in production. Use Password Sign In or configure delivery credentials.
                  </div>
                )}

                {!otpSent ? (
                  <form onSubmit={handleRequestOtp} className="space-y-4">
                    <div>
                      <label className="block text-xs font-medium text-slate-300 mb-1.5">
                        Registered Email or Phone Number
                      </label>
                      <div className="relative">
                        <ShieldCheck className="w-4 h-4 text-slate-500 absolute left-3.5 top-3" />
                        <input
                          type="text"
                          required
                          value={otpIdentifier}
                          onChange={(e) => setOtpIdentifier(e.target.value)}
                          placeholder="analyst@company.com or +919876543210"
                          className="w-full pl-10 pr-4 py-2.5 rounded-xl bg-slate-900 border border-slate-700 text-sm text-white focus:outline-none focus:border-cyan-500"
                        />
                      </div>
                    </div>
                    <button
                      type="submit"
                      disabled={loading}
                      className="w-full py-2.5 rounded-xl bg-cyan-600 hover:bg-cyan-500 disabled:opacity-50 text-white font-medium text-sm"
                    >
                      {loading ? "Sending code..." : "Send 6-Digit Verification Code"}
                    </button>
                  </form>
                ) : (
                  <form onSubmit={handleVerifyOtp} className="space-y-4">
                    {devOtp && (
                      <div className="p-3 rounded-xl bg-cyan-950/50 border border-cyan-500/30 text-xs text-cyan-200">
                        Development Mode OTP Code: <strong className="font-mono text-sm text-white">{devOtp}</strong>
                      </div>
                    )}
                    <div>
                      <label className="block text-xs font-medium text-slate-300 mb-1.5">
                        Enter 6-Digit Code sent to <span className="text-cyan-300">{otpIdentifier}</span>
                      </label>
                      <input
                        type="text"
                        required
                        maxLength={6}
                        pattern="\d{6}"
                        value={otpCode}
                        onChange={(e) => setOtpCode(e.target.value.replace(/\D/g, ""))}
                        placeholder="123456"
                        className="w-full px-4 py-2.5 rounded-xl bg-slate-900 border border-slate-700 text-center font-mono tracking-widest text-lg text-white focus:outline-none focus:border-cyan-500"
                      />
                    </div>
                    <button
                      type="submit"
                      disabled={loading || otpCode.length !== 6}
                      className="w-full py-2.5 rounded-xl bg-cyan-600 hover:bg-cyan-500 disabled:opacity-50 text-white font-medium text-sm"
                    >
                      {loading ? "Verifying..." : "Verify & Sign In"}
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setOtpSent(false);
                        setOtpCode("");
                        setDevOtp(null);
                      }}
                      className="text-xs text-slate-400 hover:text-white"
                    >
                      ← Use a different email or phone number
                    </button>
                  </form>
                )}
              </div>
            )}

            {methodsInfo?.google_oauth.enabled && (
              <div className="mt-5 pt-5 border-t border-slate-800 space-y-3">
                <p className="text-center text-[11px] uppercase tracking-wider text-slate-500">Or continue with</p>
                <div id="google-signin-btn" className="flex justify-center" />
              </div>
            )}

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
              Enter your registered email, phone number, or username to generate a password reset token.
            </p>

            <form onSubmit={handleForgot} className="mt-5 space-y-4">
              <input
                type="text"
                required
                value={forgotIdentifier}
                onChange={(e) => setForgotIdentifier(e.target.value)}
                placeholder="email, +919876543210, or username"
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
