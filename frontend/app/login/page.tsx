"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useAuth } from "@/components/AuthProvider";
import { login } from "@/lib/api";
import { CONTACT_EMAIL, SITE_NAME } from "@/lib/site";

export default function LoginPage() {
  const router = useRouter();
  const { setUser } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const contactEmail = CONTACT_EMAIL.trim();

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const user = await login({ email, password });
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
        <h1 className="font-editorial mt-1 text-3xl">Welcome back</h1>
        <p className="mt-1.5 text-sm text-[var(--text-muted)]">Continue your conversations.</p>
        <div className="mt-6 space-y-4">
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
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Password"
              className="input-field"
            />
          </label>
          {error && <p role="alert" className="text-xs text-[var(--danger)]">{error}</p>}
          <button type="submit" disabled={busy} className="btn-primary w-full py-2.5 text-sm">
            {busy ? "Signing in…" : "Sign in"}
          </button>
        </div>
        {contactEmail && (
          <p className="mt-4 text-center text-xs text-[var(--text-subtle)]">
            Forgot your password? Contact{" "}
            <a href={`mailto:${contactEmail}`} className="font-medium text-[var(--accent)] hover:underline">
              {contactEmail}
            </a>{" "}
            for manual account recovery during beta.
          </p>
        )}
        <p className="mt-6 text-center text-xs text-[var(--text-muted)]">
          New here?{" "}
          <Link href="/register" className="font-medium text-[var(--accent)] hover:underline">
            Create an account
          </Link>
        </p>
      </form>
    </main>
  );
}
