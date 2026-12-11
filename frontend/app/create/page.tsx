"use client";

import { useRouter } from "next/navigation";
import CharacterForm from "@/components/CharacterForm";
import { useToast } from "@/components/ToastProvider";
import { createCharacter } from "@/lib/api";
import type { CharacterInput } from "@/types";

const EMPTY: CharacterInput = {
  name: "",
  avatar_url: null,
  short_description: "",
  long_description: "",
  personality: "",
  background: "",
  speaking_style: "",
  greeting: "",
  example_dialogue: "",
  system_instructions: "",
  category: "",
  tags: "",
  visibility: "private",
};

export default function CreatePage() {
  const router = useRouter();
  const { notify } = useToast();

  return (
    <main className="mx-auto max-w-5xl px-4 py-10 sm:px-8">
      <p className="text-xs font-medium uppercase tracking-widest text-[var(--accent)]">
        Creator Studio
      </p>
      <h1 className="font-editorial mt-1 text-4xl">Create a character</h1>
      <p className="mt-2 max-w-2xl text-sm text-[var(--text-muted)]">
        Craft a distinct personality, speaking style, and opening greeting.
      </p>

      <CharacterForm
        initial={EMPTY}
        mode="create"
        onSubmit={async (data) => {
          try {
            const created = await createCharacter(data);
            notify("Character created");
            router.push(`/characters/${created.id}`);
          } catch (err) {
            const msg = (err as Error).message;
            if (msg.toLowerCase().includes("authentication")) {
              router.push("/login");
            }
            throw err;
          }
        }}
      />
    </main>
  );
}
