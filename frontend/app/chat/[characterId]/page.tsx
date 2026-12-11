"use client";

import {
  BookOpen,
  Check,
  Copy,
  Download,
  Edit3,
  Plus,
  RefreshCw,
  Trash2,
  X,
} from "lucide-react";
import Link from "next/link";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import Avatar from "@/components/Avatar";
import ChatComposer from "@/components/ChatComposer";
import ConfirmDialog from "@/components/ConfirmDialog";
import MarkdownContent from "@/components/MarkdownContent";
import { useTheme } from "@/components/ThemeProvider";
import { useToast } from "@/components/ToastProvider";
import {
  createConversation,
  deleteMessage,
  editMessage,
  getAvailableModels,
  getCharacter,
  getConversation,
  getConversationMessages,
  renameConversation,
  streamChat,
} from "@/lib/api";
import type { Character, Message } from "@/types";

interface RetryState {
  text: string;
  requestId: string;
  serverMessageId?: number;
}

export default function ChatPage() {
  const params = useParams<{ characterId: string }>();
  const searchParams = useSearchParams();
  const router = useRouter();
  const { prefs } = useTheme();
  const { notify } = useToast();
  const characterId = Number(params.characterId);

  const [character, setCharacter] = useState<Character | null>(null);
  const [title, setTitle] = useState("New conversation");
  const [editingTitle, setEditingTitle] = useState(false);
  const [summary, setSummary] = useState<string | null>(null);
  const [showMemory, setShowMemory] = useState(false);
  const [messages, setMessages] = useState<Message[]>([]);
  const [hasMore, setHasMore] = useState(false);
  const [loadingOlder, setLoadingOlder] = useState(false);
  const [conversationId, setConversationId] = useState<number | null>(() => {
    const raw = searchParams.get("conversation");
    const parsed = raw ? Number(raw) : NaN;
    return Number.isInteger(parsed) && parsed > 0 ? parsed : null;
  });

  const [models, setModels] = useState<string[]>([]);
  const [selectedModel, setSelectedModel] = useState<string>("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [retryState, setRetryState] = useState<RetryState | null>(null);
  const [editingMsgId, setEditingMsgId] = useState<number | null>(null);
  const [editingText, setEditingText] = useState("");
  const [pendingDeleteMsg, setPendingDeleteMsg] = useState<Message | null>(null);

  const abortRef = useRef<AbortController | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    setError("");
    getCharacter(characterId)
      .then(setCharacter)
      .catch((err: Error) => setError(err.message));

    getAvailableModels()
      .then((res) => {
        setModels(res.models);
        setSelectedModel(res.default);
      })
      .catch(() => {});
  }, [characterId]);

  const loadConversation = useCallback(
    async (cid: number) => {
      const conv = await getConversation(cid);
      if (conv.character_id !== characterId) {
        throw new Error("This conversation belongs to another character.");
      }
      setTitle(conv.title);
      setSummary(conv.summary ?? null);
      setMessages(conv.messages ?? []);
      setHasMore(Boolean(conv.has_more_messages));
      setConversationId(cid);
    },
    [characterId]
  );

  useEffect(() => {
    const raw = searchParams.get("conversation");
    if (raw) {
      const cid = Number(raw);
      if (Number.isInteger(cid) && cid > 0) {
        loadConversation(cid).catch((err: Error) => setError(err.message));
      }
    } else {
      setConversationId(null);
      setTitle("New conversation");
      setSummary(null);
      setMessages([]);
      setHasMore(false);
    }
  }, [searchParams, loadConversation]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: busy ? "auto" : "smooth" });
  }, [messages, busy]);

  async function handleSend(text: string, retry?: RetryState) {
    setError("");
    setRetryState(null);
    setBusy(true);

    const controller = new AbortController();
    abortRef.current = controller;
    const requestId = retry?.requestId ?? crypto.randomUUID();
    const retryMessageId = retry?.serverMessageId;

    let serverUserMessageId = retryMessageId;
    let serverConversationId = conversationId;

    const optimisticUser: Message = {
      id: -Date.now(),
      role: "user",
      content: text,
      model: null,
      status: "completed",
      created_at: new Date().toISOString(),
    };
    const tempAssistantId = -Date.now() - 1;
    const optimisticAssistant: Message = {
      id: tempAssistantId,
      role: "assistant",
      content: "",
      model: selectedModel || null,
      status: "streaming",
      created_at: new Date().toISOString(),
    };

    setMessages((prev) => [...prev, ...(retry ? [] : [optimisticUser]), optimisticAssistant]);

    let accumulated = "";
    try {
      await streamChat(
        characterId,
        conversationId,
        text,
        {
          onUserMessageId: (mid) => {
            serverUserMessageId = mid;
          },
          onChunk: (chunk) => {
            accumulated += chunk;
            setMessages((prev) =>
              prev.map((m) => (m.id === tempAssistantId ? { ...m, content: accumulated } : m))
            );
          },
          onConversationId: (cid) => {
            serverConversationId = cid;
            if (conversationId === null) {
              setConversationId(cid);
              window.history.replaceState(null, "", `/chat/${characterId}?conversation=${cid}`);
            }
          },
          onError: (msg) => setError(msg),
        },
        controller.signal,
        requestId,
        retryMessageId,
        selectedModel || undefined
      );

      if (controller.signal.aborted) {
        setMessages((prev) => prev.filter((m) => m.id !== tempAssistantId));
        setRetryState({ text, requestId, serverMessageId: serverUserMessageId });
        return;
      }
      if (!accumulated) {
        setMessages((prev) => prev.filter((m) => m.id !== tempAssistantId));
        setError("The character returned an empty response.");
        setRetryState({ text, requestId, serverMessageId: serverUserMessageId });
      } else if (serverConversationId) {
        await loadConversation(serverConversationId).catch(() => {});
      }
    } catch (err) {
      if ((err as Error).name !== "AbortError") {
        setError((err as Error).message);
        setRetryState({ text, requestId, serverMessageId: serverUserMessageId });
      }
      setMessages((prev) => prev.filter((m) => m.id !== tempAssistantId));
    } finally {
      setBusy(false);
      abortRef.current = null;
    }
  }

  async function handleRegenerate(assistantIndex: number) {
    if (busy) return;
    const prevUser = [...messages.slice(0, assistantIndex)].reverse().find((m) => m.role === "user");
    if (!prevUser) return;
    await handleSend(prevUser.content, {
      text: prevUser.content,
      requestId: crypto.randomUUID(),
      serverMessageId: prevUser.id > 0 ? prevUser.id : undefined,
    });
  }

  async function handleSaveEdit(msg: Message) {
    if (!conversationId || !editingText.trim()) return;
    try {
      const updated = await editMessage(conversationId, msg.id, editingText.trim());
      setMessages((prev) => prev.map((m) => (m.id === msg.id ? updated : m)));
      setEditingMsgId(null);
      notify("Message updated");
    } catch (err) {
      notify((err as Error).message, "error");
    }
  }

  async function handleConfirmDeleteMsg() {
    if (!conversationId || !pendingDeleteMsg) return;
    try {
      await deleteMessage(conversationId, pendingDeleteMsg.id);
      setMessages((prev) => prev.filter((m) => m.id !== pendingDeleteMsg.id));
      notify("Message deleted");
    } catch (err) {
      notify((err as Error).message, "error");
    } finally {
      setPendingDeleteMsg(null);
    }
  }

  async function handleNewChat() {
    try {
      const created = await createConversation(characterId);
      router.push(`/chat/${characterId}?conversation=${created.id}`);
    } catch (err) {
      notify((err as Error).message, "error");
    }
  }

  async function handleRenameTitle(nextTitle: string) {
    setEditingTitle(false);
    const trimmed = nextTitle.trim();
    if (!conversationId || !trimmed || trimmed === title) return;
    try {
      const updated = await renameConversation(conversationId, trimmed);
      setTitle(updated.title);
      notify("Conversation renamed");
    } catch (err) {
      notify((err as Error).message, "error");
    }
  }

  function exportConversation(format: "md" | "json") {
    if (!character) return;
    const content =
      format === "json"
        ? JSON.stringify({ character: character.name, title, summary, messages }, null, 2)
        : [
            `# ${title} — ${character.name}`,
            summary ? `
> **Memory Summary:** ${summary}
` : "",
            ...messages.map(
              (m) => `### ${m.role === "user" ? "You" : character.name}

${m.content}
`
            ),
          ].join("\n");
    const blob = new Blob([content], {
      type: format === "json" ? "application/json" : "text/markdown",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${character.name.toLowerCase()}-chat.${format}`;
    a.click();
    URL.revokeObjectURL(url);
    notify(`Exported as ${format.toUpperCase()}`);
  }

  if (error && !character) {
    return <main className="p-16 text-center text-sm text-[var(--danger)]">{error}</main>;
  }
  if (!character) {
    return <main className="p-16 text-center text-sm text-[var(--text-subtle)]">Loading…</main>;
  }

  const lastAssistantIdx = messages.reduce((acc, m, i) => (m.role === "assistant" ? i : acc), -1);
  const spacingClass = prefs.density === "compact" ? "space-y-3" : "space-y-5";

  return (
    <div className="flex h-[calc(100dvh-56px)] flex-col md:h-dvh">
      {/* Chat Header */}
      <header className="flex h-15 shrink-0 items-center justify-between gap-3 border-b border-[var(--border)] bg-[var(--bg)] px-4 sm:px-6">
        <div className="flex min-w-0 items-center gap-3">
          <Link href={`/characters/${character.id}`}>
            <Avatar name={character.name} src={character.avatar_url} size="sm" />
          </Link>
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <Link href={`/characters/${character.id}`} className="truncate font-semibold hover:text-[var(--accent)]">
                {character.name}
              </Link>
              {conversationId &&
                (editingTitle ? (
                  <input
                    autoFocus
                    defaultValue={title}
                    onBlur={(e) => void handleRenameTitle(e.currentTarget.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") void handleRenameTitle(e.currentTarget.value);
                      if (e.key === "Escape") setEditingTitle(false);
                    }}
                    className="rounded border border-[var(--accent)] bg-[var(--surface)] px-2 py-0.5 text-xs outline-none"
                  />
                ) : (
                  <button
                    type="button"
                    onClick={() => setEditingTitle(true)}
                    className="hidden truncate text-xs text-[var(--text-subtle)] hover:text-[var(--text)] sm:inline"
                  >
                    · {title}
                  </button>
                ))}
            </div>
            <p className="truncate text-xs text-[var(--text-subtle)]">
              {character.short_description}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-1.5">
          {models.length > 1 && (
            <select
              aria-label="Select AI model"
              value={selectedModel}
              onChange={(e) => setSelectedModel(e.target.value)}
              className="hidden rounded-lg border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1.5 text-xs text-[var(--text-muted)] outline-none sm:block"
            >
              {models.map((m) => (
                <option key={m} value={m}>
                  {m}
                </option>
              ))}
            </select>
          )}
          <button
            type="button"
            onClick={() => setShowMemory((v) => !v)}
            title="Conversation memory"
            className={`btn-secondary inline-flex items-center gap-1.5 px-2.5 py-1.5 text-xs ${
              showMemory ? "border-[var(--accent)] text-[var(--accent)]" : ""
            }`}
          >
            <BookOpen className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">Memory</span>
          </button>
          <button
            type="button"
            onClick={() => exportConversation("md")}
            title="Export Markdown"
            className="btn-secondary inline-flex items-center gap-1.5 px-2.5 py-1.5 text-xs"
          >
            <Download className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            onClick={() => void handleNewChat()}
            title="New conversation"
            className="btn-secondary inline-flex items-center gap-1 px-2.5 py-1.5 text-xs"
          >
            <Plus className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">New</span>
          </button>
        </div>
      </header>

      {/* Optional Memory Summary Drawer */}
      {showMemory && (
        <div className="border-b border-[var(--border)] bg-[var(--surface)] px-4 py-3 text-xs sm:px-6">
          <div className="mx-auto flex max-w-3xl items-start justify-between gap-4">
            <div>
              <p className="font-semibold text-[var(--text)]">Character Long-Term Memory</p>
              <p className="mt-1 leading-5 text-[var(--text-muted)]">
                {summary || "No summary generated yet. Memory summarizes automatically as your conversation grows."}
              </p>
            </div>
            <button
              type="button"
              onClick={() => setShowMemory(false)}
              className="rounded p-1 text-[var(--text-subtle)] hover:text-[var(--text)]"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>
      )}

      {/* Messages */}
      <div className="scrollbar flex-1 overflow-y-auto px-4 py-6 sm:px-6">
        <div className={`mx-auto max-w-3xl ${spacingClass}`}>
          {hasMore && (
            <div className="text-center">
              <button
                type="button"
                disabled={loadingOlder}
                onClick={async () => {
                  if (!conversationId || messages.length === 0) return;
                  setLoadingOlder(true);
                  try {
                    const page = await getConversationMessages(conversationId, messages[0].id, 50);
                    setMessages((prev) => [...page.messages, ...prev]);
                    setHasMore(page.has_more);
                  } finally {
                    setLoadingOlder(false);
                  }
                }}
                className="btn-secondary px-4 py-1.5 text-xs"
              >
                {loadingOlder ? "Loading…" : "Load older messages"}
              </button>
            </div>
          )}

          {messages.length === 0 && (
            <div className="py-10 text-center">
              <div className="flex justify-center">
                <Avatar name={character.name} src={character.avatar_url} size="lg" />
              </div>
              <h2 className="font-editorial mt-3 text-2xl">{character.name}</h2>
              <p className="mx-auto mt-2 max-w-md text-sm leading-6 text-[var(--text-muted)]">
                {character.greeting}
              </p>
            </div>
          )}

          {messages.map((m, idx) => {
            const isUser = m.role === "user";
            const isStreaming = busy && !isUser && m.id < 0;
            const isEditing = editingMsgId === m.id;

            return (
              <div
                key={m.id}
                className={`group flex gap-3 ${isUser ? "justify-end" : "justify-start"}`}
              >
                {!isUser && <Avatar name={character.name} src={character.avatar_url} size="xs" />}
                <div className={`max-w-[88%] sm:max-w-[78%] ${isUser ? "items-end" : "items-start"} flex flex-col`}>
                  <div
                    className={`rounded-2xl px-4 py-3 text-sm leading-6 ${
                      isUser
                        ? "rounded-br-sm bg-[var(--accent)] text-[var(--accent-fg)]"
                        : "rounded-bl-sm border border-[var(--border)] bg-[var(--surface-elevated)] text-[var(--text)]"
                    }`}
                  >
                    {isEditing ? (
                      <div className="space-y-2">
                        <textarea
                          value={editingText}
                          onChange={(e) => setEditingText(e.target.value)}
                          className="w-full min-w-[220px] rounded-lg bg-[var(--bg)] p-2 text-sm text-[var(--text)] outline-none"
                          rows={3}
                        />
                        <div className="flex justify-end gap-1.5">
                          <button
                            type="button"
                            onClick={() => setEditingMsgId(null)}
                            className="rounded-lg bg-black/20 px-2.5 py-1 text-xs"
                          >
                            Cancel
                          </button>
                          <button
                            type="button"
                            onClick={() => void handleSaveEdit(m)}
                            className="inline-flex items-center gap-1 rounded-lg bg-white px-2.5 py-1 text-xs font-medium text-black"
                          >
                            <Check className="h-3 w-3" /> Save
                          </button>
                        </div>
                      </div>
                    ) : isStreaming && !m.content ? (
                      <span className="inline-flex gap-1 animate-pulse">···</span>
                    ) : isUser ? (
                      <p className="whitespace-pre-wrap">{m.content}</p>
                    ) : (
                      <MarkdownContent content={m.content} />
                    )}
                  </div>

                  {/* Message metadata & actions */}
                  {!isStreaming && m.id > 0 && (
                    <div className="mt-1 flex items-center gap-2 px-1 text-[11px] text-[var(--text-subtle)] opacity-100 transition-opacity md:opacity-0 md:group-hover:opacity-100 focus-within:opacity-100">
                      {prefs.showTimestamps && (
                        <span>
                          {new Date(m.created_at).toLocaleTimeString([], {
                            hour: "2-digit",
                            minute: "2-digit",
                          })}
                        </span>
                      )}
                      <button
                        type="button"
                        onClick={async () => {
                          await navigator.clipboard.writeText(m.content).catch(() => {});
                          notify("Copied message");
                        }}
                        className="inline-flex items-center gap-1 hover:text-[var(--text)]"
                      >
                        <Copy className="h-3 w-3" /> Copy
                      </button>
                      {isUser ? (
                        <button
                          type="button"
                          onClick={() => {
                            setEditingMsgId(m.id);
                            setEditingText(m.content);
                          }}
                          className="inline-flex items-center gap-1 hover:text-[var(--text)]"
                        >
                          <Edit3 className="h-3 w-3" /> Edit
                        </button>
                      ) : idx === lastAssistantIdx ? (
                        <button
                          type="button"
                          onClick={() => void handleRegenerate(idx)}
                          className="inline-flex items-center gap-1 hover:text-[var(--text)]"
                        >
                          <RefreshCw className="h-3 w-3" /> Regenerate
                        </button>
                      ) : null}
                      <button
                        type="button"
                        onClick={() => setPendingDeleteMsg(m)}
                        className="inline-flex items-center gap-1 hover:text-[var(--danger)]"
                      >
                        <Trash2 className="h-3 w-3" /> Delete
                      </button>
                    </div>
                  )}
                </div>
              </div>
            );
          })}

          {error && (
            <div className="mx-auto max-w-xl rounded-xl border border-[var(--danger)] bg-[var(--danger-soft)] p-4 text-xs text-[var(--danger)]">
              <p>{error}</p>
              {retryState && !busy && (
                <button
                  type="button"
                  onClick={() => void handleSend(retryState.text, retryState)}
                  className="mt-2.5 rounded-lg border border-[var(--danger)] px-3 py-1 font-medium"
                >
                  Retry generation
                </button>
              )}
            </div>
          )}
          <div ref={bottomRef} />
        </div>
      </div>

      <ChatComposer
        characterName={character.name}
        busy={busy}
        onSend={(t) => void handleSend(t)}
        onStop={() => {
          abortRef.current?.abort();
          setBusy(false);
          abortRef.current = null;
        }}
      />

      <ConfirmDialog
        open={Boolean(pendingDeleteMsg)}
        title="Delete message"
        description="Remove this message from the conversation permanently?"
        confirmLabel="Delete"
        danger
        onConfirm={() => void handleConfirmDeleteMsg()}
        onCancel={() => setPendingDeleteMsg(null)}
      />
    </div>
  );
}
