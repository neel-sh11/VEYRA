"use client";

import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import CharacterForm from "@/components/CharacterForm";
import { useToast } from "@/components/ToastProvider";
import { deleteCharacter, getCharacter, updateCharacter } from "@/lib/api";
import type { CharacterInput } from "@/types";

export default function EditCharacterPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const { notify } = useToast();
  const [initial, setInitial] = useState<CharacterInput | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    getCharacter(Number(params.id))
      .then((c) => {
        setInitial({
          name: c.name,
          avatar_url: c.avatar_url,
          short_description: c.short_description,
          long_description: c.long_description,
          personality: c.personality,
          background: c.background,
          speaking_style: c.speaking_style,
          greeting: c.greeting,
          example_dialogue: c.example_dialogue ?? "",
          system_instructions: c.system_instructions ?? "",
          category: c.category ?? "",
          tags: c.tags,
          visibility: c.visibility,
        });
      })
      .catch((err: Error) => setError(err.message));
  }, [params.id]);

  if (error) {
    return <main className="p-12 text-center text-sm text-[var(--danger)]">{error}</main>;
  }
  if (!initial) {
    return <main className="p-12 text-center text-sm text-[var(--text-subtle)]">Loading…</main>;
  }

  return (
    <main className="mx-auto max-w-5xl px-4 py-10 sm:px-8">
      <p className="text-xs font-medium uppercase tracking-widest text-[var(--accent)]">
        Creator Studio
      </p>
      <h1 className="font-editorial mt-1 text-4xl">Edit {initial.name}</h1>

      <CharacterForm
        initial={initial}
        mode="edit"
        onSubmit={async (data) => {
          await updateCharacter(Number(params.id), data);
          notify("Changes saved");
          router.push(`/characters/${params.id}`);
        }}
        onDelete={async () => {
          await deleteCharacter(Number(params.id));
          notify("Character deleted");
          router.push("/studio");
        }}
      />
    </main>
  );
}
