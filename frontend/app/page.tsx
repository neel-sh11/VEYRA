"use client";

import { ArrowRight, Search, Sparkles } from "lucide-react";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import Avatar from "@/components/Avatar";
import { useAuth } from "@/components/AuthProvider";
import CharacterCard from "@/components/CharacterCard";
import { getCharacters, getConversations } from "@/lib/api";
import { SITE_NAME } from "@/lib/site";
import type { Character, Conversation } from "@/types";

export default function HomePage() {
  const { user } = useAuth();
  const [characters, setCharacters] = useState<Character[]>([]);
  const [recentConvs, setRecentConvs] = useState<Conversation[]>([]);
  const [query, setQuery] = useState("");
  const [debouncedQ, setDebouncedQ] = useState("");
  const [category, setCategory] = useState("");
  const [sort, setSort] = useState<"popular" | "trending" | "recent">("popular");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    const t = setTimeout(() => setDebouncedQ(query), 250);
    return () => clearTimeout(t);
  }, [query]);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    getCharacters({ q: debouncedQ, category, sort, limit: 50 })
      .then((data) => {
        if (active) setCharacters(data);
      })
      .catch((err: Error) => {
        if (active) setError(err.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [debouncedQ, category, sort]);

  useEffect(() => {
    if (!user) {
      setRecentConvs([]);
      return;
    }
    getConversations()
      .then((rows) => setRecentConvs(rows.slice(0, 3)))
      .catch(() => setRecentConvs([]));
  }, [user]);

  const categories = useMemo(
    () => Array.from(new Set(characters.map((c) => c.category).filter(Boolean) as string[])).sort(),
    [characters]
  );

  const featured = characters[0] ?? null;

  return (
    <main className="mx-auto max-w-6xl px-4 py-8 sm:px-8 sm:py-12">
      {/* Welcome & Search Hero */}
      <section className="grid gap-8 lg:grid-cols-[1.25fr_0.95fr] lg:items-center">
        <div>
          <p className="text-xs font-medium uppercase tracking-widest text-[var(--accent)]">
            {user ? `Welcome back, ${user.display_name}` : `${SITE_NAME} AI Platform`}
          </p>
          <h1 className="font-editorial mt-2 text-4xl leading-tight tracking-tight sm:text-5xl">
            Conversations with characters that remember.
          </h1>
          <p className="mt-3 max-w-xl text-sm leading-6 text-[var(--text-muted)] sm:text-base">
            Explore thoughtfully crafted personalities, continue ongoing stories, or design your own
            character in Creator Studio.
          </p>

          <div className="mt-6 flex flex-col gap-2.5 sm:flex-row">
            <div className="relative flex-1">
              <Search className="pointer-events-none absolute left-3.5 top-3.5 h-4 w-4 text-[var(--text-subtle)]" />
              <input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                aria-label="Search characters"
                placeholder="Search characters, traits, or tags…"
                className="input-field pl-10"
              />
            </div>
            <select
              aria-label="Sort characters"
              value={sort}
              onChange={(e) => setSort(e.target.value as "popular" | "trending" | "recent")}
              className="input-field sm:w-40"
            >
              <option value="popular">Popular</option>
              <option value="trending">Trending</option>
              <option value="recent">Recently added</option>
            </select>
          </div>
        </div>

        {/* Featured Character Spotlight */}
        {featured && !loading && (
          <div className="surface-card p-6">
            <div className="flex items-center justify-between text-xs text-[var(--text-subtle)]">
              <span className="inline-flex items-center gap-1 font-medium text-[var(--accent)]">
                <Sparkles className="h-3.5 w-3.5" /> Featured Character
              </span>
              {featured.category && <span>{featured.category}</span>}
            </div>
            <div className="mt-4 flex items-start gap-4">
              <Avatar name={featured.name} src={featured.avatar_url} size="lg" />
              <div className="min-w-0">
                <h2 className="font-editorial text-2xl">{featured.name}</h2>
                <p className="mt-1 line-clamp-2 text-sm text-[var(--text-muted)]">
                  {featured.short_description}
                </p>
              </div>
            </div>
            <p className="mt-4 rounded-xl bg-[var(--surface)] p-3 text-xs italic leading-5 text-[var(--text-muted)]">
              &ldquo;{featured.greeting}&rdquo;
            </p>
            <div className="mt-4 flex items-center justify-between">
              <Link
                href={`/characters/${featured.id}`}
                className="text-xs font-medium text-[var(--text-muted)] hover:text-[var(--text)]"
              >
                View profile
              </Link>
              <Link
                href={`/chat/${featured.id}`}
                className="btn-primary inline-flex items-center gap-1.5 px-4 py-2 text-xs"
              >
                Start chatting <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </div>
          </div>
        )}
      </section>

      {/* Continue Conversations */}
      {user && recentConvs.length > 0 && (
        <section className="mt-10">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="font-editorial text-2xl">Continue conversations</h2>
          </div>
          <div className="grid gap-3 sm:grid-cols-3">
            {recentConvs.map((conv) => (
              <Link
                key={conv.id}
                href={`/chat/${conv.character_id}?conversation=${conv.id}`}
                className="surface-card surface-card-hover flex items-center gap-3 p-4"
              >
                <Avatar
                  name={conv.character_name || "C"}
                  src={conv.character_avatar_url}
                  size="sm"
                />
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium">{conv.title}</p>
                  <p className="truncate text-xs text-[var(--text-subtle)]">
                    {conv.character_name || "Conversation"}
                  </p>
                </div>
              </Link>
            ))}
          </div>
        </section>
      )}

      {/* Discovery Categories (backed strictly by actual character data) */}
      {categories.length > 0 && (
        <section className="mt-10 flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setCategory("")}
            className={`rounded-full px-3.5 py-1.5 text-xs font-medium transition ${
              category === ""
                ? "bg-[var(--accent)] text-[var(--accent-fg)]"
                : "border border-[var(--border)] bg-[var(--surface)] text-[var(--text-muted)] hover:text-[var(--text)]"
            }`}
          >
            All categories
          </button>
          {categories.map((cat) => (
            <button
              key={cat}
              type="button"
              onClick={() => setCategory(cat)}
              className={`rounded-full px-3.5 py-1.5 text-xs font-medium transition ${
                category === cat
                  ? "bg-[var(--accent)] text-[var(--accent-fg)]"
                  : "border border-[var(--border)] bg-[var(--surface)] text-[var(--text-muted)] hover:text-[var(--text)]"
              }`}
            >
              {cat}
            </button>
          ))}
        </section>
      )}

      {/* Character Grid */}
      <section className="mt-8">
        <div className="mb-4 flex items-end justify-between">
          <h2 className="font-editorial text-2xl">Discover Characters</h2>
          <span className="text-xs text-[var(--text-subtle)]">
            {loading ? "Loading…" : `${characters.length} available`}
          </span>
        </div>

        {error ? (
          <div className="rounded-2xl border border-[var(--danger)] bg-[var(--danger-soft)] p-5 text-sm text-[var(--danger)]">
            {error}
          </div>
        ) : loading ? (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {Array.from({ length: 6 }).map((_, idx) => (
              <div
                key={idx}
                className="h-52 animate-pulse rounded-2xl border border-[var(--border)] bg-[var(--surface)]"
              />
            ))}
          </div>
        ) : characters.length > 0 ? (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {characters.map((c) => (
              <CharacterCard key={c.id} character={c} />
            ))}
          </div>
        ) : (
          <div className="surface-card p-12 text-center">
            <p className="font-medium">No characters match your filter.</p>
            <p className="mt-1.5 text-sm text-[var(--text-muted)]">
              Try clearing your search or create a custom character.
            </p>
            <Link href="/create" className="btn-primary mt-5 inline-flex px-4 py-2 text-xs">
              Create character
            </Link>
          </div>
        )}
      </section>
    </main>
  );
}
