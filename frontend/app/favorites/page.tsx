"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useAuth } from "@/components/AuthProvider";
import CharacterCard from "@/components/CharacterCard";
import { getCharacters } from "@/lib/api";
import type { Character } from "@/types";

export default function FavoritesPage() {
  const { user, loading: authLoading } = useAuth();
  const [items, setItems] = useState<Character[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (authLoading) return;
    if (!user) {
      setLoading(false);
      return;
    }
    getCharacters({ favorites_only: true, limit: 50 })
      .then(setItems)
      .catch(() => setItems([]))
      .finally(() => setLoading(false));
  }, [user, authLoading]);

  return (
    <main className="mx-auto max-w-6xl px-4 py-10 sm:px-8">
      <h1 className="font-editorial text-4xl">Favorites</h1>
      <p className="mt-1.5 text-sm text-[var(--text-muted)]">
        Characters you&apos;ve saved for quick access.
      </p>

      {!authLoading && !user ? (
        <div className="surface-card mt-8 p-10 text-center">
          <p className="text-sm text-[var(--text-muted)]">Sign in to view your favorite characters.</p>
          <Link href="/login" className="btn-primary mt-4 inline-flex px-4 py-2 text-xs">
            Sign in
          </Link>
        </div>
      ) : loading ? (
        <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {Array.from({ length: 3 }).map((_, idx) => (
            <div key={idx} className="h-48 animate-pulse rounded-2xl bg-[var(--surface)]" />
          ))}
        </div>
      ) : items.length === 0 ? (
        <div className="surface-card mt-8 p-12 text-center">
          <p className="font-medium">No favorites yet.</p>
          <p className="mt-1.5 text-sm text-[var(--text-muted)]">
            Click the heart icon on any character to pin them here.
          </p>
          <Link href="/" className="btn-primary mt-5 inline-flex px-4 py-2 text-xs">
            Explore characters
          </Link>
        </div>
      ) : (
        <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {items.map((c) => (
            <CharacterCard
              key={c.id}
              character={c}
              onFavoriteChange={(id, fav) => {
                if (!fav) setItems((prev) => prev.filter((item) => item.id !== id));
              }}
            />
          ))}
        </div>
      )}
    </main>
  );
}
