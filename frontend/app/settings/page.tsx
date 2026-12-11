"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useAuth } from "@/components/AuthProvider";
import { useTheme } from "@/components/ThemeProvider";
import { useToast } from "@/components/ToastProvider";
import ConfirmDialog from "@/components/ConfirmDialog";
import { deleteAccount, exportAccount, logoutAll, updateProfile } from "@/lib/api";
import type { AccentTone, ThemeMode } from "@/types";

export default function SettingsPage() {
  const router = useRouter();
  const { user, setUser } = useAuth();
  const { theme, accent, prefs, setTheme, setAccent, updatePrefs } = useTheme();
  const { notify } = useToast();

  const [displayName, setDisplayName] = useState(user?.display_name ?? "");
  // True once the person has typed in the field; late auth results must not overwrite edits.
  const [nameDirty, setNameDirty] = useState(false);

  // /settings can render before AuthProvider has finished loading the user: fill the field in
  // when the name arrives, but never replace something the person is already editing.
  useEffect(() => {
    if (user?.display_name !== undefined && !nameDirty) {
      setDisplayName(user.display_name);
    }
  }, [user?.display_name, nameDirty]);
  const [saving, setSaving] = useState(false);
  const [confirmingDelete, setConfirmingDelete] = useState(false);
  const [deletePassword, setDeletePassword] = useState("");
  const [deleting, setDeleting] = useState(false);

  async function handleExport() {
    try {
      const data = await exportAccount();
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "persona-data-export.json";
      a.click();
      URL.revokeObjectURL(url);
      notify("Data export downloaded");
    } catch (err) {
      notify((err as Error).message, "error");
    }
  }

  async function handleDeleteAccount() {
    if (deleting || deletePassword.trim() === "") return;
    setDeleting(true);
    try {
      await deleteAccount(deletePassword);
      setUser(null);
      notify("Your account has been deleted");
      router.push("/login");
    } catch (err) {
      notify((err as Error).message, "error");
    } finally {
      setDeleting(false);
      setConfirmingDelete(false);
      setDeletePassword("");
    }
  }

  async function saveProfile(e: React.FormEvent) {
    e.preventDefault();
    if (!displayName.trim()) return;
    setSaving(true);
    try {
      const updated = await updateProfile(displayName.trim());
      setUser(updated);
      setNameDirty(false);
      notify("Profile updated");
    } catch (err) {
      notify((err as Error).message, "error");
    } finally {
      setSaving(false);
    }
  }

  return (
    <main className="mx-auto max-w-3xl px-4 py-10 sm:px-8">
      <h1 className="font-editorial text-4xl">Settings</h1>
      <p className="mt-1.5 text-sm text-[var(--text-muted)]">
        Personalize appearance, chat behavior, and your account.
      </p>

      <div className="mt-8 space-y-6">
        {/* Appearance */}
        <section className="surface-card space-y-5 p-6">
          <h2 className="font-editorial text-2xl">Appearance</h2>
          <div>
            <p className="text-xs font-medium text-[var(--text-muted)]">Theme</p>
            <div className="mt-2 grid grid-cols-3 gap-2">
              {(["light", "dark", "system"] as ThemeMode[]).map((mode) => (
                <button
                  key={mode}
                  type="button"
                  onClick={() => setTheme(mode)}
                  className={`rounded-xl border px-3 py-2.5 text-xs font-medium capitalize transition ${
                    theme === mode
                      ? "border-[var(--accent)] bg-[var(--accent-soft)] text-[var(--accent)]"
                      : "border-[var(--border)] bg-[var(--surface)] text-[var(--text-muted)]"
                  }`}
                >
                  {mode}
                </button>
              ))}
            </div>
          </div>

          <div>
            <p className="text-xs font-medium text-[var(--text-muted)]">Accent tone</p>
            <div className="mt-2 flex gap-2">
              {(["terracotta", "amber"] as AccentTone[]).map((tone) => (
                <button
                  key={tone}
                  type="button"
                  onClick={() => setAccent(tone)}
                  className={`rounded-xl border px-4 py-2 text-xs font-medium capitalize ${
                    accent === tone
                      ? "border-[var(--accent)] bg-[var(--accent-soft)] text-[var(--accent)]"
                      : "border-[var(--border)] bg-[var(--surface)] text-[var(--text-muted)]"
                  }`}
                >
                  {tone}
                </button>
              ))}
            </div>
          </div>
        </section>

        {/* Chat Preferences */}
        <section className="surface-card space-y-4 p-6">
          <h2 className="font-editorial text-2xl">Chat Preferences</h2>
          <label className="flex items-center justify-between text-sm">
            <span>Show message timestamps</span>
            <input
              type="checkbox"
              checked={prefs.showTimestamps}
              onChange={(e) => updatePrefs({ showTimestamps: e.target.checked })}
              className="h-4 w-4 accent-[var(--accent)]"
            />
          </label>
          <label className="flex items-center justify-between text-sm">
            <span>Press Enter to send messages</span>
            <input
              type="checkbox"
              checked={prefs.enterToSend}
              onChange={(e) => updatePrefs({ enterToSend: e.target.checked })}
              className="h-4 w-4 accent-[var(--accent)]"
            />
          </label>
          <div className="flex items-center justify-between text-sm">
            <span>Message density</span>
            <select
              value={prefs.density}
              onChange={(e) =>
                updatePrefs({ density: e.target.value as "comfortable" | "compact" })
              }
              className="input-field w-36 py-1.5 text-xs"
            >
              <option value="comfortable">Comfortable</option>
              <option value="compact">Compact</option>
            </select>
          </div>
        </section>

        {/* Account & Privacy */}
        {user && (
          <section className="surface-card space-y-5 p-6">
            <h2 className="font-editorial text-2xl">Account &amp; Privacy</h2>
            <form onSubmit={(e) => void saveProfile(e)} className="flex flex-col gap-3 sm:flex-row">
              <input
                value={displayName}
                onChange={(e) => {
                  setDisplayName(e.target.value);
                  setNameDirty(true);
                }}
                minLength={2}
                maxLength={80}
                aria-label="Display name"
                placeholder="Display name"
                className="input-field flex-1"
              />
              <button type="submit" disabled={saving} className="btn-primary px-5 py-2.5 text-xs">
                {saving ? "Saving…" : "Update name"}
              </button>
            </form>
            <div className="border-t border-[var(--border)] pt-4">
              <button
                type="button"
                onClick={async () => {
                  await logoutAll();
                  setUser(null);
                  notify("Signed out of all devices");
                  router.push("/login");
                }}
                className="rounded-xl border border-[var(--danger)] px-4 py-2 text-xs font-medium text-[var(--danger)] hover:bg-[var(--danger-soft)]"
              >
                Sign out of all devices
              </button>
            </div>
            <div className="space-y-3 border-t border-[var(--border)] pt-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <p className="text-sm text-[var(--text-muted)]">
                  Download a copy of your account, characters and conversations.
                </p>
                <button type="button" onClick={() => void handleExport()} className="btn-secondary px-4 py-2 text-xs">
                  Export my data
                </button>
              </div>
              <div className="flex flex-wrap items-center justify-between gap-3">
                <p className="text-sm text-[var(--text-muted)]">
                  Permanently delete your account and conversations. This cannot be undone.
                </p>
                <button
                  type="button"
                  onClick={() => setConfirmingDelete(true)}
                  className="rounded-xl bg-[var(--danger)] px-4 py-2 text-xs font-medium text-white hover:opacity-90"
                >
                  Delete account
                </button>
              </div>
            </div>
          </section>
        )}

        <ConfirmDialog
          open={confirmingDelete}
          title="Delete your account?"
          description="Enter your password to confirm. Your conversations, favorites and private characters will be removed permanently."
          confirmLabel={deleting ? "Deleting…" : "Delete forever"}
          confirmDisabled={deleting || deletePassword.trim() === ""}
          danger
          onConfirm={() => void handleDeleteAccount()}
          onCancel={() => {
            setConfirmingDelete(false);
            setDeletePassword("");
          }}
          body={
            <input
              type="password"
              autoComplete="current-password"
              aria-label="Confirm password"
              placeholder="Your password"
              value={deletePassword}
              onChange={(e) => setDeletePassword(e.target.value)}
              className="input-field mt-4 w-full"
            />
          }
        />
      </div>
    </main>
  );
}
