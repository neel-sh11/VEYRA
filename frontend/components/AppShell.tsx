"use client";

import {
  Compass,
  Heart,
  LogIn,
  LogOut,
  Menu,
  MessageSquarePlus,
  Moon,
  PanelLeftClose,
  PanelLeftOpen,
  Search,
  Settings,
  Sparkles,
  Sun,
  Trash2,
  X,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { useAuth } from "@/components/AuthProvider";
import ConfirmDialog from "@/components/ConfirmDialog";
import { useTheme } from "@/components/ThemeProvider";
import { useToast } from "@/components/ToastProvider";
import { deleteConversation, getConversations } from "@/lib/api";
import { SITE_NAME } from "@/lib/site";
import type { Conversation } from "@/types";

export default function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { user, signOut } = useAuth();
  const { resolvedTheme, setTheme } = useTheme();
  const { notify } = useToast();

  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [convSearch, setConvSearch] = useState("");
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [pendingDelete, setPendingDelete] = useState<Conversation | null>(null);

  const isAuthRoute = pathname === "/login" || pathname === "/register";

  const loadConversations = useCallback(async () => {
    if (!user) {
      setConversations([]);
      return;
    }
    try {
      setConversations(await getConversations({ q: convSearch.trim() || undefined }));
    } catch {
      // ignore sidebar refresh errors
    }
  }, [user, convSearch]);

  useEffect(() => {
    const timer = setTimeout(() => void loadConversations(), 200);
    return () => clearTimeout(timer);
  }, [loadConversations, pathname]);

  if (isAuthRoute) {
    return <div className="min-h-screen bg-[var(--bg)]">{children}</div>;
  }

  const navItems = [
    { href: "/", label: "Discover", icon: Compass },
    { href: "/favorites", label: "Favorites", icon: Heart },
    { href: "/studio", label: "My Characters", icon: Sparkles },
    { href: "/settings", label: "Settings", icon: Settings },
  ];

  async function handleConfirmDelete() {
    if (!pendingDelete) return;
    try {
      await deleteConversation(pendingDelete.id);
      setConversations((prev) => prev.filter((c) => c.id !== pendingDelete.id));
      notify("Conversation deleted");
      if (pathname.startsWith("/chat/")) {
        router.push("/");
      }
    } catch (err) {
      notify((err as Error).message, "error");
    } finally {
      setPendingDelete(null);
    }
  }

  const sidebarContent = (
    <div className="flex h-full flex-col bg-[var(--surface)]">
      {/* Brand header */}
      <div className="flex h-15 items-center justify-between border-b border-[var(--border)] px-3.5">
        <Link
          href="/"
          onClick={() => setMobileOpen(false)}
          className="flex items-center gap-2 font-editorial text-2xl tracking-tight text-[var(--text)]"
        >
          <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-[var(--accent)] text-sm font-sans font-semibold text-[var(--accent-fg)]">
            V
          </span>
          {!collapsed && <span>{SITE_NAME}</span>}
        </Link>
        <button
          type="button"
          onClick={() => setCollapsed((v) => !v)}
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          className="hidden rounded-lg p-1.5 text-[var(--text-muted)] hover:bg-[var(--surface-2)] hover:text-[var(--text)] md:inline-flex"
        >
          {collapsed ? <PanelLeftOpen className="h-4 w-4" /> : <PanelLeftClose className="h-4 w-4" />}
        </button>
        <button
          type="button"
          onClick={() => setMobileOpen(false)}
          aria-label="Close navigation"
          className="rounded-lg p-1.5 text-[var(--text-muted)] hover:bg-[var(--surface-2)] md:hidden"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {/* Primary actions */}
      <div className="space-y-1.5 p-3">
        <Link
          href="/create"
          onClick={() => setMobileOpen(false)}
          className={`btn-primary flex items-center justify-center gap-2 py-2.5 text-sm ${
            collapsed ? "px-2" : "px-3.5"
          }`}
          title="Create character"
        >
          <MessageSquarePlus className="h-4 w-4 shrink-0" />
          {!collapsed && <span>Create Character</span>}
        </Link>

        <nav className="mt-2 space-y-0.5">
          {navItems.map(({ href, label, icon: Icon }) => {
            const active = pathname === href;
            return (
              <Link
                key={href}
                href={href}
                onClick={() => setMobileOpen(false)}
                title={label}
                className={`flex items-center gap-2.5 rounded-xl px-3 py-2 text-sm transition ${
                  active
                    ? "bg-[var(--accent-soft)] font-medium text-[var(--accent)]"
                    : "text-[var(--text-muted)] hover:bg-[var(--surface-2)] hover:text-[var(--text)]"
                } ${collapsed ? "justify-center px-2" : ""}`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                {!collapsed && <span>{label}</span>}
              </Link>
            );
          })}
        </nav>
      </div>

      {/* Recent conversations & search */}
      {!collapsed && (
        <div className="flex min-h-0 flex-1 flex-col border-t border-[var(--border)] px-3 pt-3">
          <div className="mb-2 flex items-center justify-between px-1">
            <span className="text-[11px] font-medium uppercase tracking-wider text-[var(--text-subtle)]">
              Recent Chats
            </span>
          </div>

          {user && (
            <div className="relative mb-2">
              <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-[var(--text-subtle)]" />
              <input
                value={convSearch}
                onChange={(e) => setConvSearch(e.target.value)}
                placeholder="Search chats…"
                aria-label="Search conversations"
                className="w-full rounded-lg border border-[var(--border)] bg-[var(--bg)] py-1.5 pl-8 pr-2.5 text-xs outline-none focus:border-[var(--accent)]"
              />
            </div>
          )}

          <div className="scrollbar flex-1 space-y-0.5 overflow-y-auto pb-3">
            {!user ? (
              <p className="px-2 py-3 text-xs text-[var(--text-subtle)]">
                Sign in to save and search your conversations.
              </p>
            ) : conversations.length === 0 ? (
              <p className="px-2 py-3 text-xs text-[var(--text-subtle)]">
                {convSearch ? "No matching conversations." : "No recent conversations yet."}
              </p>
            ) : (
              conversations.map((conv) => (
                <div
                  key={conv.id}
                  className="group flex items-center justify-between rounded-lg px-2.5 py-2 text-xs hover:bg-[var(--surface-2)]"
                >
                  <Link
                    href={`/chat/${conv.character_id}?conversation=${conv.id}`}
                    onClick={() => setMobileOpen(false)}
                    className="min-w-0 flex-1"
                  >
                    <p className="truncate font-medium text-[var(--text)]">{conv.title}</p>
                    {conv.character_name && (
                      <p className="truncate text-[11px] text-[var(--text-subtle)]">
                        {conv.character_name}
                      </p>
                    )}
                  </Link>
                  <button
                    type="button"
                    aria-label="Delete conversation"
                    onClick={() => setPendingDelete(conv)}
                    className="ml-1 inline-flex rounded p-1 text-[var(--text-subtle)] hover:text-[var(--danger)] md:hidden md:group-hover:inline-flex"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {/* Footer: theme toggle + user profile */}
      <div className="mt-auto border-t border-[var(--border)] p-3">
        {!collapsed && (
          <p className="mb-2 flex gap-3 px-1 text-[11px] text-[var(--text-subtle)]">
            <Link href="/terms" onClick={() => setMobileOpen(false)} className="hover:text-[var(--text)]">
              Terms
            </Link>
            <Link href="/privacy" onClick={() => setMobileOpen(false)} className="hover:text-[var(--text)]">
              Privacy
            </Link>
          </p>
        )}
        <div className={`flex items-center ${collapsed ? "flex-col gap-2" : "justify-between gap-2"}`}>
          {user ? (
            <Link
              href="/settings"
              onClick={() => setMobileOpen(false)}
              className="flex min-w-0 items-center gap-2 rounded-lg p-1 hover:bg-[var(--surface-2)]"
            >
              <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[var(--accent-soft)] text-xs font-semibold text-[var(--accent)]">
                {user.display_name.charAt(0).toUpperCase()}
              </span>
              {!collapsed && (
                <div className="min-w-0">
                  <p className="truncate text-xs font-medium">{user.display_name}</p>
                  <p className="truncate text-[11px] text-[var(--text-subtle)]">{user.email}</p>
                </div>
              )}
            </Link>
          ) : (
            <Link
              href="/login"
              onClick={() => setMobileOpen(false)}
              className="btn-secondary flex items-center gap-2 px-3 py-1.5 text-xs"
            >
              <LogIn className="h-3.5 w-3.5" />
              {!collapsed && <span>Sign in</span>}
            </Link>
          )}

          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={() => setTheme(resolvedTheme === "dark" ? "light" : "dark")}
              aria-label="Toggle theme"
              className="rounded-lg p-2 text-[var(--text-muted)] hover:bg-[var(--surface-2)] hover:text-[var(--text)]"
            >
              {resolvedTheme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
            {user && !collapsed && (
              <button
                type="button"
                aria-label="Log out"
                onClick={async () => {
                  await signOut();
                  notify("Signed out");
                  router.push("/login");
                }}
                className="rounded-lg p-2 text-[var(--text-muted)] hover:bg-[var(--surface-2)] hover:text-[var(--danger)]"
              >
                <LogOut className="h-4 w-4" />
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-[var(--bg)]">
      {/* Desktop sidebar */}
      <aside
        className={`hidden shrink-0 border-r border-[var(--border)] transition-all duration-200 md:sticky md:top-0 md:block md:h-screen ${
          collapsed ? "w-18" : "w-68"
        }`}
      >
        {sidebarContent}
      </aside>

      {/* Mobile drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex md:hidden">
          <div className="w-72 border-r border-[var(--border)] shadow-xl">{sidebarContent}</div>
          <button
            type="button"
            aria-label="Close navigation backdrop"
            onClick={() => setMobileOpen(false)}
            className="flex-1 bg-black/40 backdrop-blur-xs"
          />
        </div>
      )}

      {/* Main area */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-[var(--border)] bg-[var(--bg)]/90 px-4 backdrop-blur-md md:hidden">
          <button
            type="button"
            onClick={() => setMobileOpen(true)}
            aria-label="Open menu"
            className="rounded-lg p-2 text-[var(--text-muted)] hover:bg-[var(--surface)]"
          >
            <Menu className="h-5 w-5" />
          </button>
          <Link href="/" className="font-editorial text-xl">
            {SITE_NAME}
          </Link>
          <button
            type="button"
            onClick={() => setTheme(resolvedTheme === "dark" ? "light" : "dark")}
            aria-label="Toggle theme"
            className="rounded-lg p-2 text-[var(--text-muted)] hover:bg-[var(--surface)]"
          >
            {resolvedTheme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
          </button>
        </header>

        <div className="flex-1">{children}</div>
      </div>

      <ConfirmDialog
        open={Boolean(pendingDelete)}
        title="Delete conversation"
        description="This permanently deletes the conversation and all messages in it."
        confirmLabel="Delete"
        danger
        onConfirm={() => void handleConfirmDelete()}
        onCancel={() => setPendingDelete(null)}
      />
    </div>
  );
}
