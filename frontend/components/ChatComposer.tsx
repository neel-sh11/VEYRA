"use client";

import { ArrowUp, Square } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useTheme } from "@/components/ThemeProvider";

interface ChatComposerProps {
  characterName: string;
  busy: boolean;
  maxLength?: number;
  onSend: (text: string) => void;
  onStop: () => void;
}

export default function ChatComposer({
  characterName,
  busy,
  maxLength = 6000,
  onSend,
  onStop,
}: ChatComposerProps) {
  const { prefs } = useTheme();
  const [text, setText] = useState("");
  const ref = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    if (!busy) ref.current?.focus();
  }, [busy]);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 180)}px`;
  }, [text]);

  function submit() {
    const v = text.trim();
    if (!v || busy) return;
    onSend(v);
    setText("");
  }

  return (
    <div className="border-t border-[var(--border)] bg-[var(--bg)]/95 px-3 py-3 sm:px-6 sm:py-4">
      <div className="mx-auto max-w-3xl rounded-2xl border border-[var(--border-strong)] bg-[var(--surface-elevated)] p-2 shadow-sm focus-within:border-[var(--accent)]">
        <textarea
          ref={ref}
          rows={1}
          maxLength={maxLength}
          disabled={busy}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (prefs.enterToSend && e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              submit();
            }
          }}
          aria-label="Message character"
          placeholder={`Message ${characterName}…`}
          className="max-h-44 min-h-10 w-full resize-none bg-transparent px-3 py-2 text-base leading-6 sm:text-sm outline-none placeholder:text-[var(--text-subtle)]"
        />
        <div className="flex items-center justify-between px-2 pt-1 text-[11px] text-[var(--text-subtle)]">
          <span>
            {prefs.enterToSend ? "Enter to send · Shift+Enter for new line" : "Click Send to submit"}
            {text.length > 0 ? ` · ${text.length}/${maxLength}` : ""}
          </span>
          {busy ? (
            <button
              type="button"
              onClick={onStop}
              className="btn-secondary inline-flex items-center gap-1.5 px-3 py-1.5 text-xs"
            >
              <Square className="h-3 w-3 fill-current" /> Stop
            </button>
          ) : (
            <button
              type="button"
              onClick={submit}
              disabled={!text.trim()}
              className="btn-primary inline-flex items-center gap-1.5 px-3.5 py-1.5 text-xs disabled:opacity-40"
            >
              Send <ArrowUp className="h-3.5 w-3.5" />
            </button>
          )}
        </div>
      </div>
      <p className="mx-auto mt-2 max-w-3xl px-2 text-center text-[11px] text-[var(--text-subtle)]">
        Characters are AI-generated fiction. Replies may be inaccurate; don&apos;t rely on them for professional advice.
      </p>
    </div>
  );
}
