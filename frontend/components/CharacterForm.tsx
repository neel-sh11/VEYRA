"use client";

import Link from "next/link";
import { useState } from "react";
import Avatar from "@/components/Avatar";
import ConfirmDialog from "@/components/ConfirmDialog";
import type { CharacterInput, Visibility } from "@/types";

const PRESET_CATEGORIES = [
  "Anime & Fiction",
  "Fantasy",
  "Romance",
  "Mystery",
  "Roleplay",
  "Productivity",
  "Learning",
  "Friends & Companions",
  "Original Characters",
];

interface CharacterFormProps {
  initial: CharacterInput;
  mode: "create" | "edit";
  onSubmit: (data: CharacterInput) => Promise<void>;
  onDelete?: () => Promise<void>;
}

export default function CharacterForm({ initial, mode, onSubmit, onDelete }: CharacterFormProps) {
  const [form, setForm] = useState<CharacterInput>(initial);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);

  const setField = (key: keyof CharacterInput, val: string) =>
    setForm((prev) => ({ ...prev, [key]: val }));

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await onSubmit(form);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={(e) => void handleSubmit(e)} className="mt-8 grid gap-6 lg:grid-cols-[1fr_320px]">
      <div className="space-y-6">
        <section className="surface-card space-y-4 p-6">
          <h2 className="font-editorial text-2xl">Identity</h2>
          <div className="grid gap-4 sm:grid-cols-2">
            <label className="block space-y-1.5">
              <span className="text-xs font-medium text-[var(--text-muted)]">Name</span>
              <input
                required
                minLength={2}
                maxLength={100}
                value={form.name}
                onChange={(e) => setField("name", e.target.value)}
                className="input-field"
                placeholder="Mira"
              />
            </label>
            <label className="block space-y-1.5">
              <span className="text-xs font-medium text-[var(--text-muted)]">Avatar URL</span>
              <input
                type="url"
                value={form.avatar_url ?? ""}
                onChange={(e) =>
                  setForm((prev) => ({ ...prev, avatar_url: e.target.value || null }))
                }
                className="input-field"
                placeholder="https://…"
              />
            </label>
          </div>
          <label className="block space-y-1.5">
            <span className="text-xs font-medium text-[var(--text-muted)]">Short description</span>
            <input
              required
              minLength={10}
              maxLength={300}
              value={form.short_description}
              onChange={(e) => setField("short_description", e.target.value)}
              className="input-field"
              placeholder="A warm, observant archivist who remembers every story…"
            />
          </label>
          <label className="block space-y-1.5">
            <span className="text-xs font-medium text-[var(--text-muted)]">Long description</span>
            <textarea
              maxLength={5000}
              value={form.long_description}
              onChange={(e) => setField("long_description", e.target.value)}
              className="input-field min-h-24"
              placeholder="Context people should see on the character profile page."
            />
          </label>
        </section>

        <section className="surface-card space-y-4 p-6">
          <h2 className="font-editorial text-2xl">Personality &amp; Voice</h2>
          <label className="block space-y-1.5">
            <span className="text-xs font-medium text-[var(--text-muted)]">Personality</span>
            <textarea
              required
              minLength={10}
              maxLength={5000}
              value={form.personality}
              onChange={(e) => setField("personality", e.target.value)}
              className="input-field min-h-24"
              placeholder="Core traits, values, emotional tendencies…"
            />
          </label>
          <label className="block space-y-1.5">
            <span className="text-xs font-medium text-[var(--text-muted)]">Background</span>
            <textarea
              required
              minLength={10}
              maxLength={5000}
              value={form.background}
              onChange={(e) => setField("background", e.target.value)}
              className="input-field min-h-24"
              placeholder="History, world, occupation, relationships…"
            />
          </label>
          <label className="block space-y-1.5">
            <span className="text-xs font-medium text-[var(--text-muted)]">Speaking style</span>
            <textarea
              required
              minLength={5}
              maxLength={3000}
              value={form.speaking_style}
              onChange={(e) => setField("speaking_style", e.target.value)}
              className="input-field min-h-20"
              placeholder="Calm, concise, dry humor, thoughtful questions…"
            />
          </label>
        </section>

        <section className="surface-card space-y-4 p-6">
          <h2 className="font-editorial text-2xl">Behavior</h2>
          <label className="block space-y-1.5">
            <span className="text-xs font-medium text-[var(--text-muted)]">Greeting</span>
            <textarea
              required
              maxLength={2000}
              value={form.greeting}
              onChange={(e) => setField("greeting", e.target.value)}
              className="input-field min-h-20"
              placeholder="First message when a new conversation begins."
            />
          </label>
          <label className="block space-y-1.5">
            <span className="text-xs font-medium text-[var(--text-muted)]">Example dialogue</span>
            <textarea
              maxLength={5000}
              value={form.example_dialogue}
              onChange={(e) => setField("example_dialogue", e.target.value)}
              className="input-field min-h-24"
              placeholder={"User: How do you stay calm?\nCharacter: Practice and tea."}
            />
          </label>
          <label className="block space-y-1.5">
            <span className="text-xs font-medium text-[var(--text-muted)]">
              Additional instructions
            </span>
            <span className="block text-[11px] text-[var(--text-subtle)]">
              Private to you as creator. Platform safety rules always take higher priority.
            </span>
            <textarea
              maxLength={5000}
              value={form.system_instructions}
              onChange={(e) => setField("system_instructions", e.target.value)}
              className="input-field min-h-24"
            />
          </label>
        </section>
      </div>

      {/* Live Preview + Discovery Sidebar */}
      <aside className="space-y-5 lg:sticky lg:top-6 lg:self-start">
        <section className="surface-card p-5">
          <p className="text-[11px] font-medium uppercase tracking-wider text-[var(--text-subtle)]">
            Live Card Preview
          </p>
          <div className="mt-3 flex items-start gap-3">
            <Avatar name={form.name || "Character"} src={form.avatar_url} size="md" />
            <div className="min-w-0">
              <p className="truncate font-semibold">{form.name || "Character Name"}</p>
              <p className="text-xs text-[var(--text-subtle)]">{form.category || "Uncategorized"}</p>
            </div>
          </div>
          <p className="mt-3 line-clamp-2 text-xs leading-5 text-[var(--text-muted)]">
            {form.short_description || "Your short character summary will appear here."}
          </p>
          {form.greeting && (
            <p className="mt-3 rounded-lg bg-[var(--surface)] p-2.5 text-xs italic text-[var(--text-muted)]">
              &ldquo;{form.greeting}&rdquo;
            </p>
          )}
        </section>

        <section className="surface-card space-y-4 p-5">
          <h2 className="text-sm font-semibold">Discovery &amp; Visibility</h2>
          <label className="block space-y-1.5">
            <span className="text-xs font-medium text-[var(--text-muted)]">Category</span>
            <input
              list="category-presets"
              maxLength={80}
              value={form.category ?? ""}
              onChange={(e) => setField("category", e.target.value)}
              className="input-field text-sm"
              placeholder="Select or type a category"
            />
            <datalist id="category-presets">
              {PRESET_CATEGORIES.map((cat) => (
                <option key={cat} value={cat} />
              ))}
            </datalist>
          </label>
          <label className="block space-y-1.5">
            <span className="text-xs font-medium text-[var(--text-muted)]">Tags</span>
            <input
              maxLength={500}
              value={form.tags}
              onChange={(e) => setField("tags", e.target.value)}
              className="input-field text-sm"
              placeholder="fantasy, calm, mentor"
            />
          </label>
          <label className="block space-y-1.5">
            <span className="text-xs font-medium text-[var(--text-muted)]">Visibility</span>
            <select
              value={form.visibility}
              onChange={(e) =>
                setForm((prev) => ({ ...prev, visibility: e.target.value as Visibility }))
              }
              className="input-field text-sm"
            >
              <option value="private">Private</option>
              <option value="unlisted">Unlisted</option>
              <option value="public">Public</option>
            </select>
          </label>
        </section>

        {error && (
          <div className="rounded-xl border border-[var(--danger)] bg-[var(--danger-soft)] p-3.5 text-xs text-[var(--danger)]">
            {error}
          </div>
        )}

        <button type="submit" disabled={busy} className="btn-primary w-full py-3 text-sm disabled:opacity-50">
          {busy ? "Saving…" : mode === "create" ? "Create character" : "Save changes"}
        </button>

        {mode === "edit" && onDelete && (
          <button
            type="button"
            onClick={() => setConfirmOpen(true)}
            className="w-full rounded-xl border border-[var(--danger)] py-2.5 text-xs font-medium text-[var(--danger)] hover:bg-[var(--danger-soft)]"
          >
            Delete character
          </button>
        )}

        <Link href="/studio" className="block text-center text-xs text-[var(--text-subtle)] hover:text-[var(--text)]">
          Back to Creator Studio
        </Link>
      </aside>

      <ConfirmDialog
        open={confirmOpen}
        title="Delete character"
        description="Delete this character and all conversations attached to it? This cannot be undone."
        confirmLabel="Delete"
        danger
        onConfirm={() => {
          setConfirmOpen(false);
          if (onDelete) void onDelete();
        }}
        onCancel={() => setConfirmOpen(false)}
      />
    </form>
  );
}
