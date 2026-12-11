import type { Character, CharacterInput, Conversation, Message, MessagePage, User } from "@/types";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

let csrfToken = "";

export function clearCsrfToken(): void {
  csrfToken = "";
}

async function ensureCsrf(force = false): Promise<string> {
  if (csrfToken && !force) return csrfToken;
  const res = await fetch(`${API_URL}/api/auth/csrf`, {
    credentials: "include",
    cache: "no-store",
  });
  if (!res.ok) throw new Error("Security handshake failed");
  const data = (await res.json()) as { token: string };
  csrfToken = data.token;
  return csrfToken;
}

function parseError(data: unknown, fallback = "Request failed"): string {
  if (!data || typeof data !== "object" || !("detail" in data)) return fallback;
  const detail = (data as { detail: unknown }).detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length > 0 && typeof detail[0] === "object" && detail[0] && "msg" in detail[0]) {
    return String((detail[0] as { msg: unknown }).msg);
  }
  return fallback;
}

async function request<T>(path: string, options: RequestInit = {}, retried = false): Promise<T> {
  const method = (options.method ?? "GET").toUpperCase();
  const mutating = method !== "GET" && method !== "HEAD" && method !== "OPTIONS";
  const csrf = mutating ? await ensureCsrf(retried) : "";

  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, {
      ...options,
      credentials: "include",
      headers: {
        "Content-Type": "application/json",
        ...(csrf ? { "X-CSRF-Token": csrf } : {}),
        ...(options.headers ?? {}),
      },
      cache: "no-store",
    });
  } catch {
    throw new Error("Can't reach the server right now. Check your connection and try again.");
  }

  if (res.status === 403 && mutating && !retried) {
    clearCsrfToken();
    return request<T>(path, options, true);
  }
  if (res.status === 204) return undefined as T;

  const data = await res.json().catch(() => null);
  if (!res.ok) throw new Error(parseError(data));
  return data as T;
}

export const getMe = () => request<User>("/api/auth/me");
export const updateProfile = (display_name: string) =>
  request<User>("/api/auth/me", { method: "PATCH", body: JSON.stringify({ display_name }) });
export const getAuthConfig = () => request<{ invite_required: boolean }>("/api/auth/config");
export const register = (body: {
  email: string;
  password: string;
  display_name: string;
  accept_terms: boolean;
  invite_code?: string;
}) =>
  request<User>("/api/auth/register", { method: "POST", body: JSON.stringify(body) });
export const login = (body: { email: string; password: string }) =>
  request<User>("/api/auth/login", { method: "POST", body: JSON.stringify(body) });
export const deleteAccount = async (password: string) => {
  await request<void>("/api/auth/me/delete", { method: "POST", body: JSON.stringify({ password }) });
  clearCsrfToken();
};
export const exportAccount = () => request<Record<string, unknown>>("/api/auth/me/export");
export const logout = async () => {
  await request<void>("/api/auth/logout", { method: "POST" });
  clearCsrfToken();
};
export const logoutAll = async () => {
  await request<void>("/api/auth/logout-all", { method: "POST" });
  clearCsrfToken();
};

export const getCharacters = (params?: {
  q?: string;
  category?: string;
  sort?: "recent" | "popular" | "trending";
  favorites_only?: boolean;
  limit?: number;
  offset?: number;
}) => {
  const p = new URLSearchParams();
  Object.entries(params ?? {}).forEach(([k, v]) => {
    if (v !== undefined && v !== "" && v !== false) p.set(k, String(v));
  });
  return request<Character[]>(`/api/characters${p.size ? `?${p}` : ""}`);
};

export const getMyCharacters = () => request<Character[]>("/api/characters/mine");
export const getCharacter = (id: number) => request<Character>(`/api/characters/${id}`);
export const createCharacter = (body: CharacterInput) =>
  request<Character>("/api/characters", { method: "POST", body: JSON.stringify(body) });
export const updateCharacter = (id: number, body: CharacterInput) =>
  request<Character>(`/api/characters/${id}`, { method: "PATCH", body: JSON.stringify(body) });
export const deleteCharacter = (id: number) =>
  request<void>(`/api/characters/${id}`, { method: "DELETE" });

export const favoriteCharacter = (id: number) =>
  request<{ is_favorited: boolean }>(`/api/characters/${id}/favorite`, { method: "POST" });
export const unfavoriteCharacter = (id: number) =>
  request<{ is_favorited: boolean }>(`/api/characters/${id}/favorite`, { method: "DELETE" });

export const getConversations = (params?: { characterId?: number; q?: string }) => {
  const p = new URLSearchParams();
  if (params?.characterId) p.set("character_id", String(params.characterId));
  if (params?.q) p.set("q", params.q);
  return request<Conversation[]>(`/api/conversations${p.size ? `?${p}` : ""}`);
};

export const createConversation = (characterId: number) =>
  request<Conversation>(`/api/conversations?character_id=${characterId}`, { method: "POST" });
export const getConversation = (id: number) => request<Conversation>(`/api/conversations/${id}`);
export const getConversationMessages = (id: number, beforeId?: number, limit = 50) => {
  const p = new URLSearchParams({ limit: String(limit) });
  if (beforeId) p.set("before_id", String(beforeId));
  return request<MessagePage>(`/api/conversations/${id}/messages?${p}`);
};
export const renameConversation = (id: number, title: string) =>
  request<Conversation>(`/api/conversations/${id}`, {
    method: "PATCH",
    body: JSON.stringify({ title }),
  });
export const archiveConversation = (id: number) =>
  request<Conversation>(`/api/conversations/${id}/archive`, { method: "POST" });
export const deleteConversation = (id: number) =>
  request<void>(`/api/conversations/${id}`, { method: "DELETE" });

export const editMessage = (conversationId: number, messageId: number, content: string) =>
  request<Message>(`/api/conversations/${conversationId}/messages/${messageId}`, {
    method: "PATCH",
    body: JSON.stringify({ content }),
  });

export const deleteMessage = (conversationId: number, messageId: number) =>
  request<void>(`/api/conversations/${conversationId}/messages/${messageId}`, { method: "DELETE" });

export const getAvailableModels = () =>
  request<{ default: string; models: string[] }>("/api/chat/models");

export interface StreamHandlers {
  onChunk: (chunk: string) => void;
  onConversationId: (id: number) => void;
  onUserMessageId?: (id: number) => void;
  onDone?: () => void;
  onError: (message: string) => void;
}

export async function streamChat(
  characterId: number,
  conversationId: number | null,
  message: string,
  handlers: StreamHandlers,
  signal: AbortSignal,
  requestId: string,
  retryMessageId?: number,
  model?: string
): Promise<void> {
  const body = JSON.stringify({
    character_id: characterId,
    conversation_id: conversationId,
    message,
    request_id: requestId,
    ...(retryMessageId && retryMessageId > 0 ? { retry_message_id: retryMessageId } : {}),
    ...(model ? { model } : {}),
  });
  const post = async (csrf: string) =>
    fetch(`${API_URL}/api/chat`, {
      method: "POST",
      credentials: "include",
      signal,
      headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
      body,
    });

  let res: Response;
  try {
    res = await post(await ensureCsrf());
    if (res.status === 403) {
      // The CSRF token may have been rotated or expired: fetch a fresh one and retry once.
      res = await post(await ensureCsrf(true));
    }
  } catch (err) {
    if ((err as Error).name === "AbortError") return;
    throw new Error("Network connection failed");
  }

  if (!res.ok) {
    const data = await res.json().catch(() => null);
    throw new Error(parseError(data, "Unable to generate a response"));
  }
  const headerId = res.headers.get("X-Conversation-Id");
  if (headerId) handlers.onConversationId(Number(headerId));
  if (!res.body) throw new Error("Streaming is not supported by this response");

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const events = buffer.split("\n\n");
      buffer = events.pop() ?? "";
      for (const raw of events) {
        const line = raw.split("\n").find((x) => x.startsWith("data: "));
        if (!line) continue;
        const event = JSON.parse(line.slice(6)) as {
          type: string;
          content?: string;
          conversation_id?: number;
          user_message_id?: number;
          message?: string;
        };
        if (event.type === "started") {
          if (event.conversation_id) handlers.onConversationId(Number(event.conversation_id));
          if (event.user_message_id && handlers.onUserMessageId) {
            handlers.onUserMessageId(Number(event.user_message_id));
          }
        } else if (event.type === "delta" && event.content) {
          handlers.onChunk(event.content);
        } else if (event.type === "error" && event.message) {
          handlers.onError(event.message);
        } else if (event.type === "done") {
          handlers.onDone?.();
        }
      }
    }
  } finally {
    reader.releaseLock();
  }
}
