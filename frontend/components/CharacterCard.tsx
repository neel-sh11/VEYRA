"use client";

import { Heart, MessageCircle } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import Avatar from "@/components/Avatar";
import { useAuth } from "@/components/AuthProvider";
import { useToast } from "@/components/ToastProvider";
import { favoriteCharacter, unfavoriteCharacter } from "@/lib/api";
import type { Character } from "@/types";

interface CharacterCardProps {
  character: Character;
  onFavoriteChange?: (id: number, favorited: boolean) => void;
}

export default function CharacterCard({ character, onFavoriteChange }: CharacterCardProps) {
  const { user } = useAuth();
  const { notify } = useToast();
  const [favorited, setFavorited] = useState(character.is_favorited);
  const [busy, setBusy] = useState(false);

  async function toggleFavorite(e: React.MouseEvent) {
    e.preventDefault();
    e.stopPropagation();
    if (!user) {
      notify("Sign in to favorite characters", "error");
      return;
    }
    if (busy) return;
    setBusy(true);
    try {
      const res = favorited
        ? await unfavoriteCharacter(character.id)
        : await favoriteCharacter(character.id);
      setFavorited(res.is_favorited);
      onFavoriteChange?.(character.id, res.is_favorited);
    } catch (err) {
      notify((err as Error).message, "error");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="surface-card surface-card-hover flex flex-col justify-between p-5">
      <div>
        <div className="flex items-start justify-between gap-3">
          <Link href={`/characters/${character.id}`} className="flex min-w-0 items-start gap-3.5">
            <Avatar name={character.name} src={character.avatar_url} size="lg" />
            <div className="min-w-0">
              <h3 className="truncate font-semibold text-[var(--text)] hover:text-[var(--accent)]">
                {character.name}
              </h3>
              {character.category && (
                <span className="mt-1 inline-block rounded-md bg-[var(--surface-2)] px-2 py-0.5 text-[11px] text-[var(--text-muted)]">
                  {character.category}
                </span>
              )}
            </div>
          </Link>
          <button
            type="button"
            disabled={busy}
            onClick={(e) => void toggleFavorite(e)}
            aria-label={favorited ? "Remove from favorites" : "Add to favorites"}
            className={`rounded-lg p-2 transition ${
              favorited
                ? "text-[var(--accent)] bg-[var(--accent-soft)]"
                : "text-[var(--text-subtle)] hover:bg-[var(--surface-2)] hover:text-[var(--text)]"
            }`}
          >
            <Heart className={`h-4 w-4 ${favorited ? "fill-current" : ""}`} />
          </button>
        </div>

        <p className="mt-3.5 line-clamp-2 text-sm leading-6 text-[var(--text-muted)]">
          {character.short_description}
        </p>

        {character.tags && (
          <div className="mt-3 flex flex-wrap gap-1.5">
            {character.tags
              .split(",")
              .map((t) => t.trim())
              .filter(Boolean)
              .slice(0, 3)
              .map((tag) => (
                <span
                  key={tag}
                  className="rounded-md border border-[var(--border)] px-2 py-0.5 text-[11px] text-[var(--text-subtle)]"
                >
                  {tag}
                </span>
              ))}
          </div>
        )}
      </div>

      <div className="mt-5 flex items-center justify-between border-t border-[var(--border)] pt-3.5 text-xs">
        <span className="inline-flex items-center gap-1.5 text-[var(--text-subtle)]">
          <MessageCircle className="h-3.5 w-3.5" />
          {character.conversation_count > 0
            ? `${character.conversation_count} ${character.conversation_count === 1 ? "chat" : "chats"}`
            : "New character"}
        </span>
        <div className="flex items-center gap-2">
          <Link
            href={`/characters/${character.id}`}
            className="text-[var(--text-muted)] hover:text-[var(--text)]"
          >
            Profile
          </Link>
          <Link href={`/chat/${character.id}`} className="btn-primary px-3 py-1.5 text-xs">
            Chat
          </Link>
        </div>
      </div>
    </div>
  );
}
