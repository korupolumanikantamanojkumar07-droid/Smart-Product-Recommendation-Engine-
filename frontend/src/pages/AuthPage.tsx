import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { FileSpreadsheet, Lock, Mail, Sparkles, User as UserIcon, X } from "lucide-react";
import { api } from "../api/client";
import { useApp } from "../context/AppContext";

const SAMPLE_GOOGLE_ACCOUNTS = [
  { name: "Aarav Mehta", email: "aarav.mehta@gmail.com", sub: "google-sub-aarav-01" },
  { name: "Priya Nair", email: "priya.nair@gmail.com", sub: "google-sub-priya-02" },
];

const AuthPage: React.FC = () => {
  const [mode, setMode] = useState<"signin" | "signup">("signin");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  // Google Sign-In Picker Modal
  const [googleOpen, setGoogleOpen] = useState(false);
  const [gName, setGName] = useState("");
  const [gEmail, setGEmail] = useState("");

  const { setAuthUser, pushToast } = useApp();
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const completeAuth = (res: {
    user_id: string;
    name: string;
    email: string;
    token: string;
    auth_provider?: string;
    avatar_url?: string;
  }, title: string, subtitle: string) => {
    setAuthUser({
      user_id: res.user_id,
      name: res.name,
      email: res.email,
      token: res.token,
      auth_provider: res.auth_provider,
      avatar_url: res.avatar_url,
    });
    queryClient.invalidateQueries({ queryKey: ["recommend"] });
    queryClient.invalidateQueries({ queryKey: ["activity-feed"] });
    pushToast(title, subtitle, "success");
    navigate("/");
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (mode === "signup" && name.trim().length < 2) {
      setError("Please enter your full name (at least 2 characters).");
      return;
    }
    if (password.length < 6) {
      setError("Password must be at least 6 characters.");
      return;
    }

    setLoading(true);
    try {
      const res =
        mode === "signup"
          ? await api.signup({ name: name.trim(), email: email.trim(), password })
          : await api.signin({ email: email.trim(), password });

      completeAuth(
        res,
        mode === "signup" ? "Account Created!" : "Welcome Back!",
        "You are now signed in to Buy Smart"
      );
    } catch (err: any) {
      setError(err.message || "Authentication failed");
    } finally {
      setLoading(false);
    }
  };

  const handleGoogleSignIn = async (acctName: string, acctEmail: string, sub = "") => {
    setError(null);
    setLoading(true);
    try {
      const res = await api.googleAuth({
        name: acctName.trim(),
        email: acctEmail.trim(),
        google_sub: sub || `google_${acctEmail.trim().toLowerCase()}`,
      });
      setGoogleOpen(false);
      completeAuth(
        res,
        res.is_new_user ? "Google Account Registered!" : "Signed in with Google!",
        "Welcome to Buy Smart"
      );
    } catch (err: any) {
      setError(err.message || "Google sign-in failed");
    } finally {
      setLoading(false);
    }
  };

  const fillDemo = () => {
    setMode("signin");
    setEmail("maya@buysmart.in");
    setPassword("Password123!");
  };

  return (
    <div className="mx-auto flex min-h-[75vh] max-w-md items-center px-4 py-12">
      <div className="w-full rounded-3xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-7 shadow-2xl">
        <div className="mb-6 text-center">
          <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-indigo-600 to-pink-500 text-white shadow-glow">
            <Sparkles className="h-6 w-6" />
          </div>
          <h1 className="font-display text-2xl font-extrabold text-slate-900 dark:text-white">
            {mode === "signin" ? "Sign in to Buy Smart" : "Create your Buy Smart account"}
          </h1>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            Save your wishlist, shopping bag, and personalized deals
          </p>
        </div>

        {/* Continue with Google */}
        <button
          type="button"
          disabled={loading}
          onClick={() => setGoogleOpen(true)}
          className="mb-5 flex w-full items-center justify-center gap-3 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 py-2.5 px-4 text-sm font-semibold text-slate-800 dark:text-slate-100 hover:bg-slate-50 dark:hover:bg-slate-700/80 shadow-sm transition"
        >
          <svg className="h-5 w-5" viewBox="0 0 24 24" aria-hidden="true">
            <path
              fill="#4285F4"
              d="M23.745 12.27c0-.7-.06-1.4-.19-2.07H12v4.51h6.6c-.29 1.52-1.14 2.82-2.4 3.68v3.05h3.88c2.27-2.09 3.665-5.17 3.665-9.17Z"
            />
            <path
              fill="#34A853"
              d="M12 24c3.24 0 5.95-1.08 7.93-2.91l-3.88-3.05c-1.08.72-2.45 1.16-4.05 1.16-3.12 0-5.77-2.11-6.72-4.96H1.29v3.14C3.26 21.3 7.31 24 12 24Z"
            />
            <path
              fill="#FBBC05"
              d="M5.28 14.24c-.24-.72-.38-1.49-.38-2.24s.14-1.52.38-2.24V6.62H1.29C.47 8.24 0 10.06 0 12s.47 3.76 1.29 5.38l3.99-3.14Z"
            />
            <path
              fill="#EA4335"
              d="M12 4.75c1.77 0 3.35.61 4.6 1.8l3.42-3.42C17.95 1.19 15.24 0 12 0 7.31 0 3.26 2.7 1.29 6.62l3.99 3.14c.95-2.85 3.6-4.96 6.72-4.96Z"
            />
          </svg>
          Continue with Google
        </button>

        <div className="relative mb-5">
          <div className="absolute inset-0 flex items-center">
            <span className="w-full border-t border-slate-200 dark:border-slate-800" />
          </div>
          <div className="relative flex justify-center text-[11px] uppercase">
            <span className="bg-white dark:bg-slate-900 px-2.5 text-slate-400 font-semibold">
              Or continue with email
            </span>
          </div>
        </div>

        <div className="mb-5 grid grid-cols-2 rounded-xl bg-slate-100 dark:bg-slate-800 p-1">
          <button
            type="button"
            onClick={() => {
              setMode("signin");
              setError(null);
            }}
            className={`rounded-lg py-2 text-xs font-bold transition ${
              mode === "signin"
                ? "bg-white dark:bg-slate-900 text-indigo-600 dark:text-indigo-400 shadow-sm"
                : "text-slate-500"
            }`}
          >
            Sign In
          </button>
          <button
            type="button"
            onClick={() => {
              setMode("signup");
              setError(null);
            }}
            className={`rounded-lg py-2 text-xs font-bold transition ${
              mode === "signup"
                ? "bg-white dark:bg-slate-900 text-indigo-600 dark:text-indigo-400 shadow-sm"
                : "text-slate-500"
            }`}
          >
            Sign Up
          </button>
        </div>

        {error && (
          <div className="mb-4 rounded-xl border border-rose-200 dark:border-rose-900 bg-rose-50 dark:bg-rose-950/40 px-3.5 py-2.5 text-xs font-medium text-rose-700 dark:text-rose-300">
            {error}
          </div>
        )}

        <form onSubmit={submit} className="space-y-4">
          {mode === "signup" && (
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-300">
                Full Name
              </label>
              <div className="relative">
                <UserIcon className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                <input
                  type="text"
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Rohan Kulkarni"
                  className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 pl-9 pr-3 py-2.5 text-sm focus:border-indigo-500 focus:outline-none"
                />
              </div>
            </div>
          )}

          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-300">
              Email Address
            </label>
            <div className="relative">
              <Mail className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
                className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 pl-9 pr-3 py-2.5 text-sm focus:border-indigo-500 focus:outline-none"
              />
            </div>
          </div>

          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-300">
              Password
            </label>
            <div className="relative">
              <Lock className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
              <input
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 pl-9 pr-3 py-2.5 text-sm focus:border-indigo-500 focus:outline-none"
              />
            </div>
          </div>

          <button
            type="submit"
            disabled={loading}
            className="w-full rounded-xl bg-gradient-to-r from-indigo-600 to-pink-600 py-3 text-sm font-bold text-white shadow-glow hover:opacity-95 disabled:opacity-60 transition"
          >
            {loading ? "Authenticating..." : mode === "signin" ? "Sign In" : "Create Account"}
          </button>
        </form>

        <div className="mt-5 border-t border-slate-100 dark:border-slate-800 pt-4 text-center">
          <button
            type="button"
            onClick={fillDemo}
            className="text-xs font-semibold text-indigo-600 dark:text-indigo-400 hover:underline"
          >
            Use Demo Account (maya@buysmart.in / Password123!)
          </button>
        </div>
      </div>

      {/* Google Account Picker Modal */}
      {googleOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 backdrop-blur-sm p-4">
          <div className="w-full max-w-sm rounded-3xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-6 shadow-2xl space-y-4">
            <div className="flex items-center justify-between">
              <div className="font-display text-base font-bold">Choose a Google account</div>
              <button
                type="button"
                onClick={() => setGoogleOpen(false)}
                className="rounded-lg p-1 hover:bg-slate-100 dark:hover:bg-slate-800"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <p className="text-xs text-slate-500">
              Sign in quickly with your Google account. Your profile is stored securely on this device.
            </p>

            <div className="space-y-2">
              {SAMPLE_GOOGLE_ACCOUNTS.map((acct) => (
                <button
                  key={acct.email}
                  type="button"
                  onClick={() => handleGoogleSignIn(acct.name, acct.email, acct.sub)}
                  className="flex w-full items-center gap-3 rounded-2xl border border-slate-200 dark:border-slate-800 p-3 text-left hover:border-indigo-400 hover:bg-indigo-50/40 dark:hover:bg-indigo-950/30 transition"
                >
                  <div className="flex h-9 w-9 items-center justify-center rounded-full bg-indigo-600 text-xs font-bold text-white">
                    {acct.name[0]}
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="text-sm font-semibold truncate">{acct.name}</div>
                    <div className="text-xs text-slate-500 truncate">{acct.email}</div>
                  </div>
                </button>
              ))}
            </div>

            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (gName.trim().length >= 2 && gEmail.includes("@")) {
                  handleGoogleSignIn(gName, gEmail);
                }
              }}
              className="border-t border-slate-200 dark:border-slate-800 pt-3 space-y-2.5"
            >
              <div className="text-[11px] font-semibold text-slate-500">Or enter another Google account:</div>
              <input
                type="text"
                required
                value={gName}
                onChange={(e) => setGName(e.target.value)}
                placeholder="Full Name"
                className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-3 py-2 text-xs"
              />
              <input
                type="email"
                required
                value={gEmail}
                onChange={(e) => setGEmail(e.target.value)}
                placeholder="your.name@gmail.com"
                className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-3 py-2 text-xs"
              />
              <button
                type="submit"
                disabled={loading}
                className="w-full rounded-xl bg-indigo-600 py-2 text-xs font-bold text-white hover:bg-indigo-500"
              >
                Sign in with this Google Account
              </button>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};

export default AuthPage;
