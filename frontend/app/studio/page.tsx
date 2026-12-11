"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import Avatar from "@/components/Avatar";
import { getMyCharacters } from "@/lib/api";
import type { Character } from "@/types";

export default function StudioPage() {
  const [items, setItems] = useState<Character[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    getMyCharacters()
      .then(setItems)
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  return (
    <main className="mx-auto max-w-6xl px-4 py-10 sm:px-8">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs font-medium uppercase tracking-widest text-[var(--accent)]">
            Creator Studio
          </p>
          <h1 className="font-editorial mt-1 text-4xl">My Characters</h1>
        </div>
        <Link href="/create" className="btn-primary px-4 py-2.5 text-xs">
          New character
        </Link>
      </div>

      {error ? (
        <div className="mt-8 rounded-2xl border border-[var(--danger)] bg-[var(--danger-soft)] p-5 text-sm text-[var(--danger)]">
          {error}.{" "}
          <Link href="/login" className="underline">
            Sign in
          </Link>
        </div>
      ) : loading ? (
        <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {Array.from({ length: 3 }).map((_, idx) => (
            <div key={idx} className="h-44 animate-pulse rounded-2xl bg-[var(--surface)]" />
          ))}
        </div>
      ) : items.length === 0 ? (
        <div className="surface-card mt-8 p-12 text-center">
          <p className="font-medium">You haven&apos;t created a character yet.</p>
          <p className="mt-1.5 text-sm text-[var(--text-muted)]">
            Define a voice, backstory, and greeting to build your first AI companion.
          </p>
          <Link href="/create" className="btn-primary mt-5 inline-flex px-4 py-2 text-xs">
            Create your first character
          </Link>
        </div>
      ) : (
        <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {items.map((c) => (
            <div key={c.id} className="surface-card flex flex-col justify-between p-5">
              <div>
                <div className="flex items-start gap-3">
                  <Avatar name={c.name} src={c.avatar_url} size="md" />
                  <div className="min-w-0">
                    <h2 className="truncate font-semibold">{c.name}</h2>
                    <span className="inline-block rounded-md bg-[var(--surface-2)] px-2 py-0.5 text-[11px] capitalize text-[var(--text-muted)]">
                      {c.visibility}
                    </span>
                  </div>
                </div>
                <p className="mt-3 line-clamp-2 text-sm text-[var(--text-muted)]">
                  {c.short_description}
                </p>
              </div>
              <div className="mt-5 flex gap-2 border-t border-[var(--border)] pt-3.5">
                <Link href={`/chat/${c.id}`} className="btn-secondary px-3 py-1.5 text-xs">
                  Chat
                </Link>
                <Link
                  href={`/characters/${c.id}/edit`}
                  className="btn-primary px-3 py-1.5 text-xs"
                >
                  Edit
                </Link>
              </div>
            </div>
          ))}
        </div>
      )}
    </main>
  );
}
