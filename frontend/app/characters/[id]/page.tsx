"use client";

import { Heart, MessageSquare, Share2 } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import Avatar from "@/components/Avatar";
import { useAuth } from "@/components/AuthProvider";
import { useToast } from "@/components/ToastProvider";
import { favoriteCharacter, getCharacter, unfavoriteCharacter } from "@/lib/api";
import type { Character } from "@/types";

export default function CharacterProfilePage() {
  const params = useParams<{ id: string }>();
  const { user } = useAuth();
  const { notify } = useToast();
  const [character, setCharacter] = useState<Character | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    getCharacter(Number(params.id))
      .then(setCharacter)
      .catch((err: Error) => setError(err.message));
  }, [params.id]);

  async function toggleFavorite() {
    if (!character) return;
    if (!user) {
      notify("Sign in to favorite characters", "error");
      return;
    }
    try {
      const res = character.is_favorited
        ? await unfavoriteCharacter(character.id)
        : await favoriteCharacter(character.id);
      setCharacter({ ...character, is_favorited: res.is_favorited });
    } catch (err) {
      notify((err as Error).message, "error");
    }
  }

  async function shareProfile() {
    try {
      await navigator.clipboard.writeText(window.location.href);
      notify("Profile link copied to clipboard");
    } catch {
      notify("Could not copy link", "error");
    }
  }

  if (error) {
    return (
      <main className="mx-auto max-w-xl px-4 py-24 text-center">
        <p className="text-sm text-[var(--danger)]">{error}</p>
        <Link href="/" className="btn-secondary mt-4 inline-flex px-4 py-2 text-xs">
          Back to discovery
        </Link>
      </main>
    );
  }

  if (!character) {
    return (
      <main className="mx-auto max-w-4xl px-4 py-12 sm:px-8">
        <div className="h-64 animate-pulse rounded-2xl bg-[var(--surface)]" />
      </main>
    );
  }

  const isOwner = Boolean(user && character.owner_id === user.id);

  return (
    <main className="mx-auto max-w-4xl px-4 py-10 sm:px-8 sm:py-14">
      <div className="surface-card p-6 sm:p-8">
        <div className="flex flex-col gap-6 sm:flex-row sm:items-start">
          <Avatar name={character.name} src={character.avatar_url} size="xl" />
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              {character.category && (
                <span className="rounded-full bg-[var(--accent-soft)] px-3 py-0.5 text-xs font-medium text-[var(--accent)]">
                  {character.category}
                </span>
              )}
              <span className="rounded-full bg-[var(--surface-2)] px-2.5 py-0.5 text-xs capitalize text-[var(--text-muted)]">
                {character.visibility}
              </span>
              {character.conversation_count > 0 && (
                <span className="text-xs text-[var(--text-subtle)]">
                  · {character.conversation_count} conversations
                </span>
              )}
            </div>

            <h1 className="font-editorial mt-3 text-4xl sm:text-5xl">{character.name}</h1>
            <p className="mt-2.5 text-sm leading-6 text-[var(--text-muted)] sm:text-base">
              {character.short_description}
            </p>

            <div className="mt-6 flex flex-wrap items-center gap-2.5">
              <Link
                href={`/chat/${character.id}`}
                className="btn-primary inline-flex items-center gap-2 px-5 py-2.5 text-sm"
              >
                <MessageSquare className="h-4 w-4" /> Start chatting
              </Link>
              <button
                type="button"
                onClick={() => void toggleFavorite()}
                className="btn-secondary inline-flex items-center gap-1.5 px-4 py-2.5 text-xs"
              >
                <Heart
                  className={`h-4 w-4 ${character.is_favorited ? "fill-current text-[var(--accent)]" : ""}`}
                />
                {character.is_favorited ? "Favorited" : "Favorite"}
              </button>
              <button
                type="button"
                onClick={() => void shareProfile()}
                className="btn-secondary inline-flex items-center gap-1.5 px-4 py-2.5 text-xs"
              >
                <Share2 className="h-4 w-4" /> Share
              </button>
              {isOwner && (
                <Link
                  href={`/characters/${character.id}/edit`}
                  className="btn-secondary px-4 py-2.5 text-xs"
                >
                  Edit
                </Link>
              )}
            </div>
          </div>
        </div>

        <div className="mt-8 grid gap-6 border-t border-[var(--border)] pt-8 sm:grid-cols-2">
          <section>
            <h2 className="text-xs font-semibold uppercase tracking-wider text-[var(--text-subtle)]">
              Opening Greeting
            </h2>
            <p className="mt-2 rounded-xl bg-[var(--surface)] p-4 text-sm italic leading-6 text-[var(--text-muted)]">
              &ldquo;{character.greeting}&rdquo;
            </p>
          </section>
          <section>
            <h2 className="text-xs font-semibold uppercase tracking-wider text-[var(--text-subtle)]">
              Speaking Style
            </h2>
            <p className="mt-2 whitespace-pre-wrap text-sm leading-6 text-[var(--text-muted)]">
              {character.speaking_style}
            </p>
          </section>
          <section>
            <h2 className="text-xs font-semibold uppercase tracking-wider text-[var(--text-subtle)]">
              Personality
            </h2>
            <p className="mt-2 whitespace-pre-wrap text-sm leading-6 text-[var(--text-muted)]">
              {character.personality}
            </p>
          </section>
          <section>
            <h2 className="text-xs font-semibold uppercase tracking-wider text-[var(--text-subtle)]">
              Background
            </h2>
            <p className="mt-2 whitespace-pre-wrap text-sm leading-6 text-[var(--text-muted)]">
              {character.long_description || character.background}
            </p>
          </section>
        </div>
      </div>
    </main>
  );
}
