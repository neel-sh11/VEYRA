"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { useAuth } from "@/components/AuthProvider";
import { getAuthConfig, register } from "@/lib/api";
import { SITE_NAME } from "@/lib/site";

export default function RegisterPage() {
  const router = useRouter();
  const { setUser } = useAuth();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [accepted, setAccepted] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [inviteCode, setInviteCode] = useState("");
  // null = not known yet. Registration is never attempted until the server's setting is known.
  const [inviteRequired, setInviteRequired] = useState<boolean | null>(null);
  const [configFailed, setConfigFailed] = useState(false);

  const loadConfig = useCallback(async () => {
    try {
      const config = await getAuthConfig();
      setInviteRequired(Boolean(config.invite_required));
      setConfigFailed(false);
    } catch {
      setInviteRequired(null);
      setConfigFailed(true);
    }
  }, []);

  useEffect(() => {
    void loadConfig();
  }, [loadConfig]);

  const inviteError = error.toLowerCase().includes("invite code");

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (inviteRequired === null) return;
    if (password.length < 8) {
      setError("Password must be at least 8 characters");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const user = await register({
        email,
        password,
        display_name: name,
        accept_terms: accepted,
        ...(inviteRequired ? { invite_code: inviteCode.trim() } : {}),
      });
      setUser(user);
      router.push("/");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-md items-center px-4">
      <form onSubmit={(e) => void submit(e)} className="surface-card w-full p-7">
        <p className="text-xs font-medium uppercase tracking-widest text-[var(--accent)]">
          {SITE_NAME}
        </p>
        <h1 className="font-editorial mt-1 text-3xl">Create your account</h1>
        <p className="mt-1.5 text-sm text-[var(--text-muted)]">
          Save favorites, custom characters, and persistent chats.
        </p>
        <div className="mt-6 space-y-4">
          <label className="block space-y-1.5">
            <span className="text-xs font-medium text-[var(--text-muted)]">Display name</span>
            <input
              required
              minLength={2}
              maxLength={80}
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Your name"
              className="input-field"
            />
          </label>
          <label className="block space-y-1.5">
            <span className="text-xs font-medium text-[var(--text-muted)]">Email</span>
            <input
              required
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
              className="input-field"
            />
          </label>
          <label className="block space-y-1.5">
            <span className="text-xs font-medium text-[var(--text-muted)]">Password</span>
            <input
              required
              minLength={8}
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Password (8+ characters)"
              className="input-field"
            />
          </label>
          {inviteRequired && (
            <label className="block space-y-1.5">
              <span className="text-xs font-medium text-[var(--text-muted)]">Invite code</span>
              <input
                required
                type="text"
                autoComplete="off"
                autoCapitalize="none"
                spellCheck={false}
                maxLength={128}
                value={inviteCode}
                onChange={(e) => setInviteCode(e.target.value)}
                aria-invalid={inviteError}
                aria-describedby={inviteError ? "register-error" : "invite-help"}
                placeholder="Enter your invite code"
                className="input-field"
              />
              <span id="invite-help" className="block text-[11px] text-[var(--text-subtle)]">
                Registration is invite-only during the beta.
              </span>
            </label>
          )}
          <label className="flex items-start gap-2 text-xs leading-5 text-[var(--text-muted)]">
            <input
              required
              type="checkbox"
              checked={accepted}
              onChange={(e) => setAccepted(e.target.checked)}
              className="mt-0.5 h-4 w-4 accent-[var(--accent)]"
            />
            <span>
              I am at least 16 years old and agree to the{" "}
              <Link href="/terms" target="_blank" className="font-medium text-[var(--accent)] hover:underline">
                Terms of Service
              </Link>{" "}
              and{" "}
              <Link href="/privacy" target="_blank" className="font-medium text-[var(--accent)] hover:underline">
                Privacy Policy
              </Link>
              .
            </span>
          </label>
          {configFailed && (
            <div role="alert" className="space-y-2 text-xs text-[var(--danger)]">
              <p>We couldn&apos;t check the registration settings right now. Please try again in a moment.</p>
              <button type="button" onClick={() => void loadConfig()} className="btn-secondary px-3 py-1.5 text-xs">
                Try again
              </button>
            </div>
          )}
          {error && (
            <p id="register-error" role="alert" className="text-xs text-[var(--danger)]">
              {error}
            </p>
          )}
          <button
            type="submit"
            disabled={busy || inviteRequired === null}
            className="btn-primary w-full py-2.5 text-sm"
          >
            {busy ? "Creating…" : "Create account"}
          </button>
        </div>
        <p className="mt-6 text-center text-xs text-[var(--text-muted)]">
          Already have an account?{" "}
          <Link href="/login" className="font-medium text-[var(--accent)] hover:underline">
            Sign in
          </Link>
        </p>
      </form>
    </main>
  );
}
